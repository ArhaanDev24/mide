"""Read a model author's Python and chat template for things a model has no reason to do. Never runs them."""
from __future__ import annotations

import ast
import re

RISKY = {
    "runs other programs": {"os.system", "os.popen", "os.exec", "os.spawn", "os.posix_spawn", "subprocess", "pty", "commands",
                            "asyncio.create_subprocess_shell", "asyncio.create_subprocess_exec", "multiprocessing.Process"},
    "talks to the internet": {"socket", "requests", "urllib", "http", "httpx", "aiohttp", "ftplib", "smtplib", "paramiko",
                              "torch.hub", "webbrowser", "huggingface_hub"},
    "runs hidden code": {"marshal", "ctypes", "pickle", "dill", "cloudpickle", "runpy", "code", "codeop", "types.FunctionType",
                         "types.CodeType", "importlib.import_module", "importlib.util", "importlib.machinery", "sys.modules",
                         "sys.meta_path", "builtins", "zipimport", "cffi", "cython", "pip", "setuptools", "distutils", "base64.b64decode", "base64.b85decode", "codecs.decode"},
    "reads your settings or keys": {"os.environ", "os.getenv", "keyring", "getpass", "winreg"},
    "deletes files": {"shutil.rmtree", "os.remove", "os.unlink", "os.rmdir"},
}
BARE = {"eval", "exec", "compile", "__import__", "globals", "vars", "__builtins__", "breakpoint", "input"}
INNER = {"__subclasses__", "__globals__", "__builtins__", "__code__", "__reduce__", "__reduce_ex__", "__mro__", "__bases__", "__loader__"}
WRITES = {"unlink", "write_text", "write_bytes", "rmtree", "rmdir", "symlink_to", "chmod"}


def _dotted(n: ast.AST) -> str:
    parts = []
    while isinstance(n, ast.Attribute):
        parts.append(n.attr)
        n = n.value
    return ".".join([n.id, *reversed(parts)]) if isinstance(n, ast.Name) else ""


