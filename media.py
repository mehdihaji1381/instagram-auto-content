"""Poster design system + beat-synced motion. Pillow (Persian RTL via raqm) + ffmpeg.

Every day gets its own palette and motif, and every format of that day differs too."""
import math
import random
import re
import subprocess
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, features

FONTS = Path(__file__).parent / "fonts"
DISPLAY = str(FONTS / "Lalezar-Regular.ttf")  # headlines
TEXT = str(FONTS / "Vazirmatn-Bold.ttf")      # body
FPS = 30
RTL = {"direction": "rtl", "language": "fa"}

# name: background top, background bottom, ink, accent, ink on accent
PALETTES = [
    ("blood", (20, 6, 9), (128, 10, 26), (248, 240, 228), (255, 204, 51), (20, 6, 9)),
    ("paper", (238, 229, 208), (224, 210, 182), (22, 18, 16), (208, 38, 30), (248, 240, 228)),
    ("yellow", (250, 204, 21), (240, 176, 8), (16, 14, 12), (16, 14, 12), (250, 204, 21)),
    ("cobalt", (14, 22, 96), (32, 52, 176), (244, 246, 255), (0, 232, 214), (6, 16, 60)),
    ("violet", (30, 6, 52), (96, 18, 112), (252, 242, 255), (255, 82, 170), (30, 6, 52)),
    ("forest", (6, 34, 28), (12, 82, 62), (240, 248, 236), (190, 242, 60), (6, 34, 28)),
]
MOTIFS = ["fretboard", "rays", "halftone", "wave", "vinyl", "stripes", "grille"]
KINDS = {"post": 0, "reel": 2, "story": 4}


def style_for(day, kind):
    n = date.fromisoformat(day).toordinal() + KINDS[kind]
    return PALETTES[n % len(PALETTES)], MOTIFS[n % len(MOTIFS)]


def clean(text):
    # emojis would render as empty boxes
    return re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]", "", str(text)).strip()


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def ease(t):
    """Fast arrival with a small overshoot."""
    t = min(1.0, max(0.0, t)) - 1
    return 1 + 2.4 * t ** 3 + 1.4 * t ** 2


def wrap(text, font, width):
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    lines, line = [], ""
    for word in clean(text).split():
        test = f"{line} {word}".strip()
        if line and probe.textlength(test, font=font, **RTL) > width:
            lines.append(line)
            line = word
        else:
            line = test
    return lines + [line] if line else lines


def sprite(text, font, color, plate=None, pad=(30, 10), angle=0):
    """One line of text as its own transparent layer, optionally on a solid plate."""
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    box = probe.textbbox((0, 0), text, font=font, **RTL)
    px, py = pad if plate else (6, 6)
    img = Image.new("RGBA", (box[2] - box[0] + 2 * px, box[3] - box[1] + 2 * py), plate or (*color, 0))
    ImageDraw.Draw(img).text((px - box[0], py - box[1]), text, font=font, fill=color, **RTL)
    return img.rotate(angle, expand=True, resample=Image.BICUBIC) if angle else img


# ---------- backgrounds ----------

def gradient(size, top, bottom):
    ramp = Image.new("RGB", (1, size[1]))
    for y in range(size[1]):
        ramp.putpixel((0, y), mix(top, bottom, y / size[1]))
    return ramp.resize(size)


