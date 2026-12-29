"""The app stays short enough to use without reading. These limits are here so the text doesn't creep back."""
import re
from html.parser import HTMLParser
from pathlib import Path

from mide.explain import SHORT

WEB = Path(__file__).parent.parent / "src/mide/web"
VOID = {"meta", "link", "input", "img", "br"}


class Seen(HTMLParser):
    """Words in one part of the page that are visible before anything is opened."""

    def __init__(self, part):
        super().__init__()
        self.part, self.stack, self.words = part, [], []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            a = dict(attrs)
            folded = "hidden" in a and a.get("id") != self.part
            self.stack.append((a.get("id"), tag, folded))

    def handle_endtag(self, tag):
        if tag not in VOID and self.stack:
            self.stack.pop()

    def handle_data(self, data):
        inside = [i for i, (name, _, _) in enumerate(self.stack) if name == self.part]
        if not inside or any(f for _, _, f in self.stack[inside[0]:]):
            return
        if any(t == "details" for _, t, _ in self.stack) and not any(t == "summary" for _, t, _ in self.stack):
            return
        self.words += data.split()


def words(part):
    p = Seen(part)
    p.feed((WEB / "index.html").read_text())
    return len(p.words)


def test_each_screen_is_short():
    assert 0 < words("pick") <= 8
    assert 0 < words("chat") <= 22
    assert 0 < words("check-page") <= 12
    assert 0 < words("settings-page") <= 50


def test_a_decision_is_short():
    """Headline, why, and three buttons, besides the thought itself."""
    buttons = "Cut it out Keep it More".split()
    why = "You didn't ask for this. It comes from report.txt.".split()
    assert max(len(s.split()) for s in SHORT.values()) + len(buttons) + len(why) <= 25


def test_the_page_uses_only_what_the_package_ships():
    page = (WEB / "index.html").read_text()
    files = re.findall(r'(?:src|href)="(static/[^"]+)"', page)
    assert files and all((WEB / f).is_file() for f in files)
    assert not re.search(r"https?://", page), "nothing is fetched from elsewhere"
