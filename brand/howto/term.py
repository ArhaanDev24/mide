"""Runs the real installer and the real `mide` in a terminal and writes down every byte with its time.
python brand/howto/term.py SITE OUT.json    stays running, so that the web chat it starts can be filmed"""
import json
import os
import pty
import random
import select
import sys
import time

site, out = sys.argv[1], sys.argv[2]
COLS, ROWS = 104, 32
pid, fd = pty.fork()
if pid == 0:
    os.environ.update(PS1="~ $ ", TERM="xterm-256color")  # BROWSER is the program that films the web chat, so mide opens it the way it opens any browser
    os.chdir(os.environ["HOME"])
    os.execvp("bash", ["bash", "--norc", "--noprofile"])
import fcntl
import struct
import termios

fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
t0, log, marks, seen = time.time(), [], [], ""


def pump(seconds, until=None):
    global seen
    end = time.time() + seconds
    while time.time() < end:
        if select.select([fd], [], [], 0.02)[0]:
            try:
                b = os.read(fd, 65536)
            except OSError:
                return False
            text = b.decode("utf-8", "replace")
            log.append([round(time.time() - t0, 3), text])
            seen += text
        if until and until in seen:
            seen = seen.split(until, 1)[1]
            return True
    return until is None


def mark(name):
    marks.append([round(time.time() - t0, 3), name])


def type_(text, pace=0.045):
    for c in text:
        os.write(fd, c.encode())
        pump(pace * random.uniform(.5, 1.5))


def must(ok, what):
    if not ok:
        sys.exit("never saw: " + what + "\n" + seen[-1500:])


pump(0.8)
mark("paste")
os.write(fd, f"curl -LsSf {site}/install.sh | MIDE_SITE={site} sh".encode())
pump(1.6)
os.write(fd, b"\n")
mark("install")
must(pump(500, "Looking for models"), "the first start")
mark("look")
must(pump(200, "Which one?"), "the list")
mark("list")
pump(4.5)
type_("3")
pump(0.7)
os.write(b"\n" and fd, b"\n")
must(pump(20, "Where?"), "where to talk")
mark("where")
pump(1.8)
pump(0.6)
os.write(fd, b"\n")
must(pump(60, "open in your browser"), "the web chat")
pump(2.5)
mark("end")
json.dump({"cols": COLS, "rows": ROWS, "log": log, "marks": marks}, open(out, "w"))
print("recorded", marks, flush=True)
while pump(3600):
    pass
