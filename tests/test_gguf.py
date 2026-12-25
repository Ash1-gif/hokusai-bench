import struct

from atelier.detect import gguf


def _s(text):
    b = text.encode()
    return struct.pack("<Q", len(b)) + b


def write_gguf(path, arch="qwen35moe", experts=(8, 2)):
    kv = [
        (_s("general.architecture") + struct.pack("<I", 8) + _s(arch)),
        (_s(f"{arch}.context_length") + struct.pack("<I", 4) + struct.pack("<I", 32768)),
        (_s(f"{arch}.expert_count") + struct.pack("<I", 4) + struct.pack("<I", experts[0])),
        (_s(f"{arch}.expert_used_count") + struct.pack("<I", 4) + struct.pack("<I", experts[1])),
        (_s("tokenizer.ggml.tokens") + struct.pack("<I", 9) + struct.pack("<I", 8) + struct.pack("<Q", 3)
         + _s("a") + _s("b") + _s("c")),
        (_s("tokenizer.ggml.scores") + struct.pack("<I", 9) + struct.pack("<I", 6) + struct.pack("<Q", 3)
         + struct.pack("<3f", 0, 0, 0)),
    ]
    tensors = [("blk.0.attn_q.weight", [10, 10]), ("blk.0.ffn_up_exps.weight", [10, 10, 8])]
    body = b"GGUF" + struct.pack("<I", 3) + struct.pack("<Q", len(tensors)) + struct.pack("<Q", len(kv))
    body += b"".join(kv)
    for name, dims in tensors:
        body += _s(name) + struct.pack("<I", len(dims)) + b"".join(struct.pack("<Q", d) for d in dims)
        body += struct.pack("<I", 0) + struct.pack("<Q", 0)
    path.write_bytes(body)


def test_inspect_moe(tmp_path):
    d = tmp_path / "my-model"
    d.mkdir()
    f = d / "My-Model-UD-Q4_K_XL.gguf"
    write_gguf(f)
    (d / "mmproj-F16.gguf").write_bytes(b"GGUF")
    info = gguf.inspect(f)
    assert info.name == "my-model"
    assert info.quant == "UD-Q4_K_XL"
    assert info.context_length == 32768
    assert info.params == 100 + 800
    assert info.active_params == 100 + 800 * 2 // 8
    assert info.is_moe and info.mmproj.endswith("mmproj-F16.gguf")


def test_find_models_skips_aux_and_bad(tmp_path):
    d = tmp_path / "m"
    d.mkdir()
    write_gguf(d / "a-Q8_0.gguf")
    (d / "mmproj-a.gguf").write_bytes(b"GGUF")
    (d / "eagle3-a-Q8_0.gguf").write_bytes(b"GGUF")
    (d / "broken-Q4_0.gguf").write_bytes(b"nope")
    models, problems = gguf.find_models([tmp_path])
    assert [m.name for m in models] == ["m"]
    assert len(problems) == 1


def test_quant_from_name():
    assert gguf.quant_from_name("gpt-oss-20b-MXFP4.gguf") == "MXFP4"
    assert gguf.quant_from_name("Qwen-UD-Q4_K_S.gguf") == "UD-Q4_K_S"
    assert gguf.quant_from_name("x-IQ4_XS.gguf") == "IQ4_XS"
    assert gguf.quant_from_name("x-Q4_0.gguf") == "Q4_0"


def test_cpu_tensor_bytes_from_offsets(tmp_path):
    """The n-gram table (per_layer_token_embd) is measured from the tensor offsets."""
    kv = _s("general.architecture") + struct.pack("<I", 8) + _s("qwen4exp")
    tensors = [("token_embd.weight", [4], 0), ("per_layer_token_embd.weight", [8], 64)]
    body = b"GGUF" + struct.pack("<I", 3) + struct.pack("<Q", len(tensors)) + struct.pack("<Q", 1) + kv
    for name, dims, off in tensors:
        body += _s(name) + struct.pack("<I", len(dims)) + b"".join(struct.pack("<Q", d) for d in dims)
        body += struct.pack("<I", 0) + struct.pack("<Q", off)
    body += b"\0" * (-len(body) % 32) + b"\1" * (64 + 300)
    f = tmp_path / "m" / "Qwen4-Q2_K.gguf"
    f.parent.mkdir()
    f.write_bytes(body)
    info = gguf.inspect(f)
    assert info.cpu_tensor_bytes == 300


def _ollama_store(root, model, tag, layers, ns="library"):
    import json
    man = root / "manifests" / "registry.ollama.ai" / ns / model / tag
    man.parent.mkdir(parents=True, exist_ok=True)
    man.write_text(json.dumps({"schemaVersion": 2, "layers": layers}))


