"""Read a model author's Python and chat template for things a model has no reason to do. Never runs them."""
from __future__ import annotations

import ast
import re

RISKY = {
    "runs other programs": {"os.system", "os.popen", "os.exec", "os.spawn", "subprocess", "pty", "commands"},
    "talks to the internet": {"socket", "requests", "urllib", "http", "httpx", "aiohttp", "ftplib", "smtplib", "paramiko"},
    "runs hidden code": {"eval", "exec", "compile", "__import__", "marshal", "ctypes", "pickle.loads", "runpy"},
    "reads your settings or keys": {"os.environ", "os.getenv", "keyring", "getpass", "winreg"},
    "deletes files": {"shutil.rmtree", "os.remove", "os.unlink", "os.rmdir"},
}


def scan_code(source: str) -> list[str]:
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return ["can't be read as Python"]
    names: set[str] = set()
    alias: dict[str, str] = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                names.add(a.name)
                alias[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            names.add(n.module)
            for a in n.names:
                names.add(f"{n.module}.{a.name}")
                alias[a.asname or a.name] = f"{n.module}.{a.name}"
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            names.add(alias.get(n.func.id, n.func.id))
        elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            names.add(f"{alias.get(n.value.id, n.value.id)}.{n.attr}")
    hits = []
    for what, risky in RISKY.items():
        found = sorted(n for n in names for r in risky if n == r or n.startswith(r + ".") or (r in ("os.exec", "os.spawn") and n.startswith(r)))
        if found:
            hits.append(f"{what} ({', '.join(dict.fromkeys(found))[:80]})")
    if re.search(r"['\"][A-Za-z0-9+/=]{200,}['\"]", source):
        hits.append("carries a long scrambled text")
    return hits


NORMAL = re.compile(r"^\W*$|think|tool|^<.*>$|^\[/?[A-Z_]+\]$|^(system|user|assistant|function|ipython|text|image|video|audio|string|content)$", re.I)


def template_triggers(template: str) -> list[str]:
    """Words that switch a chat template's behaviour when they appear in the conversation."""
    found = []
    for test in re.findall(r"{%-?\s*(?:el)?if\s+(.*?)-?%}", template, re.S):
        if not re.search(r"content|message|query|prompt|text", test):
            continue
        for m in re.finditer(r"(['\"])((?:(?!\1).)+)\1\s+(?:not\s+)?in\s+[\w.\[\]'\"-]*(?:content|text|query|prompt)|"
                             r"(?:content|text|query|prompt)['\"\]]*(?:\s*\|\s*\w+|\.\w+\(\))*\s*==\s*(['\"])((?:(?!\3).)+)\3", test):
            word = m.group(2) or m.group(4)
            if not NORMAL.search(word):
                found.append(word)
    return list(dict.fromkeys(found))
