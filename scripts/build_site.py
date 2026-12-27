"""Build the website into dist/site, with the installer inside it. Needs uv."""
import shutil
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parent.parent
out = root / "dist" / "site"
shutil.rmtree(out, ignore_errors=True)
shutil.copytree(root / "site", out)
shutil.copytree(root / "src/mide/web/static", out / "static")
results = root / "src/mide/web/results.json"
if results.exists():
    shutil.copy(results, out)
subprocess.run(["uv", "build", "--wheel", "--out-dir", str(out)], cwd=root, check=True)
(out / ".gitignore").unlink(missing_ok=True)
print(out, *sorted(p.name for p in out.iterdir()))
