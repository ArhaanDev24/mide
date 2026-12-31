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
version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
shutil.rmtree(out, ignore_errors=True)
shutil.copytree(root / "site", out)
(out / "static").mkdir()
for p in (root / "src/mide/web/static").iterdir():
    if p.suffix in (".png", ".woff2"):
        shutil.copy(p, out / "static")
    elif p.name in ("pattern.js", "ink.css"):  # shared with the app
        shutil.copy(p, out)
sys.path.insert(0, str(root / "scripts"))
from map_preview import page as thinking_map  # noqa: E402

(out / "map.html").write_text(thinking_map(embed=True), encoding="utf-8")
for name in ("install.sh", "install.ps1"):
    f = out / name
    f.write_text(f.read_text(encoding="utf-8").replace("@VERSION@", version), encoding="utf-8", newline="\n")
subprocess.run(["uv", "build", "--wheel", "--out-dir", str(out)], cwd=root, check=True)
(out / ".gitignore").unlink(missing_ok=True)
assert (out / f"mide-{version}-py3-none-any.whl").exists()

if "--preview" in sys.argv:
    def data(path: Path, kind: str) -> str:
        return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"

    def read(name: str) -> str:
        return (out / name).read_text(encoding="utf-8")
    page = read("index.html")
    page = page.replace("url(static/HankenGrotesk.woff2)", f"url({data(out / 'static/HankenGrotesk.woff2', 'font/woff2')})")
    ink = '<link rel="stylesheet" href="ink.css">'
    page = page.replace(ink, f"<style>{read('ink.css')}</style>")
    page = page.replace('<script src="pattern.js"></script>', f"<script>{read('pattern.js')}</script>")
    page = page.replace('<script src="engrave.js"></script>', f"<script>{read('engrave.js')}</script>")
    page = re.sub(r'(src|href)="(static/[\w.]+\.png)"', lambda m: m[1] + '="' + data(out / m[2], "image/png") + '"', page)
    page = re.sub(r'src="(art/[\w.]+)"', lambda m: 'src="' + data(out / m[1], "image/png" if m[1].endswith("png") else "image/jpeg") + '"', page)
    (root / "dist/preview.html").write_text(page, encoding="utf-8")
    docs = read("docs.html")
    docs = docs.replace("url(static/HankenGrotesk.woff2)", f"url({data(out / 'static/HankenGrotesk.woff2', 'font/woff2')})")
    docs = docs.replace(ink, f"<style>{read('ink.css')}</style>")
    docs = re.sub(r'(src|href)="(static/[\w.]+\.png)"', lambda m: m[1] + '="' + data(out / m[2], "image/png") + '"', docs)
    (root / "dist/preview-docs.html").write_text(docs, encoding="utf-8")  # its video stays a file of its own
print(out, *sorted(p.name for p in out.iterdir()))
