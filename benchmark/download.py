#!/usr/bin/env python3
"""
download.py – Lokale LLMs (GGUF) für den Benchmark herunterladen.

Das Skript sucht für jedes Modell automatisch ein passendes GGUF-Repo auf
Hugging Face (unsloth, ggml-org, bartowski, ...), wählt die gewünschte
Quantisierung und zeigt vor dem Download einen Plan mit Größen an.
Abgebrochene Downloads werden beim nächsten Start fortgesetzt.

Nutzung:
  python3 download.py --plan                 # nur anzeigen, nichts laden
  python3 download.py                        # Priorität >= 2 laden (Standard)
  python3 download.py --min-prio 1           # auch Prio-1-Modelle
  python3 download.py --only gemma4,gptoss   # nur bestimmte Modelle
  python3 download.py --big                  # zusätzlich 80B-Modelle (2 Laptops)
  python3 download.py --list                 # alle Kurznamen anzeigen
  python3 download.py --verify               # Prüfsummen aller geladenen Modelle checken

Benötigt: pip install --user -U huggingface_hub
Tipp:     `hf auth login` mit einem Read-Token -> schnellere Downloads.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

try:
    from huggingface_hub import HfApi, hf_hub_download
except ImportError:
    sys.exit("FEHLER: huggingface_hub fehlt -> pip install --user -U huggingface_hub")

MODEL_DIR = Path(os.environ.get("MODEL_DIR", Path.home() / "llm-bench" / "models"))
DEFAULT_AUTHORS = ["unsloth", "ggml-org", "bartowski", "lmstudio-community"]


@dataclass
class Model:
    key: str                      # Kurzname, auch Ordnername
    search: str                   # Suchbegriff für das Repo
    quants: list[str]             # Quantisierungen in Wunsch-Reihenfolge
    prio: int                     # 3 = unbedingt, 2 = interessant, 1 = optional, 0 = nur mit --big
    note: str
    repo: str | None = None       # festes Repo (überspringt die Suche)
    authors: list[str] = field(default_factory=lambda: list(DEFAULT_AUTHORS))
    mmproj: bool = False          # Vision-Datei mitladen
    extra_files: list[str] = field(default_factory=list)  # weitere exakte Dateinamen


MODELS: list[Model] = [
    Model("gemma4-26b-a4b", "gemma-4-26B-A4B", ["UD-Q4_K_XL", "Q4_K_M"], 3,
          "MoE 4B aktiv, Tool-Calls, evtl. Vision", mmproj=True),
    Model("gptoss", "gpt-oss-20b", ["MXFP4"], 3,
          "saubere Tool-Calls, ~12 GB", repo="ggml-org/gpt-oss-20b-GGUF",
          extra_files=["eagle3-gpt-oss-20b-Q8_0.gguf"]),
    Model("qwen3.6-35b-a3b-q4ks", "Qwen3.6-35B-A3B", ["UD-Q4_K_S", "Q4_K_S", "IQ4_XS"], 2,
          "dein Favorit, kleiner -> Luft im Speicher", repo="unsloth/Qwen3.6-35B-A3B-GGUF"),
    Model("glm-4.7-flash", "GLM-4.7-Flash", ["UD-Q4_K_XL", "Q4_K_M"], 2,
          "Logik + Tool-Nutzung, MoE 3B aktiv"),
    Model("nemotron-3.5-lightning", "Nemotron-3.5-Lightning-30B-A3B", ["UD-Q4_K_XL", "Q4_K_M", "Q4_0"], 2,
          "NVIDIA Agenten-Modell, MoE 3B aktiv", authors=["ggml-org", "unsloth", "nvidia", "bartowski"]),
    Model("lfm2-24b-a2b", "LFM2-24B-A2B", ["Q4_K_M", "UD-Q4_K_XL"], 1,
          "sehr schnell, MoE 2B aktiv", authors=["LiquidAI", "unsloth", "ggml-org", "bartowski"]),
    # Schon gestern über initialize.sh geladen (prio -1: nur für --verify / --only):
    Model("qwen3.6-35b-a3b", "Qwen3.6-35B-A3B", ["UD-Q4_K_XL"], -1,
          "Qwen 3.6 (gestern geladen)", repo="unsloth/Qwen3.6-35B-A3B-GGUF"),
    Model("nemotron-3.5-bolt-74b-a9b-24gb", "Nemotron-3.5-Bolt", ["24GB"], -1,
          "Nemotron Bolt (gestern geladen)", repo="nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-GGUF"),
    # Nur für zwei gekoppelte Laptops (--big):
    Model("qwen3-next-80b-a3b", "Qwen3-Next-80B-A3B-Instruct", ["UD-Q3_K_XL", "Q3_K_M"], 0,
          "80B MoE, nur mit 2 Laptops"),
    Model("qwen3-coder-next", "Qwen3-Coder-Next", ["UD-Q3_K_XL", "Q3_K_M"], 0,
          "80B Coding-MoE, nur mit 2 Laptops"),
]

SKIP_WORDS = ("mmproj", "eagle", "imatrix", "draft", "mtp-", "dflash", "dspark")


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def human(n: int | None) -> str:
    if n is None:
        return "?"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def matches_quant(filename: str, quant: str) -> bool:
    base = filename.rsplit("/", 1)[-1]
    if any(w in base.lower() for w in SKIP_WORDS) or not base.lower().endswith(".gguf"):
        return False
    if not re.search(rf"(?<![A-Za-z0-9]){re.escape(quant)}(?![A-Za-z0-9])", filename, re.I):
        return False
    # "Q4_K_M" soll nicht "UD-Q4_K_M" treffen (und umgekehrt)
    if not quant.upper().startswith("UD-") and re.search(rf"UD-{re.escape(quant)}", filename, re.I):
        return False
    return True


def pick_mmproj(files: list[str]) -> str | None:
    cands = [f for f in files if "mmproj" in f.lower() and f.lower().endswith(".gguf")]
    for pref in ("f16", "bf16", "q8"):
        for f in cands:
            if pref in f.lower():
                return f
    return cands[0] if cands else None


def lfs_sha(sibling) -> str | None:
    lfs = getattr(sibling, "lfs", None)
    if lfs is None:
        return None
    if isinstance(lfs, dict):
        return lfs.get("sha256")
    return getattr(lfs, "sha256", None)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(16 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def verify(plans: list[dict]) -> None:
    ok, bad, missing, unknown = 0, [], [], []
    for p in plans:
        if "error" in p:
            print(f"■ {p['model'].key}: übersprungen ({p['error']})")
            continue
        dest = MODEL_DIR / p["model"].key
        if not dest.exists():
            continue  # Modell nie geladen -> nicht prüfen
        print(f"■ {p['model'].key}")
        for f in p["files"]:
            path = dest / f
            if not path.exists():
                print(f"   ✗ fehlt: {f}")
                missing.append(f"{p['model'].key}/{f}")
                continue
            size_ok = path.stat().st_size == p["sizes"].get(f, -1)
            expected = p["shas"].get(f)
            if not expected:
                state = "Größe OK" if size_ok else "GRÖSSE FALSCH"
                print(f"   ? {f}: keine Prüfsumme bekannt, {state}")
                (unknown if size_ok else bad).append(f"{p['model'].key}/{f}")
                continue
            t0 = time.time()
            print(f"   … {f} ({human(path.stat().st_size)}) wird geprüft", end="", flush=True)
            actual = sha256_file(path)
            dt = time.time() - t0
            if actual == expected:
                print(f"\r   ✓ {f}  ({dt:.0f} s)" + " " * 20)
                ok += 1
            else:
                print(f"\r   ✗ {f}: PRÜFSUMME FALSCH – Datei löschen und neu laden" + " " * 10)
                bad.append(f"{p['model'].key}/{f}")
    print(f"\nErgebnis: {ok} OK, {len(bad)} defekt, {len(missing)} fehlend, {len(unknown)} ohne Prüfsumme")
    if bad:
        print("Defekt:", ", ".join(bad))
        print("Lösen: defekte Datei löschen, dann `python3 download.py --only <kurzname> -y`.")
    if bad or missing:
        sys.exit(1)


def find_repo(api: HfApi, m: Model) -> str | None:
    if m.repo:
        return m.repo
    want = norm(m.search)
    for author in m.authors:
        try:
            results = list(api.list_models(search=m.search, author=author, limit=30))
        except Exception:  # Netzwerk/HTTP-Fehler -> nächster Autor
            continue
        hits = [r.id for r in results if "gguf" in r.id.lower() and want in norm(r.id)]
        if hits:
            hits.sort(key=len)  # kürzester Name = meist das "Haupt"-Repo
            return hits[0]
    return None


def plan_model(api: HfApi, m: Model) -> dict:
    repo = find_repo(api, m)
    if not repo:
        return {"model": m, "error": "kein GGUF-Repo gefunden – Suchbegriff/Autoren anpassen"}
    try:
        info = api.model_info(repo, files_metadata=True)
    except Exception as e:  # HTTP- oder Netzwerkfehler
        return {"model": m, "repo": repo, "error": f"Repo nicht lesbar: {type(e).__name__}: {e}"}
    sizes = {s.rfilename: (s.size or 0) for s in info.siblings or []}
    shas = {s.rfilename: lfs_sha(s) for s in info.siblings or []}
    files = list(sizes)

    chosen_quant, chosen = None, []
    for q in m.quants:
        hit = sorted(f for f in files if matches_quant(f, q))
        if hit:
            chosen_quant, chosen = q, hit
            break
    if not chosen:
        ggufs = [f for f in files if f.endswith(".gguf")]
        return {"model": m, "repo": repo,
                "error": f"keine Quantisierung aus {m.quants} gefunden. Vorhanden u. a.: {ggufs[:8]}"}

    extra = []
    if m.mmproj:
        mp = pick_mmproj(files)
        if mp:
            extra.append(mp)
    extra += [f for f in m.extra_files if f in sizes]

    all_files = chosen + extra
    return {"model": m, "repo": repo, "quant": chosen_quant, "files": all_files,
            "size": sum(sizes[f] for f in all_files), "sizes": sizes, "shas": shas,
            "no_mmproj": m.mmproj and not any("mmproj" in f.lower() for f in extra)}


def main() -> None:
    ap = argparse.ArgumentParser(description="GGUF-Modelle für den LLM-Benchmark laden")
    ap.add_argument("--plan", action="store_true", help="nur Plan anzeigen, nichts laden")
    ap.add_argument("--min-prio", type=int, default=2, help="Mindest-Priorität (Standard 2)")
    ap.add_argument("--only", help="Komma-Liste von Kurznamen (Teilstring reicht)")
    ap.add_argument("--big", action="store_true", help="auch 80B-Modelle für 2 Laptops")
    ap.add_argument("--list", action="store_true", help="verfügbare Kurznamen anzeigen")
    ap.add_argument("--yes", "-y", action="store_true", help="ohne Rückfrage laden")
    ap.add_argument("--verify", action="store_true",
                    help="SHA256 aller vorhandenen Modelle mit Hugging Face vergleichen")
    args = ap.parse_args()

    if args.list:
        for m in MODELS:
            print(f"  {m.key:28} prio {m.prio}  {m.note}")
        return

    if args.verify and not args.only:
        selected = [m for m in MODELS if (MODEL_DIR / m.key).exists()]
    elif args.only:
        wanted = [w.strip().lower() for w in args.only.split(",") if w.strip()]
        selected = [m for m in MODELS if any(w in m.key.lower() for w in wanted)]
    else:
        min_prio = 0 if args.big else args.min_prio
        selected = [m for m in MODELS if m.prio >= min_prio and (m.prio > 0 or args.big)]
    if not selected:
        sys.exit("Keine Modelle ausgewählt. --list zeigt die Kurznamen.")

    api = HfApi()
    try:
        who = api.whoami()["name"]
        print(f"Angemeldet als {who}.")
    except Exception:
        print("Hinweis: nicht bei Hugging Face angemeldet (langsamer). `hf auth login` hilft.")

    print(f"\nZielordner: {MODEL_DIR}\nErmittle Dateien ...\n")
    plans = [plan_model(api, m) for m in selected]

    if args.verify:
        verify(plans)
        return

    total = 0
    for p in plans:
        m = p["model"]
        print(f"■ {m.key}  (prio {m.prio}) – {m.note}")
        if "error" in p:
            print(f"   ✗ {p.get('repo', '')} {p['error']}\n")
            continue
        dest = MODEL_DIR / m.key
        todo = [f for f in p["files"] if not (dest / f).exists()]
        todo_size = sum(p["sizes"][f] for f in todo)
        total += todo_size
        print(f"   Repo:  {p['repo']}  Quant: {p['quant']}")
        for f in p["files"]:
            state = "vorhanden" if f not in todo else human(p["sizes"][f])
            print(f"     - {f}  [{state}]")
        if p["no_mmproj"]:
            print("     ! keine mmproj-Datei gefunden – Modell evtl. ohne Vision in diesem Repo")
        print()

    free = shutil.disk_usage(MODEL_DIR if MODEL_DIR.exists() else Path.home()).free
    print(f"Zu laden: {human(total)}   Freier Platz: {human(free)}")
    if total > free * 0.95:
        sys.exit("FEHLER: Nicht genug Platz. Weniger Modelle wählen (--only).")
    if args.plan or total == 0:
        print("Nichts geladen (--plan)." if args.plan else "Alles schon vorhanden.")
        return
    if not args.yes and input("Jetzt herunterladen? [j/N] ").strip().lower() not in ("j", "ja", "y", "yes"):
        print("Abgebrochen.")
        return

    failed = []
    for p in plans:
        if "error" in p:
            failed.append(p["model"].key)
            continue
        dest = MODEL_DIR / p["model"].key
        dest.mkdir(parents=True, exist_ok=True)
        for f in p["files"]:
            print(f"\n==> {p['model'].key}: {f}")
            try:
                path = hf_hub_download(p["repo"], f, local_dir=dest)
                print(f"OK  {path}")
            except KeyboardInterrupt:
                print("\nAbgebrochen – beim nächsten Start wird fortgesetzt.")
                sys.exit(130)
            except Exception as e:  # Netzwerk, Platz, Rechte ...
                print(f"FEHLER bei {f}: {e}")
                failed.append(f"{p['model'].key}/{f}")

    print("\nFertig." if not failed else f"\nFertig mit Fehlern: {failed}")
    print("Modell-Datei für llama-bench/llama-server: die .gguf ohne 'mmproj' im Ordner "
          f"{MODEL_DIR}/<kurzname> (bei geteilten Dateien Teil -00001-of-...).")


if __name__ == "__main__":
    main()