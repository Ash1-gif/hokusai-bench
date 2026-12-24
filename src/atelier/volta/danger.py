"""Is a command dangerous? For the mode "auto": what looks harmless runs at once, for the rest the user is asked and reads why.

Fixed rules and no model: they cost no time, and a web page cannot talk them out of it. They are a filter and no wall. Under Linux the
sandbox is the wall (no network, only the project folder). Without a sandbox only known programs run by themselves.
"""

from __future__ import annotations

import re
import shlex
import sys
from pathlib import Path

BUILT = {"target", "node_modules", "build", "dist", "out", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next", "coverage", "htmlcov", ".gradle", "obj"}
SCRAP = re.compile(r"\.(?:pyc|o|obj|log|tmp|class)$", re.I)
SHELLS = {"sh", "bash", "zsh", "dash", "fish", "ksh"}
# Words before the real program
BEFORE = {"env", "time", "nice", "nohup", "command", "exec", "builtin", "xargs", "stdbuf", "then", "do", "else", "elif", "if", "while", "until", "!", "{", "}"}
WORDS = {"fi", "done", "esac", "for", "case", "in", "function", "select"}
RIGHTS = {"sudo", "doas", "su", "pkexec", "runas", "gsudo"}
DISK = {"dd", "shred", "truncate", "format", "diskpart", "fdisk", "parted", "wipefs", "mkfs", "del", "erase", "rd", "unlink", "remove-item", "ri", "clear-content"}
SYSTEM = {"shutdown", "reboot", "halt", "poweroff", "systemctl", "service", "launchctl", "crontab", "at", "chown", "chattr", "mount", "umount", "passwd", "useradd", "usermod", "reg", "sc", "schtasks", "setx", "kill", "pkill", "killall", "taskkill", "stop-process"}
AWAY = {"ssh", "scp", "sftp", "rsync", "nc", "ncat", "netcat", "telnet", "ftp", "gh", "glab", "twine", "docker", "podman", "kubectl", "aws", "gcloud", "az", "terraform", "invoke-webrequest", "iwr", "invoke-restmethod"}
HIDDEN = {"eval", "source", ".", "invoke-expression", "iex", "powershell", "pwsh", "cmd"}
GIT = {"status", "diff", "log", "show", "blame", "ls-files", "ls-tree", "rev-parse", "grep", "describe", "shortlog", "cat-file", "add", "init", "version", "help"}
PACKAGES = {"npm", "pnpm", "yarn", "bun", "pip", "pip3", "uv", "poetry", "cargo", "gem", "bundle", "go", "dotnet", "composer", "brew", "apt", "apt-get", "dnf", "pacman", "winget", "choco", "npx", "uvx", "pipx"}
PUBLISH = {"publish", "login", "logout", "upload", "yank", "owner", "unpublish", "deprecate"}
FETCH = {"install", "add", "i", "ci", "get", "update", "upgrade", "sync", "remove", "uninstall", "download", "restore", "dlx"}
# Without a sandbox only these run by themselves. They build and test, so they run the code of the project.
READS = {"ls", "dir", "cat", "type", "head", "tail", "wc", "echo", "printf", "grep", "rg", "findstr", "find", "pwd", "cd", "sort", "uniq", "cut", "tr", "diff", "true", "false", "test", "[", "[[", "sleep", "which", "where", "mkdir", "touch", "date", "tree", "stat", "file", "jq", "export", "set", "exit", "cp", "mv", "tee", "copy", "move"}
BUILDS = {"cargo": {"build", "check", "test", "clippy", "fmt", "run", "tree", "doc", "bench", "--version"}, "go": {"build", "test", "vet", "run", "fmt", "version"}, "npm": {"test", "run", "t", "start", "--version"},
          "pnpm": {"test", "run"}, "yarn": {"test", "run"}, "bun": {"test", "run"}, "dotnet": {"build", "test", "run"}, "uv": {"run"}}
RUNS = {"pytest", "python", "python3", "py", "node", "deno", "make", "cmake", "ctest", "ninja", "tsc", "eslint", "prettier", "ruff", "mypy", "black", "rustc", "gcc", "g++", "clang", "javac", "java", "mvn", "gradle", "gradlew", "ruby", "php"}
CODE = [(re.compile(r"rmtree|os\.(?:remove|unlink|rmdir|removedirs)\b|\bunlink\b|\brmSync\b|\brimraf\b|fs\.(?:promises\.)?(?:rm|unlink|rmdir)\b|remove_dir_all|File\.delete|(?:system|popen|exec\w*|spawn\w*|call|run)\(.*\brm\b", re.I), "It deletes files."),
        (re.compile(r"\bDROP\s+(?:TABLE|DATABASE|SCHEMA)\b|\bTRUNCATE\s+TABLE\b|\bDELETE\s+FROM\s+[\w.\"`]+\s*(?:;|\"|'|$)", re.I), "It deletes data in a database."),
        (re.compile(r":\s*\(\)\s*\{"), "It starts itself again and again."),
        (re.compile(r"(?<![\w-])\.env(?!\.(?:example|sample|template)|\w)|id_rsa|id_ed25519|\.ssh/|\.aws/|\.gnupg|\.netrc|\.npmrc|\.pypirc|/etc/shadow", re.I), "It touches a file that can hold passwords or keys.")]
SURE = "Volta cannot tell what it does."


def scrap(root: Path, target: str) -> bool:
    """Something a build makes again?"""
    t = target.replace("\\", "/").removeprefix(str(root).replace("\\", "/") + "/")
    if ".." in t.split("/") or re.search(r"[$~`]", t):
        return False
    if t.startswith("/tmp/") and len(t) > 5 and not t.startswith("/tmp/*"):
        return True
    return not t.startswith("/") and (any(p in BUILT for p in t.split("/")) or bool(SCRAP.search(t)))


def is_file(p: Path) -> bool:
    try:
        return p.is_file()
    except (OSError, ValueError):  # a whole program in quotes is no file name
        return False


def outside(root: Path, word: str) -> bool:
    w = word.split("=", 1)[-1]
    if w in ("/dev/null", "/dev/stdout", "/dev/stderr") or re.match(r"[a-z]+://", w):
        return False
    if w.startswith(("~", "$HOME", "%")):
        return True
    if re.match(r"(?:/[\w.]|[A-Za-z]:[/\\])", w) or ".." in re.split(r"[/\\]", w):
        try:
            return not (root / w).resolve().is_relative_to(root.resolve())
        except (OSError, ValueError):
            return True
    return False


def pieces(command: str) -> list[tuple[str, list[str]]]:
    """The single programs of a command, each with the sign before it. Raises ValueError when the quotes do not add up."""
    lex = shlex.shlex(re.sub(r"\\\n", " ", command).replace("\n", " ; "), posix=True, punctuation_chars=True)
    lex.whitespace_split, lex.commenters = True, ""
    out: list[tuple[str, list[str]]] = [("", [])]
    for word in lex:
        if word and set(word) <= set(";&|()"):
            out.append((word, []))
        else:
            out[-1][1].append(word)
    return [p for p in out if p[1]]


def risk(command: str, root: Path, boxed: bool, depth: int = 0) -> str:
    """Why the user should decide, or nothing when it looks harmless. What cannot be read counts as dangerous."""
    try:
        return _risk(command, root, boxed, depth)
    except (OSError, ValueError, IndexError, RecursionError):
        return SURE


def _risk(command: str, root: Path, boxed: bool, depth: int) -> str:
    if depth > 3:
        return SURE
    if sys.platform == "win32":
        command = command.replace("\\", "/")
    for pattern, why in CODE:
        if pattern.search(command):
            return why
    bodies: list[str] = []

    def body(m: re.Match) -> str:
        bodies.append(m[3])
        return m[1]
    plain = re.sub(r"(?ms)(<<-?\s*[\"']?(\w+)[\"']?[^\n]*)\n(.*?)^\s*\2\s*$", body, command)  # text for a program, not commands
    for inner in re.findall(r"\$\(([^()]*(?:\([^()]*\)[^()]*)*)\)|`([^`]*)`", plain):
        if why := risk(inner[0] or inner[1], root, boxed, depth + 1):
            return why
    try:
        parts = pieces(plain)
    except ValueError:
        return SURE
    for sign, words in parts:
        if why := one(sign, words, root, boxed, depth, bodies):
            return why
    return ""


def one(sign: str, words: list[str], root: Path, boxed: bool, depth: int, bodies: list[str]) -> str:
    # -- where it writes
    kept: list[str] = []
    i = 0
    while i < len(words):
        if re.fullmatch(r"[<>&|-]+", words[i]) and set(words[i]) & set("<>"):  # shlex gives 2>&1 as 2, >& and 1
            sign_, target = words[i], words[i + 1] if i + 1 < len(words) else ""
            if kept and kept[-1].isdigit() and len(kept) > 1:
                kept.pop()
            i += 2
            if "<" in sign_ or sign_.endswith(">&") and target.isdigit() or target in ("/dev/null", "-"):
                continue
            if outside(root, target) and not target.startswith("/tmp/"):
                return f"It writes to {target}, outside the project."
            if ">>" not in sign_ and target and not scrap(root, target) and is_file(root / target):
                return f"It overwrites {target}."
            continue
        kept.append(words[i])
        i += 1
    words = kept
    while words and (words[0] in BEFORE or re.fullmatch(r"[A-Za-z_]\w*=.*", words[0]) or words[0] == "timeout"):
        first = words.pop(0)
        while words and first in ("env", "nice", "timeout", "xargs", "stdbuf") and (words[0].startswith("-") or re.fullmatch(r"\d+[smh]?|\{\}", words[0])):
            words.pop(0)
    if not words or words[0] in WORDS or words[0].startswith("#"):
        return ""
    name = re.split(r"[/\\]", words[0])[-1].lower().removesuffix(".exe")
    rest, flags = [w for w in words[1:] if not w.startswith("-")], [w for w in words[1:] if w.startswith("-")]
    verb = rest[0] if rest else ""

    # -- what it is
    if words[0].startswith(("$", "`")) or name in HIDDEN:
        return "" if name in ("source", ".") and re.search(r"(?:^|/)bin/activate$", verb) and not outside(root, verb) else SURE
    if name in RIGHTS:
        return "It wants the rights of the administrator."
    if name in ("rm", "rmdir"):
        gone = [t for t in rest if not scrap(root, t)]
        return f"It deletes {', '.join(gone[:3])}{' and more' if len(gone) > 3 else ''}." if gone else "" if rest else "It deletes files."
    if name in ("mv", "move", "cp", "copy", "tee", "install", "ln") and rest:
        if name in ("mv", "move") and outside(root, rest[-1]):
            return f"It moves files to {rest[-1]}, outside the project."
        if hit := next((t for t in (rest if name == "tee" else rest[-1:]) if not scrap(root, t) and is_file(root / t) and not any(f in ("-a", "-n") for f in flags)), ""):
            return f"It overwrites {hit}."
    if name in DISK or name.startswith("mkfs"):
        return "It deletes or overwrites data."
    if name in ("kill", "pkill", "killall") and boxed:  # the sandbox shows it only its own processes
        return ""
    if name in SYSTEM or name == "chmod" and any("R" in f for f in flags):
        return "It changes something on your system, not only in the project."
    if name in AWAY:
        return f"{words[0]} reaches other computers or accounts."
    if name == "find" and any(f in ("-delete", "-exec", "-execdir", "-ok", "-fprint") for f in flags):
        after = words[next((k + 1 for k, w in enumerate(words) if w.startswith("-exec")), len(words)):]
        return "It deletes every file it finds." if "-delete" in flags else one("", [w for w in after if w not in ("{}", "+", ";")] + ["{}"], root, boxed, depth, bodies)
    if name == "git":
        if words[1:2] in (["-C"], ["-c"]):
            return SURE
        if verb in GIT or verb == "branch" and len(rest) == 1 and not any(re.search("[dDmMf]", f) for f in flags) or verb in ("stash", "remote", "tag", "worktree") and rest[1:] in (["list"], []) and verb != "stash" or rest[:2] == ["stash", "list"] or not verb:
            return ""
        return "It sends the project to a server." if verb == "push" else f"git {verb} can change or throw away work."
    if name in PACKAGES and (hit := next((r for r in rest[:2] if r in PUBLISH), "")):
        return f"{name} {hit} acts under your name on a server."

    # -- commands inside of commands
    if name in SHELLS:
        if "-c" in flags or any(re.fullmatch(r"-\w*c", f) for f in flags):
            return risk(verb, root, boxed, depth + 1) if verb else SURE
        if not verb:
            return next((why for b in bodies if (why := risk(b, root, boxed, depth + 1))), "") if bodies else "It runs text that comes from somewhere else." if "|" in sign else SURE
    if sign.startswith("|") and name in ("python", "python3", "node", "perl", "ruby") and not rest:
        return "It runs text that comes from somewhere else."
    script = words[0] if "/" in words[0] else verb if name in SHELLS | {"python", "python3", "py", "node", "ruby", "perl"} else ""
    if script and (p := root / script).suffix in (".sh", ".py", ".js", ".mjs", ".rb", ".pl", "") and is_file(p) and not outside(root, script):
        try:
            text = p.read_bytes()[:200_000]
        except OSError:
            return SURE
        if b"\0" not in text:
            code = text.decode("utf-8", "replace")
            if why := risk(code, root, boxed, depth + 1) if p.suffix == ".sh" or name in SHELLS else next((w for c, w in CODE if c.search(code)), ""):
                return f"In {script}: {why}"

    # -- nothing locks it in here
    if boxed:
        return ""
    if away := next((w for w in words[1:] if outside(root, w)), ""):
        return f"It reaches {away}, outside the project."
    if name in ("curl", "wget"):
        links = [w for w in rest if "." in w or ":" in w]
        return "" if links and all(re.match(r"(?:https?://)?(?:localhost|127\.0\.0\.1|\[::1\])(?:[:/]|$)", w) for w in links) and not outside(root, words[-1]) else "It uses the internet."
    if name in PACKAGES and (verb in FETCH or name in ("npx", "uvx", "pipx")):
        return "It downloads programs from the internet or removes them."
    if name in READS or name in RUNS and not any(f in ("-c", "-e", "--eval", "-p") for f in flags) or verb in BUILDS.get(name, ()) or not verb and flags and name in BUILDS and flags[0] in BUILDS[name]:
        return ""
    return f"Volta does not know {words[0]} well enough, and on this system nothing locks it in."
