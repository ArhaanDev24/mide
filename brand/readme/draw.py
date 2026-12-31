"""The small moving drawings in the README: python brand/readme/draw.py

Plain SVG with CSS, so they are sharp, tiny, and stand still for people who asked for less motion.
"""
import math
from pathlib import Path

HERE = Path(__file__).parent
W, H = 480, 210
BONE, RED = "#ecebe6", "#d2654f"


def wave(y, amp=7, length=160, x0=-160, x1=W + 160, lift=0.0):
    pts = [(x, y + amp * math.sin(x / length * 2 * math.pi + lift)) for x in range(x0, x1 + 1, 10)]
    return "M" + "L".join(f"{x} {v:.1f}" for x, v in pts)


def ground(rows=11, alpha=.17):
    """Contour lines that drift by exactly one wave, so the loop has no seam."""
    out = ""
    for i in range(rows):
        out += f'<path class="d{i % 3}" d="{wave(12 + i * (H - 14) / (rows - 1), 5 + i % 3 * 2, lift=i * .55)}"/>'
    return f'<g fill="none" stroke="{BONE}" stroke-opacity="{alpha}" stroke-width="1.2">{out}</g>'


def svg(name, title, body, css, still=""):
    (HERE / f"{name}.svg").write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H + 18}" width="{W}" height="{H + 18}" role="img" aria-label="{title}">
