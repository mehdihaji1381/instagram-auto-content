"""Free image/video rendering: Pillow (Persian RTL via raqm) + ffmpeg."""
import re
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, features

FONT = str(Path(__file__).parent / "fonts" / "Vazirmatn-Bold.ttf")


def clean(text):
    # emojis would render as empty boxes
    return re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]", "", str(text)).strip()


def wrap(draw, text, font, width):
    lines, line = [], ""
    for word in clean(text).split():
        test = f"{line} {word}".strip()
        if line and draw.textlength(test, font=font, direction="rtl", language="fa") > width:
            lines.append(line)
            line = word
        else:
            line = test
    return lines + [line]


def card(path, title, body, size):
    if not features.check("raqm"):
        raise RuntimeError("Pillow has no raqm support (install libfribidi0)")
    w, h = size
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=(16 + 60 * y // h, 14, 20))
    for i in range(6):  # guitar strings
        d.line([(60 + i * 24, 0), (60 + i * 24, h)], fill=(90, 70, 60), width=1 + i // 2)
    ts, bs = 80, 50
    while True:  # shrink until the text fits
        tf, bf = ImageFont.truetype(FONT, ts), ImageFont.truetype(FONT, bs)
        tl, bl = wrap(d, title, tf, w - 320), wrap(d, body, bf, w - 320)
        total = len(tl) * ts * 1.6 + 60 + len(bl) * bs * 1.8
        if total < h * 0.65 or bs <= 28:
            break
        ts, bs = ts - 4, bs - 3
    y = (h - total) / 2
    for lines, font, step, color in ((tl, tf, ts * 1.6, (255, 176, 46)), (bl, bf, bs * 1.8, (240, 240, 240))):
        for line in lines:
            d.text((w / 2 + 50, y), line, font=font, fill=color, anchor="ma", direction="rtl", language="fa")
            y += step
        y += 60
    d.text((w / 2, h - 170), "frued.ir", font=ImageFont.truetype(FONT, 40), fill=(170, 170, 170), anchor="ma")
    img.save(path, "JPEG", quality=92)
    return Path(path)


def reel(frames, out, seconds=4):
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for f in frames:
        cmd += ["-loop", "1", "-t", str(seconds), "-i", str(f)]
    n = len(frames)
    cmd += ["-f", "lavfi", "-t", str(seconds * n), "-i", "anullsrc=r=44100:cl=stereo"]
    chain = "".join(
        f"[{i}:v]fps=30,fade=in:0:8,format=yuv420p,setsar=1[v{i}];" for i in range(n))
    chain += "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
    cmd += ["-filter_complex", chain, "-map", "[v]", "-map", f"{n}:a", "-c:v", "libx264",
            "-crf", "23", "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True, timeout=600)
    return Path(out)