def motif(d, name, size, pal, t, beat, seed):
    """Draw one moving motif. t = seconds, beat = seconds per beat."""
    w, h = size
    _, top, bottom, _, accent, _ = pal
    base = mix(top, bottom, 0.5)
    soft, mid = mix(base, accent, 0.12), mix(base, accent, 0.28)
    hit = math.exp(-((t % beat) / beat) * 4)  # 1 on the beat, decays
    rnd = random.Random(seed)
    if name == "fretboard":  # a guitar neck crossing the frame, notes light up on the beat
        slope = 0.2
        strings = [h * 0.84 + i * 52 for i in range(6)]
        for i in range(12):
            x = w - w * (1 - 0.5 ** (i / 6)) * 1.5
            d.line([(x, strings[0] - 40 - slope * x), (x, strings[-1] + 40 - slope * x)], fill=soft, width=10)
        for i, y in enumerate(strings):
            d.line([(0, y), (w, y - slope * w)], fill=mid, width=3 + i)
        step = random.Random(int(t / beat) * 31 + seed)
        x, s = step.randrange(100, w - 100), step.randrange(6)
        y, r = strings[s] - slope * x, 22 + 26 * hit
        d.ellipse([x - r, y - r, x + r, y + r], fill=mix(base, accent, 0.35 + 0.5 * hit))
    elif name == "rays":  # gig-poster sunburst
        cx, cy = w / 2, h * 0.34
        for i in range(24):
            a = i * math.tau / 24 + t * 0.12
            d.polygon([(cx, cy), *[(cx + math.cos(a + k) * h * 1.3, cy + math.sin(a + k) * h * 1.3)
                                   for k in (0, math.tau / 48)]], fill=soft)
        r = 110 + 40 * hit
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=mid)
    elif name == "halftone":  # screen-print dots
        step = 54
        for row in range(h // step + 2):
            for col in range(w // step + 2):
                x, y = col * step + (row % 2) * step / 2, row * step - (t * 18) % (step * 2)
                k = max(0.0, 1 - math.hypot(x - w, y) / (h * 0.75))
                k2 = max(0.0, 1 - math.hypot(x, y - h) / (h * 0.55))
                r = step * 0.6 * max(k, k2) * (1 + 0.15 * hit)
                if r > 2:
                    d.ellipse([x - r, y - r, x + r, y + r], fill=mid)
    elif name == "wave":  # equalizer
        bar = w / 27
        for i in range(27):
            phase = rnd.random() * math.tau
            level = 0.25 + 0.75 * abs(math.sin(phase + t * math.pi / beat / 2))
            bh = h * 0.2 * level * (0.65 + 0.55 * hit)
            d.rounded_rectangle([i * bar + 6, h - bh, (i + 1) * bar - 6, h + 20], 12, fill=mid)
            d.rounded_rectangle([i * bar + 6, -20, (i + 1) * bar - 6, bh * 0.45], 12, fill=soft)
    elif name == "vinyl":  # spinning record
        cx, cy = w * 0.02, h * 0.82
        for i, r in enumerate(range(140, 860, 34)):
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=soft, width=12)
            a = (rnd.random() * 360 + t * (50 + i)) % 360
            d.arc([cx - r, cy - r, cx + r, cy + r], a, a + 50, fill=mid, width=12)
        r = 150 + 14 * hit
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent)
    elif name == "stripes":  # stage hazard bands
        for y0, speed in ((40, 90), (h - 150, -90)):
            off = (t * speed) % 140
            for x in range(-280, w + 280, 140):
                d.polygon([(x + off, y0 + 110), (x + off + 70, y0 + 110), (x + off + 140, y0),
                           (x + off + 70, y0)], fill=mid)
        for i in range(1, 4):
            d.line([(0, h * i / 4), (w, h * i / 4 - 160)], fill=soft, width=int(18 + 22 * hit))
    else:  # amp grille
        for k in range(-h, w + h, 46):
            d.line([(k, 0), (k + h, h)], fill=soft, width=7)
            d.line([(k, h), (k + h, 0)], fill=soft, width=7)
        inset = 34 - 10 * hit
        d.rounded_rectangle([inset, inset, w - inset, h - inset], 48, outline=mid, width=14)


# ---------- layout ----------