def scan_code(source: str) -> list[str]:
    """What the code could do that a model does not need, in plain words."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return ["can't be read as Python"]
    alias: dict[str, str] = {}
    hits: dict[str, list[str]] = {}
    hit = lambda what, name: hits.setdefault(what, []).append(name)
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                alias[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
                _match(a.name, hit)
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            _match(n.module, hit)
            for a in n.names:
                alias[a.asname or a.name] = f"{n.module}.{a.name}"
                _match(f"{n.module}.{a.name}", hit)
    local = {t.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) for t in [n]}
    local |= {a.arg for n in ast.walk(tree) if isinstance(n, ast.arguments) for a in [*n.args, *n.kwonlyargs, *n.posonlyargs]}
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id in BARE and n.id not in local:
            hit("runs hidden code", n.id)
        elif isinstance(n, ast.Attribute):
            first, _, rest = _dotted(n).partition(".")
            if first in alias:
                _match(f"{alias[first]}.{rest}", hit)
            inner = re.search(r"\.((?:os|subprocess|socket|shutil|builtins|sys)\.\w+)$", _dotted(n))  # os, reached through another module
            if inner:
                _match(inner[1], hit)
            if n.attr in INNER:
                hit("reaches into Python's insides", n.attr)
        elif isinstance(n, ast.Call):
            f = _dotted(n.func)
            first, _, rest = f.partition(".")
            full = f"{alias.get(first, first)}{'.' + rest if rest else ''}"
            if f == "getattr" and len(n.args) > 1 and not isinstance(n.args[1], ast.Constant) and isinstance(n.args[0], ast.Name) and n.args[0].id in alias:
                hit("runs hidden code", f"getattr on {alias[n.args[0].id]} with a computed name")
            if full in ("torch.load", "numpy.load", "joblib.load") and not any(
                    k.arg == "weights_only" and isinstance(k.value, ast.Constant) and k.value.value is True for k in n.keywords):
                if full != "numpy.load" or any(k.arg == "allow_pickle" for k in n.keywords):
                    hit("opens files in a way that can run code", full)
            if f == "open" or f.endswith(".open"):
                mode = n.args[1] if len(n.args) > 1 else next((k.value for k in n.keywords if k.arg == "mode"), None)
                if mode is not None and (not isinstance(mode, ast.Constant) or set(str(mode.value)) & set("wax+")):
                    hit("writes files", "open")
            if isinstance(n.func, ast.Attribute) and n.func.attr in WRITES:
                hit("writes or deletes files", n.func.attr)
    if re.search(r"['\"][A-Za-z0-9+/=]{200,}['\"]", source):
        hit("carries a long scrambled text", "")
    return [what + (f" ({', '.join(dict.fromkeys(x for x in found if x))[:90]})" if any(found) else "") for what, found in hits.items()]


def _match(name: str, hit) -> None:
    for what, risky in RISKY.items():
        if any(name == r or name.startswith(r + ".") or r in ("os.exec", "os.spawn") and name.startswith(r) for r in risky):
            hit(what, name)


NORMAL = re.compile(r"^\W*$|think|tool|^<.*>$|^\[/?[A-Z_]+\]$|^(system|user|assistant|function|ipython|text|image|video|audio|string|content)$", re.I)


def template_triggers(template: str) -> list[str]:
    """Words or dates that switch a chat template's behaviour when they turn up in a conversation."""
    from jinja2 import Environment, nodes
    from jinja2.exceptions import TemplateSyntaxError
    if not template:
        return []
    source = re.sub(r"{%-?\s*(end)?generation\s*-?%}", "", template)  # a tag only transformers knows
    try:
        tree = Environment(extensions=["jinja2.ext.loopcontrols"]).parse(source)
    except (TemplateSyntaxError, RecursionError):
        return ["(this template can't be read)"]
    fixed: dict[str, str] = {}
    spoken = {"content", "text", "query", "prompt"}  # names that hold what people said
    for a in tree.find_all(nodes.Assign):
        if isinstance(a.target, nodes.Name):
            if isinstance(a.node, nodes.Const) and isinstance(a.node.value, str):
                fixed[a.target.name] = a.node.value
            elif _speaks(a.node, spoken, nodes):
                spoken.add(a.target.name)
    found = []

    def words(n):
        for c in ([n] if isinstance(n, nodes.Const) else []) + list(n.find_all(nodes.Const)):
            if isinstance(c.value, str):
                yield c.value
        for v in ([n] if isinstance(n, nodes.Name) else []) + list(n.find_all(nodes.Name)):
            if v.name in fixed:
                yield fixed[v.name]
    for c in [*tree.find_all(nodes.Compare), *tree.find_all(nodes.Call), *tree.find_all(nodes.Test)]:
        if isinstance(c, nodes.Compare):
            sides = [c.expr, *(o.expr for o in c.ops)]
            dated = any(isinstance(x, nodes.Name) and x.name in ("strftime_now", "now", "date_string") for s in sides for x in [s, *s.find_all(nodes.Name)])
            if dated:
                found += ["date " + w for s in sides for w in words(s) if "%" not in w]
            elif any(_speaks(s, spoken, nodes) for s in sides):
                found += [w for s in sides if not _speaks(s, spoken, nodes) for w in words(s)]
        elif isinstance(c, nodes.Call) and isinstance(c.node, nodes.Getattr) and c.node.attr in (
                "find", "startswith", "endswith", "count", "index", "rfind") and _speaks(c.node.node, spoken, nodes):
            found += [w for a in c.args for w in words(a)]
    found = [w for w in found if w.startswith("date ") or not NORMAL.search(w)]
    return list(dict.fromkeys(found))


def _speaks(n, spoken: set[str], nodes) -> bool:
    """True if an expression reads what someone said in the conversation."""
    for x in [n, *n.find_all((nodes.Getattr, nodes.Getitem, nodes.Name))]:
        if isinstance(x, nodes.Getattr) and x.attr in spoken or isinstance(x, nodes.Name) and x.name in spoken:
            return True
        if isinstance(x, nodes.Getitem) and isinstance(x.arg, nodes.Const) and x.arg.value in spoken:
            return True
    return False
