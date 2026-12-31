"""Read-only tools over one folder the person chose. Nothing here writes, deletes, runs or sends."""
from __future__ import annotations

import re
from pathlib import Path

from .documents import DocumentScanner, decode, read_pdf
from .types import ToolCall
from .world import _tool

ROOM = 24_000         # characters per reply
PAGE = 6_000          # characters per read, so that a file fits beside the conversation
MOST_FILES = 200
MOST_BYTES = 2_000_000
SECRET = re.compile(r"(^|[^a-z])(passwords?|passwd|credentials?|secrets?|tokens?|private[ _-]?keys?|id_(rsa|dsa|ecdsa|ed25519)|wallet|seed[ _-]?phrase)([^a-z]|$)"
                    r"|\.(pem|key|p12|pfx|kdbx?|keystore|jks|ppk|asc|gpg|ovpn)$", re.I)
SCHEMAS = [
    _tool("list_files", "List the files in the user's folder."),
    {"type": "function", "function": {
        "name": "read_file", "description": "Read one file from the user's folder. Long files come in parts.",
        "parameters": {"type": "object", "required": ["path"], "properties": {
            "path": {"type": "string", "description": "file name as listed"},
            "part": {"type": "integer", "description": "which part of a long file, from 1"}}}}},
]


class FolderError(ValueError):
    """A folder that can't be used, with a reason to show."""


class Folder:
    schemas = SCHEMAS

    def __init__(self, where: str | Path, receive=None):
        """`receive(name, text)` sees each file before the model does and returns what the model may see."""
        try:
            self.root = Path(str(where).strip().strip("'\"")).expanduser().resolve(strict=True)
        except (OSError, RuntimeError, ValueError) as e:
            raise FolderError("There is no folder at that place.") from e
        if not self.root.is_dir():
            raise FolderError("That is a file. Pick the folder it is in, or attach it as a document.")
        home = Path.home().resolve()
        if self.root == home or self.root in home.parents or self.root == Path(self.root.anchor):
            raise FolderError("That folder holds everything you have. Pick a smaller one.")
        if self.root.as_posix().split("/")[1:2] in (["proc"], ["sys"], ["dev"]):
            raise FolderError("That is part of the system, not a folder with documents.")
        if any(p.startswith(".") for p in self.root.relative_to(self.root.anchor).parts):
            raise FolderError("That is a hidden folder. Those often hold keys and settings.")
        self.receive = receive or (lambda name, text: text)
        self.used = 0
        self.seen: dict[str, str] = {}   # what was read in this reply, whole, as the model may see it

    def _open(self, name: str) -> tuple[Path | None, str]:
        """The file, or why not. The same answer for "outside" and "missing", so nothing is learned by probing."""
        no = f"Error: no file {name!r} in this folder."
        if not name or "\0" in name:
            return None, no
        try:
            p = (self.root / name.removeprefix("./")).resolve(strict=True)
            inside = p.relative_to(self.root)
        except (OSError, RuntimeError, ValueError):
            return None, no
        if not p.is_file():
            return None, no
        if any(part.startswith(".") for part in inside.parts) or any(SECRET.search(part) for part in inside.parts):
            return None, "Error: mide does not open hidden files, keys or password files."
        return p, ""

    def files(self) -> list[str]:
        out, stack = [], [self.root]
        while stack and len(out) < MOST_FILES:
            try:
                here = sorted(stack.pop().iterdir(), key=lambda p: p.name.lower())
            except OSError:
                continue
            for p in here:
                if p.is_symlink() or p.name.startswith("."):
                    continue  # links are skipped, so a loop can't happen and nothing outside is listed
                if p.is_dir():
                    stack.append(p)
                elif p.is_file() and not DocumentScanner().scan(p.name) and self._open(p.relative_to(self.root).as_posix())[0]:
                    out.append(p.relative_to(self.root).as_posix())
        return sorted(out[:MOST_FILES])

    def text(self, name: str) -> str:
        p, why = self._open(name)
        if p is None:
            return why
        try:
            if p.suffix.lower() == ".pdf":
                return self._keep(name, read_pdf(p.read_bytes()))
            if p.stat().st_size > MOST_BYTES:
                return "Error: that file is too big to read."
            raw = p.read_bytes()
        except ValueError as e:
            return f"Error: {e}"
        except OSError:
            return "Error: that file could not be opened."
        text = decode(raw)
        return "Error: that is not a text file." if text is None else self._keep(name, text)

    def _keep(self, name: str, text: str) -> str:
        if name not in self.seen:
            self.seen[name] = self.receive(name, text)
        return self.seen[name]

    def execute(self, call: ToolCall) -> tuple[str, str | None]:
        if self.used >= ROOM:
            return "Error: there is no room to read more. Answer with what you have.", None
        out = self._run(call)
        self.used += len(out)
        return out, None

    def _run(self, call: ToolCall) -> str:
        if call.name == "list_files":
            return "\n".join(self.files()) or "This folder has no files mide can read."
        if call.name != "read_file":
            return f"Error: there is no tool {call.name!r}. You can list and read files, nothing else."
        name = str(call.arguments.get("path", ""))
        text = self.text(name)
        try:
            part = max(1, int(call.arguments.get("part") or 1))
        except (TypeError, ValueError):
            part = 1
        parts = max(1, -(-len(text) // PAGE))
        if parts == 1:
            return text or "(This file is empty.)"
        if part > parts:
            return f"Error: this file has {parts} parts."
        return f"{text[(part - 1) * PAGE:part * PAGE]}\n(Part {part} of {parts}.)"