def test_find_ollama_models(tmp_path):
    """Ollama stores GGUF as blobs/sha256-<hash> without extension, named by manifests."""
    store = tmp_path / "ollama"
    (store / "blobs").mkdir(parents=True)
    write_gguf(store / "blobs" / "sha256-aaa")
    (store / "blobs" / "sha256-ppp").write_bytes(b"GGUF")
    write_gguf(store / "blobs" / "sha256-bbb")
    _ollama_store(store, "qwen3", "8b", [
        {"mediaType": "application/vnd.ollama.image.model", "digest": "sha256:aaa"},
        {"mediaType": "application/vnd.ollama.image.projector", "digest": "sha256:ppp"},
        {"mediaType": "application/vnd.ollama.image.template", "digest": "sha256:ttt"},
    ])
    _ollama_store(store, "qwen3", "latest", [  # same blob under a second tag: listed once
        {"mediaType": "application/vnd.ollama.image.model", "digest": "sha256:aaa"}])
    _ollama_store(store, "My Model", "q4", [
        {"mediaType": "application/vnd.ollama.image.model", "digest": "sha256:bbb"}], ns="someone")
    _ollama_store(store, "gone", "latest", [
        {"mediaType": "application/vnd.ollama.image.model", "digest": "sha256:missing"}])
    models, problems = gguf.find_models([tmp_path / "none"], [store])
    by_name = {m.name: m for m in models}
    assert set(by_name) == {"qwen3-8b", "someone-my-model-q4"}
    assert by_name["qwen3-8b"].mmproj.endswith("sha256-ppp")
    assert by_name["qwen3-8b"].is_moe and by_name["someone-my-model-q4"].mmproj is None
    assert len(problems) == 1 and "gone:latest" in problems[0]["error"]


def test_ollama_dirs_env(monkeypatch, tmp_path):
    monkeypatch.setenv("OLLAMA_MODELS", str(tmp_path))
    dirs = gguf.ollama_dirs()
    assert dirs[0] == tmp_path and len(dirs) == len(set(dirs))


def test_ollama_cli_fallback(monkeypatch, tmp_path):
    """Store not found: `ollama list` + `ollama show --modelfile` give the blob path."""
    import subprocess
    blob = tmp_path / "sha256-ccc"
    write_gguf(blob)

    def run(cmd, **kw):
        if cmd[1] == "list":
            out = "NAME            ID      SIZE    MODIFIED\nllama3.2:3b     abc     2.0 GB  1 day ago\n"
        else:
            out = f"# Modelfile\nFROM {blob}\nTEMPLATE x\n"
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/ollama")
    models, problems = gguf.find_models([], None, ollama_cli=True)
    assert [m.name for m in models] == ["llama3.2-3b"] and not problems
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert gguf.find_models([], None, ollama_cli=True)[0] == []


def test_template_that_hides_tools_is_replaced():
    from pathlib import Path

    import atelier
    from atelier import server
    from atelier.detect import gguf
    phi = "{% for message in messages %}{% if 'tools' in message %}<|tool|>{{ message['tools'] }}{% endif %}{% endfor %}"
    name = gguf.template_fix(phi)
    assert name and (Path(atelier.__file__).parent / "templates" / name).exists()
    assert gguf.template_fix("{% if tools %}{{ tools }}{% endif %}") is None and gguf.template_fix(None) is None
    srv = server.LlamaServer("x", ["-m", "/home/me/a.gguf", "--chat-template-file", f"/home/me/{name}", "-c", "1"], Path("log"))
    assert srv.public_args == ["--chat-template-file", "-c", "1"]  # the report shows no paths


def test_replaced_template_probes_the_model_again():
    from atelier.runner import Artist
    key = lambda **kw: Artist(name="p", kind="gguf", provider="llama.cpp", quant=None, gguf={"path": "a.gguf", "file_size": 1, **kw}).cache_key
    assert key() == "gguf|a.gguf|1" and key(template_fix="phi-4-mini.jinja").startswith("gguf|a.gguf|1|")


def test_unknown_type_falls_back_to_bits_per_weight(tmp_path):
    """A file type the mapping does not know: the report shows ~bpw from the file instead of nothing."""
    kv = _s("general.architecture") + struct.pack("<I", 8) + _s("qwen3")
    kv += _s("general.file_type") + struct.pack("<I", 4) + struct.pack("<I", 999)  # unknown type
    tensors = [("token_embd.weight", [100])]
    body = b"GGUF" + struct.pack("<I", 3) + struct.pack("<Q", len(tensors)) + struct.pack("<Q", 2) + kv
    for name, dims in tensors:
        body += _s(name) + struct.pack("<I", len(dims)) + b"".join(struct.pack("<Q", d) for d in dims)
        body += struct.pack("<I", 0) + struct.pack("<Q", 0)
    f = tmp_path / "m" / "bonsai-2-27b.gguf"
    f.parent.mkdir()
    f.write_bytes(body + b"\0" * 800)  # 800 bytes for 100 params, plus the header
    info = gguf.inspect(f)
    assert info.quant == f"~{f.stat().st_size * 8 / 100:.1f} bpw"
