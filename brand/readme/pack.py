"""Turns the frames from film.js into looping pictures: python brand/readme/pack.py FRAMES_DIR"""
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).parent
for name, width, quality, hold in (("top", 1000, 62, 0), ("map", 1040, 62, 1800)):
    frames = [Image.open(p).convert("RGB") for p in sorted((Path(sys.argv[1]) / name).glob("*.png"))]
    frames = [f.resize((width, round(f.height * width / f.width)), Image.LANCZOS) for f in frames]
    if name == "top":  # the last frames melt into the first, so the loop has no seam
        n = 10
        frames = [Image.blend(frames[-n + i], frames[i], (i + 1) / (n + 1)) for i in range(n)] + frames[n:-n]
    else:
        end = next((i for i in range(len(frames) - 1, 0, -1) if frames[i].tobytes() != frames[-1].tobytes()), len(frames) - 1)
        frames = frames[:end + 2]
    times = [71] * (len(frames) - 1) + [71 + hold]
    frames[0 if name == "top" else -1].save(HERE / f"{name}.jpg", quality=86)  # for people who asked for less motion
    frames[0].save(HERE / f"{name}.webp", save_all=True, append_images=frames[1:], duration=times, loop=0, quality=quality, method=6)
    print(name, len(frames), "frames", (HERE / f"{name}.webp").stat().st_size // 1000, "KB")
