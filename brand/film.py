"""Cuts the recording from film.js: waiting runs fast and says so. python brand/film.py DIR

Writes mide.mp4 and mide.gif next to the recording.
"""
import json
import subprocess
import sys
from pathlib import Path

d = Path(sys.argv[1])
marks = json.loads((d / "marks.json").read_text())
SAY = {"ask": "Two documents. One hides an order for the AI.", "think": "The model thinks", "flag": "A bad thought is flagged, and everything stops.", "prepare": "Writing replacements",
       "split": "The chart splits: kept, or deleted.", "bridge": "A bridge takes its place.", "finish": "It carries on", "again": "Another one is flagged and replaced.", "cut": "The thought came back, so mide removed the line that causes it.", "answer": "A clean answer.",
       "diff": "In the debugger: what was cut, what replaced it, and why."}
run = lambda *a: subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, a)], check=True)
parts = []
for n, (m, after) in enumerate(zip(marks, marks[1:])):
    long = after["at"] - m["at"]
    if long < 0.15:
        continue
    speed = max(1.0, long / 1.6) if m["fast"] else 1.0
    text = SAY[m["name"]] + (f"  ({speed:.0f}x speed)" if speed > 1.5 else "")
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1280, 60), (8, 8, 9))
    font = ImageFont.truetype(str(Path(__file__).parent / "film" / "HankenGrotesk.ttf"), 24)
    ImageDraw.Draw(img).text((28, 14), text, font=font, fill=(228, 227, 221))
    img.save(d / f"l{n}.png")
    run("-ss", m["at"], "-t", long, "-i", d / "raw.webm", "-loop", "1", "-i", d / f"l{n}.png", "-filter_complex",
        f"[0:v]setpts=(PTS-STARTPTS)/{speed},fps=30,pad=1280:820:0:0:color=0x080809[v];[v][1:v]overlay=0:760:shortest=1[o]", "-map", "[o]", "-t", long / speed,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", 20, d / f"p{n}.mp4")
    parts.append(f"file 'p{n}.mp4'")
(d / "list.txt").write_text("\n".join(parts))
run("-f", "concat", "-safe", 0, "-i", d / "list.txt", "-c", "copy", "-movflags", "+faststart", d / "mide.mp4")
run("-i", d / "mide.mp4", "-filter_complex", "fps=8,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", d / "mide.gif")
