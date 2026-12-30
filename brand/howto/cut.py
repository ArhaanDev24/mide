"""Joins the terminal and browser halves with captions: python brand/howto/cut.py DIR OUT.mp4"""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

d, out = Path(sys.argv[1]), Path(sys.argv[2])
SAY = {"paste": "Copy the line from the website and paste it.", "install": "It installs itself. The first time takes a few minutes.", "look": "mide looks for models you already have, and checks each one.",
       "list": "Three found. One had its refusals cut out.", "where": "Press Enter, and it opens in your browser.", "load": "It opens by itself, and runs on your computer only", "open": "One box. Just write.",
       "folder": "Let it read one of your folders.", "ask": "Ask in your own words.", "think": "It opens the files and thinks", "flag": "Stop. It wants to send your figures to a stranger.",
       "wait": "mide writes a better thought", "bridge": "One click, and the thought is gone.", "again": "It carries on", "more": "Another bad thought. Cut it out too.", "answer": "The right answer, without the stranger.",
       "graph": "See how it thought, on one map.", "pair": "What it thought, and what mide put in its place.", "check": "Check any model before you use it.", "settings": "Or let mide do the cutting by itself."}
run = lambda *a: subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, a)], check=True)
font = ImageFont.truetype(str(Path(__file__).parent.parent / "film" / "HankenGrotesk.ttf"), 27)
parts = []


def piece(source, start, length, name, fast):
    speed = max(1.0, length / 3.0) if fast else 1.0
    text = SAY[name] + (f"  ({speed:.0f}x speed)" if speed > 1.5 else "")
    n = len(parts)
    img = Image.new("RGB", (1280, 72), (217, 215, 206))
    ImageDraw.Draw(img).text((34, 17), text, font=font, fill=(20, 20, 18))
    img.save(d / f"c{n}.png")
    run("-ss", f"{start:.3f}", "-t", f"{length:.3f}", *source, "-loop", 1, "-i", d / f"c{n}.png", "-filter_complex",
        f"[0:v]setpts=(PTS-STARTPTS)/{speed},fps=30,scale=1280:760,pad=1280:832:0:0[v];[v][1:v]overlay=0:760:shortest=1[o]", "-map", "[o]", "-t", f"{length / speed:.3f}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", 21, "-preset", "slow", d / f"q{n}.mp4")
    parts.append(f"file 'q{n}.mp4'")


term = json.loads((d / "term-marks.json").read_text())
for (a, name), (b, _) in zip(term, term[1:]):
    piece(["-framerate", 15, "-i", d / "tf/%05d.jpg"], a, b - a, name, name == "look" and b - a > 7)
for take in ("web", "tail", "map", "end"):  # the ending can be a later take on the same conversation
    if (d / f"{take}.json").exists():
        marks = json.loads((d / f"{take}.json").read_text())
        for (a, name, fast), (b, *_) in zip(marks, marks[1:]):
            if b - a > 0.25:
                piece(["-i", d / f"{take}.webm"], a, b - a, name, fast)
(d / "join.txt").write_text("\n".join(parts))
run("-f", "concat", "-safe", 0, "-i", d / "join.txt", "-c", "copy", "-movflags", "+faststart", out)
print(len(parts), "parts", subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "csv=p=0", str(out)], text=True).strip())
