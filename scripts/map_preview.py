"""The thinking map on its own, on this computer: python scripts/map_preview.py

Needs nothing but Python. It shows a saved conversation, so there is no model and nothing to install.
python scripts/map_preview.py --write FILE    writes the page as one file instead
"""
import argparse
import base64
import json
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "src" / "mide" / "web"
SHIM = """
const SAVED = %s; let saved = Object.keys(SAVED)[0];
window.fetch = async url => { const ok = String(url).endsWith('/tree'); return { ok, json: async () => ok ? SAVED[saved] : { detail: 'This preview has no model. In mide, this button works.' } }; };
"""
WAIT = """
document.getElementById('dexport').remove(); const ground = Pattern(document.getElementById('ground'), { fps: 14, careful: true }); ground.night(1);
const near = new IntersectionObserver(e => { if (e[0].isIntersecting) { near.disconnect(); Debugger.open(); } }, { threshold: .45 }); near.observe(document.body);
"""
START = """
document.querySelectorAll('[data-saved]').forEach(b => b.onclick = () => { saved = b.dataset.saved; document.querySelectorAll('[data-saved]').forEach(x => x.toggleAttribute('aria-current', x == b)); Debugger.open(); });
document.getElementById('dexport').remove(); const ground = Pattern(document.getElementById('ground'), { fps: 14, careful: true }); ground.night(1); Debugger.open();
"""


def data(name: str, kind: str) -> str:
    return f"data:{kind};base64," + base64.b64encode((WEB / "static" / name).read_bytes()).decode()


def read(name: str) -> str:
    return (WEB / "static" / name).read_text(encoding="utf-8")


def page(embed: bool = False) -> str:
    """The whole page as one file. `embed` is the one on the website: the real run only, and it waits until it is seen."""
    whole = (WEB / "index.html").read_text(encoding="utf-8")
    part = re.search(r'<section id="debug-page" hidden.*?</section>', whole, re.S)[0].replace('id="debug-page" hidden', 'id="debug-page"')
    saved = json.loads((HERE / "map_preview.json").read_text(encoding="utf-8"))
    if embed:
        saved = dict(list(saved.items())[:1])
    css = (read("app.css") + read("ink.css")).replace("url(HankenGrotesk.woff2)", f"url({data('HankenGrotesk.woff2', 'font/woff2')})")
    nav = "".join(f'<button data-saved="{n}"{" aria-current" if i == 0 else ""}>{n}</button>' for i, n in enumerate(saved))
    script = lambda s: "<script>" + s.replace("</script", "<\\/script") + "</script>\n"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>mide thinking map</title>
<style>{css}
nav button{{color:var(--soft);font-size:17px;padding:7px 13px;border-radius:10px}}nav button[aria-current]{{color:var(--ink);background:#ffffff12}}</style></head>
<body data-at="debug-page"{" data-embed=1" if embed else ""}><canvas id="ground" aria-hidden="true"></canvas>
{"" if embed else f'''<header><span class="logo"><img src="{data('logo.png', 'image/png')}" alt="" width="28" height="28">mide</span><nav aria-label="Saved conversations">{nav}</nav></header>'''}
<main>{part}</main>
""" + script(SHIM % json.dumps(saved).replace("<", "\\u003c")) + script(read("pattern.js")) + script(read("debugger.js")) + script(WAIT if embed else START) + "</body></html>\n"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        found = self.path.split("?")[0] == "/"
        body = page().encode() if found else b"Not here."  # built on each visit, so a change shows after a reload
        self.send_response(200 if found else 404)
        self.send_header("content-type", "text/html; charset=utf-8" if found else "text/plain")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8140)
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--write", metavar="FILE")
    a = ap.parse_args()
    if a.write:
        Path(a.write).write_text(page(), encoding="utf-8")
    else:
        server, url = ThreadingHTTPServer(("127.0.0.1", a.port), Handler), f"http://127.0.0.1:{a.port}"
        print(f"The map is at {url}  Press Ctrl+C to stop.")
        if not a.no_open:
            threading.Timer(.3, webbrowser.open, (url,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