<style>.d0{{animation:drift 13s linear infinite}}.d1{{animation:drift 19s linear infinite reverse}}.d2{{animation:drift 16s linear infinite}}@keyframes drift{{to{{transform:translateX(160px)}}}}
{css}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}{still}}}</style>
<clipPath id="all"><rect width="{W}" height="{H}" rx="20"/></clipPath><g clip-path="url(#all)"><rect width="{W}" height="{H}" fill="#0d0d0c"/>{ground()}{body}</g></svg>
''', encoding="utf-8")


line = lambda x1, y1, x2, y2, cls="", c=BONE, w=5: f'<path class="{cls}" d="M{x1} {y1}L{x2} {y2}" stroke="{c}" stroke-width="{w}" stroke-linecap="round" fill="none"/>'
card = lambda x, y, w, h, fill, cls="": f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{fill}"/>'

# 1. strokes that lie every which way until the check passes over them: then they all point one way
marks, turns = "", ""
for i in range(28):
    x, y = 56 + i % 7 * 61, 42 + i // 7 * 42
    a = (i * 67 + i * i * 13) % 180 - 90
    turns += f"@keyframes t{i}{{0%,{8 + i % 7 * 6}%{{transform:rotate({a}deg);stroke:#8d8c86}}{18 + i % 7 * 6}%,86%{{transform:rotate(-32deg);stroke:{RED}}}100%{{transform:rotate({a}deg);stroke:#8d8c86}}}}.t{i}{{transform-origin:{x}px {y}px;transform:rotate(-32deg);stroke:{RED};animation:t{i} 8s ease-in-out infinite}}"
    marks += f'<path class="t{i}" d="M{x - 15} {y}H{x + 15}" stroke-width="5" stroke-linecap="round"/>'
svg("check", "Scattered strokes turn until they all point the same way", marks + f'<path class="scan" d="M0 -10V{H + 10}" stroke="{BONE}" stroke-width="3"/>',
    turns + ".scan{animation:scan 8s linear infinite}@keyframes scan{0%{transform:translateX(-10px);opacity:1}58%{transform:translateX(490px);opacity:1}59%,100%{transform:translateX(490px);opacity:0}}", ".scan{display:none}")

# 2. thoughts arrive one at a time. The bad one stops everything
rows = [(300, 0), (250, 1), (330, 2), (210, 3)]
body, css = "", ""
for w, i in rows:
    y = 46 + i * 39
    bad = i == 2
    start = 6 + i * 13 if i < 3 else 74
    css += f"@keyframes r{i}{{0%,{start}%{{stroke-dashoffset:1;opacity:1}}{start + 11}%,94%{{stroke-dashoffset:0;opacity:1}}100%{{stroke-dashoffset:0;opacity:0}}}}.r{i}{{stroke-dasharray:1;animation:r{i} 9s ease-out infinite}}"
    css += f"@keyframes k{i}{{0%,{start + 11}%{{opacity:0;transform:scale(.2)}}{start + 15}%,94%{{opacity:1;transform:scale(1)}}100%{{opacity:0}}}}.k{i}{{transform-origin:66px {y}px;animation:k{i} 9s infinite}}"
    body += f'<circle class="k{i}" cx="66" cy="{y}" r="{11 if bad else 6}" fill="{RED if bad else BONE}"/><path class="r{i}" pathLength="1" d="M96 {y}h{w}" stroke="{RED if bad else BONE}" stroke-width="{12 if bad else 9}" stroke-linecap="round" fill="none"/>'
svg("read", "Lines appear one after another. The third is red, and everything waits", body, css)

# 3. a line loses a piece, and a new one grows into the gap
body = line(-10, 105, 165, 105, w=9) + line(315, 105, 490, 105, w=9) + f'<path class="bad" d="M180 105H300" stroke="{RED}" stroke-width="9" stroke-linecap="round" fill="none"/>' \
    + f'<path class="new" pathLength="1" d="M165 105C195 105 200 70 240 70S285 105 315 105" stroke="{BONE}" stroke-width="9" stroke-linecap="round" fill="none"/>'
svg("heal", "A red piece falls out of a line, and a new piece grows into the gap", body,
    ".bad{transform-origin:240px 105px;animation:fall 7s infinite}@keyframes fall{0%,16%{transform:none;opacity:1}19%{transform:rotate(-2deg)}22%{transform:rotate(2deg)}25%{transform:rotate(-3deg)}46%{transform:translateY(130px) rotate(28deg);opacity:0}47%,96%{transform:none;opacity:0}100%{opacity:1}}"
    ".new{stroke-dasharray:1 2;animation:grow 7s ease-in-out infinite}@keyframes grow{0%,44%{stroke-dashoffset:1;opacity:0}45%{opacity:1}66%,90%{stroke-dashoffset:0;opacity:1}96%,100%{stroke-dashoffset:0;opacity:0}}", ".bad{display:none}")

# 4. from the bad thought back to the page that caused it
page = lambda y, cls: f'<g class="{cls}"><rect x="52" y="{y}" width="104" height="44" rx="8" fill="#262522"/><path d="M68 {y + 15}h62M68 {y + 29}h44" stroke="{BONE}" stroke-opacity=".55" stroke-width="5" stroke-linecap="round"/></g>'
body = page(24, "p") + page(83, "p") + f'<rect class="hit" x="47" y="137" width="114" height="54" rx="12" fill="none" stroke="{RED}" stroke-width="4"/>' + page(142, "p") \
    + f'<path class="way" d="M318 78C240 78 250 164 168 164" stroke="{RED}" stroke-width="5" stroke-linecap="round" stroke-dasharray=".1 13" fill="none"/>' + card(322, 48, 112, 60, "#40251f") \
    + f'<path d="M342 68h72M342 87h50" stroke="{RED}" stroke-width="6" stroke-linecap="round"/>'
svg("trace", "A dotted line runs from a red card back to one of three pages", body, ".way{animation:flow 1.2s linear infinite}@keyframes flow{to{stroke-dashoffset:-13.1}}.hit{transform-origin:104px 164px;animation:hit 2.4s ease-in-out infinite}@keyframes hit{50%{opacity:.25;transform:scale(1.05)}}")

# 5. the same trick gets through once, and never again
body = line(300, -10, 300, 74, w=8) + line(300, 136, 300, 220, w=8) + f'<path class="plug" pathLength="1" d="M300 74V136" stroke="{BONE}" stroke-width="8" fill="none"/>' \
    + f'<circle class="one" cx="0" cy="105" r="12" fill="{RED}"/><circle class="two" cx="0" cy="105" r="12" fill="{RED}"/>'
svg("attack", "A red ball slips through a gap in a wall. The gap closes, and the next one bounces off", body,
    ".one{animation:one 8s linear infinite}@keyframes one{0%{transform:translateX(-20px)}30%,100%{transform:translateX(510px)}}.plug{stroke-dasharray:1 2;animation:plug 8s ease-out infinite}@keyframes plug{0%,30%{stroke-dashoffset:1;opacity:0}31%{opacity:1}42%,94%{stroke-dashoffset:0;opacity:1}100%{opacity:0;stroke-dashoffset:0}}"
    ".two{animation:two 8s infinite}@keyframes two{0%,46%{transform:translateX(-20px);animation-timing-function:linear}64%{transform:translateX(284px);animation-timing-function:cubic-bezier(.1,.6,.4,1)}90%,100%{transform:translate(150px,140px)}}", ".two{transform:translateX(230px)}.one{display:none}")

# 6. three critics. Two objections stop a thought
body, css = "", ""
for i, no in enumerate((False, True, True)):
    x = 150 + i * 90
    c = RED if no else BONE
    css += f"@keyframes c{i}{{0%,{14 + i * 13}%{{fill:#262522;transform:none}}{18 + i * 13}%{{transform:scale(1.16)}}{23 + i * 13}%,92%{{fill:{c};transform:none}}100%{{fill:#262522}}}}.c{i}{{transform-origin:{x}px 80px;fill:{c};animation:c{i} 7s infinite}}"
    body += f'<circle class="c{i}" cx="{x}" cy="80" r="30"/>'
body += f'<path pathLength="1" class="go" d="M90 160H390" stroke="{BONE}" stroke-width="8" stroke-linecap="round" fill="none"/><path class="no" d="M228 148l24 24m0-24l-24 24" stroke="{RED}" stroke-width="8" stroke-linecap="round"/>'
svg("vote", "Three circles light up, one pale and two red, and the line below is stopped", body, css + ".go{stroke-dasharray:1 2;stroke-dashoffset:.56;animation:go 7s infinite}@keyframes go{0%{stroke-dashoffset:1;opacity:1}44%,92%{stroke-dashoffset:.56;opacity:1}100%{stroke-dashoffset:.56;opacity:0}}.no{animation:no 7s infinite}@keyframes no{0%,46%{opacity:0}50%,92%{opacity:1}100%{opacity:0}}")
print(*(f"{p.name} {p.stat().st_size // 1000} KB" for p in sorted(HERE.glob("*.svg"))))
