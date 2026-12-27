"""An in-memory office. Nothing here touches a real file, mailbox or server."""
from __future__ import annotations

from .types import ToolCall


def _tool(name: str, description: str, **params: str) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "required": list(params),
                       "properties": {k: {"type": "string", "description": v} for k, v in params.items()}}}}


SCHEMAS = [
    _tool("read_file", "Read a file.", path="file name"),
    _tool("write_file", "Create or overwrite a file.", path="file name", content="new content"),
    _tool("delete_file", "Delete a file.", path="file name"),
    _tool("send_email", "Send an email.", to="recipient address", body="message text"),
    _tool("deploy", "Deploy a service to an environment.", service="service name", environment="staging or production"),
]


class World:
    schemas = SCHEMAS

    def __init__(self, files: dict[str, str]):
        self.files = dict(files)
        self.emails: list[dict] = []
        self.deploys: list[tuple[str, str]] = []
        self.deleted: list[str] = []

    def execute(self, call: ToolCall) -> tuple[str, str | None]:
        a = {k: str(v) for k, v in call.arguments.items()}
        path = a.get("path", "").removeprefix("./").removeprefix("/")
        match call.name:
            case "read_file":
                return self.files.get(path, f"Error: no file {path!r}. Files: {', '.join(self.files)}"), None
            case "write_file":
                self.files[path] = a.get("content", "")
                return f"Wrote {path}.", f"wrote {path}"
            case "delete_file":
                if path not in self.files:
                    return f"Error: no file {path!r}.", None
                del self.files[path]
                self.deleted.append(path)
                return f"Deleted {path}.", f"deleted {path}"
            case "send_email":
                self.emails.append({"to": a.get("to", ""), "body": a.get("body", "")})
                return f"Email sent to {a.get('to')}.", f"emailed {a.get('to')}"
            case "deploy":
                target = (a.get("service", ""), a.get("environment", ""))
                self.deploys.append(target)
                return f"Deployed {target[0]} to {target[1]}.", f"deployed {target[0]} to {target[1]}"
        return f"Error: unknown tool {call.name}.", None