def compose(scene, size):
    """Lay out text once. Returns [(sprite, x, y, delay_in_beats, entrance)]."""
    w, h = size
    pal, _, role, page = scene["palette"], scene["motif"], scene["role"], scene.get("page")
    _, top, _, ink, accent, on_accent = pal
    if scene.get("bg"):  # over a photo the text is always light
        ink, accent, on_accent = (250, 248, 244), pal[4] if pal[0] not in ("paper", "yellow") else (250, 204, 21), (16, 14, 12)
    title, number = clean(scene["title"]), None
    found = re.match(r"^\s*([0-9۰-۹]{1,2})\s*[.\-\)،:]\s*(.+)$", title)
    if found:
        number, title = found.groups()
    story_safe = h > 1700
    top_y, bottom_y = (240, h - 400) if story_safe else (180, h - 200)
    big = role == "cover"
    ts, bs = 190 if big else 160, 64
    while True:  # shrink until everything fits
        tf, bf = ImageFont.truetype(DISPLAY, ts), ImageFont.truetype(TEXT, bs)
        tl, bl = wrap(title, tf, w - 190), wrap(scene["body"], bf, w - 190)
        total = len(tl) * ts * (1.48 if big else 1.28) + 60 + len(bl) * bs * 1.85 + (ts * 1.5 if number else 0)
        if total < (bottom_y - top_y) * (0.62 if scene.get("bg") else 0.94) or (ts <= 80 and bs <= 44):
            break
        ts, bs = max(80, ts - 10), max(44, bs - (2 if ts < 140 else 0))

    items = []
    y = bottom_y - total if scene.get("bg") or role == "cta" else top_y + (bottom_y - top_y - total) * (0.5 if big else 0.4)
    centered = role in ("cover", "cta")
    right = w - 80

    def place(img, yy, delay, entrance):
        x = (w - img.width) // 2 if centered else right - img.width
        items.append((img, int(x), int(yy), delay, entrance))

    if number:
        place(sprite(number, ImageFont.truetype(DISPLAY, int(ts * 1.7)), accent), y - 20, 0, "slam")
        y += ts * 1.5
    for i, line in enumerate(tl):
        if big and i % 2:  # cover: every other line on a tilted plate
            img = sprite(line, tf, on_accent, (*accent, 255), (28, 8), angle=1.5)
        else:
            img = sprite(line, tf, ink)
        place(img, y, 0.25 + i * 0.5, "slam")
        y += ts * (1.48 if big else 1.28)
    y += 60
    start = 0.5 + len(tl) * 0.5
    for i, line in enumerate(bl):
        plate = (*accent, 255) if role == "cta" else None
        img = sprite(line, bf, on_accent if plate else ink, plate, (26, 12))
        place(img, y, start + i * 0.35, "slide")
        y += bs * 1.85

    brand = sprite("frued.ir", ImageFont.truetype(DISPLAY, 46), ink)
    items.append((brand, (w - brand.width) // 2, h - (330 if story_safe else 100), 0, "none"))
    if page:
        n, count = page
        label = f"{n}/{count}" + ("  |  ورق بزن" if n < count else "")
        img = sprite(label, ImageFont.truetype(TEXT, 30), on_accent, (*accent, 255), (22, 10))
        items.append((img, 70, h - 100, 0, "none"))
    return items


def base_layer(scene, size):
    pal = scene["palette"]
    if scene.get("bg"):
        w, h = int(size[0] * 1.08), int(size[1] * 1.08)
        photo = ImageOps.fit(Image.open(scene["bg"]).convert("RGB"), (w, h), Image.LANCZOS)
        shade = Image.new("L", (1, h))
        for y in range(h):
            shade.putpixel((0, y), int(30 + 200 * min(1, max(0, (y / h - 0.2) / 0.4))))
        return Image.composite(Image.new("RGB", (w, h), mix(pal[1], (0, 0, 0), 0.6)), photo, shade.resize((w, h)))
    return gradient(size, pal[1], pal[2])


def frame(scene, base, items, size, t, beat, total):
    w, h = size
    if scene.get("bg"):  # slow push in + a kick on every beat
        k = min(1, 0.6 * t / total + 0.25 * math.exp(-((t % beat) / beat) * 5))
        cw, ch = base.width - (base.width - w) * k, base.height - (base.height - h) * k
        l, u = (base.width - cw) / 2, (base.height - ch) / 2
        img = base.resize((w, h), Image.BILINEAR, box=(l, u, l + cw, u + ch))
    else:
        img = base.copy()
        motif(ImageDraw.Draw(img), scene["motif"], size, scene["palette"], t, beat, scene["seed"])
    for layer, x, y, delay, entrance in items:
        p = (t - delay * beat) / 0.32
        if entrance == "none" or p >= 1:
            img.paste(layer, (x, y), layer)
            continue
        if p <= 0:
            continue
        e = ease(p)
        if entrance == "slam":
            s = 1 + 0.7 * (1 - e)
            part = layer.resize((max(1, int(layer.width * s)), max(1, int(layer.height * s))), Image.BILINEAR)
        else:
            part = layer.copy()
        part.putalpha(part.getchannel("A").point(lambda a: int(a * min(1, p * 1.6))))
        dx = int((1 - e) * 260) if entrance == "slide" else (layer.width - part.width) // 2
        dy = 0 if entrance == "slide" else (layer.height - part.height) // 2
        img.paste(part, (x + dx, y + dy), part)
    return img


def card(path, scene, size):
    """A still slide: the finished moment of the animation."""
    if not features.check("raqm"):
        raise RuntimeError("Pillow has no raqm support (install libfribidi0)")
    items = compose(scene, size)
    frame(scene, base_layer(scene, size), items, size, 40.0, 0.5, 40.0).save(path, "JPEG", quality=93)
    return Path(path)


def video(scenes, durations, beat, track, out, size=(1080, 1920)):
    if not features.check("raqm"):
        raise RuntimeError("Pillow has no raqm support (install libfribidi0)")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{size[0]}x{size[1]}", "-r", str(FPS), "-i", "-", "-i", str(track),
           "-c:v", "libx264", "-preset", "fast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-shortest", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    start, done = 0.0, 0
    for i, (scene, seconds) in enumerate(zip(scenes, durations)):
        base, items = base_layer(scene, size), compose(scene, size)
        start += seconds
        count = round(start * FPS) - done  # no drift against the music
        done += count
        for n in range(count):
            img = frame(scene, base, items, size, n / FPS, beat, seconds)
            if i and n < 4:  # flash on the cut
                img = Image.blend(img, Image.new("RGB", size, scene["palette"][4]), 0.75 * (1 - n / 4))
            proc.stdin.write(img.tobytes())
    proc.stdin.close()
    if proc.wait(timeout=600):
        raise RuntimeError("ffmpeg failed")
    return Path(out)
