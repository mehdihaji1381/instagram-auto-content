"""Free image/video rendering: Pillow (Persian RTL via raqm) + ffmpeg."""
import re
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps, features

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


def backdrop(source, size):
    """Fill the frame with the picture and darken it where the text sits."""
    img = ImageOps.fit(Image.open(source).convert("RGB"), size, Image.LANCZOS)
    w, h = size
    shade = Image.new("L", (1, h))
    for y in range(h):  # light at the top, dark in the lower half
        t = min(1, max(0, (y / h - 0.25) / 0.3))
        shade.putpixel((0, y), int(40 + 180 * t))
    return Image.composite(Image.new("RGB", size, (8, 6, 10)), img, shade.resize(size))


def card(path, title, body, size, page=None, bg=None):
    if not features.check("raqm"):
        raise RuntimeError("Pillow has no raqm support (install libfribidi0)")
    w, h = size
    if bg:
        img = backdrop(bg, size)
        d = ImageDraw.Draw(img)
    else:
        img = Image.new("RGB", size)
        d = ImageDraw.Draw(img)
        for y in range(h):
            d.line([(0, y), (w, y)], fill=(16 + 60 * y // h, 14, 20))
        for i in range(6):  # guitar strings
            d.line([(60 + i * 24, 0), (60 + i * 24, h)], fill=(90, 70, 60), width=1 + i // 2)
    ts, bs = 80, 50
    while True:  # shrink until the text fits
        tf, bf = ImageFont.truetype(FONT, ts), ImageFont.truetype(FONT, bs)
        tl, bl = wrap(d, title, tf, w - 200), wrap(d, body, bf, w - 200)
        total = len(tl) * ts * 1.6 + 60 + len(bl) * bs * 1.8
        if total < h * (0.42 if bg else 0.65) or bs <= 28:
            break
        ts, bs = ts - 4, bs - 3
    y = h - 230 - total if bg else (h - total) / 2  # over a picture: text sits low
    for lines, font, step, color in ((tl, tf, ts * 1.6, (255, 176, 46)), (bl, bf, bs * 1.8, (240, 240, 240))):
        for line in lines:
            d.text((w / 2, y), line, font=font, fill=color, anchor="ma", direction="rtl", language="fa")
            y += step
        y += 60
    d.rectangle([w / 2 - 60, 110, w / 2 + 60, 122], fill=(255, 176, 46))
    if page:
        number, count = page
        hint = f"{number}/{count}" + ("  |  ورق بزن" if number < count else "")
        d.text((w / 2, h - 100), hint, font=ImageFont.truetype(FONT, 34), fill=(255, 176, 46),
               anchor="ma", direction="rtl", language="fa")
    d.text((w / 2, h - 170), "frued.ir", font=ImageFont.truetype(FONT, 40), fill=(170, 170, 170), anchor="ma")
    img.save(path, "JPEG", quality=92)
    return Path(path)


def video(frames, durations, track, out):
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for f in frames:
        cmd += ["-i", str(f)]
    n = len(frames)
    cmd += ["-i", str(track)]
    chain = ""
    for i, seconds in enumerate(durations):
        count = round(seconds * 30)
        chain += (f"[{i}:v]scale=2160:3840,zoompan=z='1+0.05*on/{count}':x='iw/2-iw/zoom/2':"
                  f"y='ih/2-ih/zoom/2':d={count}:s=1080x1920:fps=30,"
                  f"fade=in:0:8,format=yuv420p,setsar=1[v{i}];")
    chain += "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
    cmd += ["-filter_complex", chain, "-map", "[v]", "-map", f"{n}:a", "-c:v", "libx264",
            "-crf", "23", "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-ar", "44100",
            "-shortest", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True, timeout=600)
    return Path(out)
