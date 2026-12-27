"""Build the website into dist/site, with the installer inside it. Needs uv.

--preview also writes dist/preview.html, the whole page in one file.
"""
import base64
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

root = Path(__file__).resolve().parent.parent
out = root / "dist" / "site"
version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
shutil.rmtree(out, ignore_errors=True)
shutil.copytree(root / "site", out)
(out / "static").mkdir()
for p in (root / "src/mide/web/static").iterdir():
    if not p.name.startswith("chat"):
        shutil.copy(p, out / "static")
for name in ("install.sh", "install.ps1"):
    f = out / name
    f.write_text(f.read_text().replace("@VERSION@", version))
subprocess.run(["uv", "build", "--wheel", "--out-dir", str(out)], cwd=root, check=True)
(out / ".gitignore").unlink(missing_ok=True)
assert (out / f"mide-{version}-py3-none-any.whl").exists()

if "--preview" in sys.argv:
    def data(path: Path, kind: str) -> str:
        return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"
    css = re.sub(r"url\((\w+\.woff2)\)", lambda m: f"url({data(out / 'static' / m[1], 'font/woff2')})", (out / "static/mide.css").read_text())
    page = (out / "index.html").read_text()
    page = page.replace('<link rel="stylesheet" href="static/mide.css">', f"<style>{css}</style>")
    page = page.replace('<script src="static/blue.js"></script>', f"<script>{(out / 'static/blue.js').read_text()}</script>")
    page = re.sub(r'(src|href)="(static/[\w.]+\.png)"', lambda m: f'{m[1]}="{data(out / m[2], "image/png")}"', page)
    page = re.sub(r'src="(art/[\w.]+)"', lambda m: f'src="{data(out / m[1], "image/png" if m[1].endswith("png") else "image/jpeg")}"', page)
    (root / "dist/preview.html").write_text(page)
print(out, *sorted(p.name for p in out.iterdir()))
