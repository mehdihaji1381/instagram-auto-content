"""Soundtrack. Your own licensed files in music/ win; otherwise a synthesized rock band
(double-tracked guitars, bass, drums, lead) in one of six styles that rotate daily."""
import random
import subprocess
import wave
import zlib
from datetime import date
from pathlib import Path

import numpy as np

SR = 44100
MUSIC = Path(__file__).parent / "music"
# name, bpm, guitar pattern (16th steps: x=hit, m=palm mute, -=hold, .=rest), kick, snare, drive, lead
STYLES = [
    ("gallop", 138, "m.mmm.mmm.mmx---", "x.xxx.xxx.xxx.x.", "....x.......x...", 6.0, False),
    ("anthem", 108, "x-----x---x-----", "x.....x.x.......", "....x.......x...", 3.5, True),
    ("clean", 86, "x-x-x-x-x-x-x-x-", "x.......x.x.....", "....x.......x...", 1.0, True),
    ("drive", 160, "x.x.x.x.x.x.x.x.", "x.....x.x.......", "....x.......x...", 4.5, False),
    ("halftime", 144, "x---..mmx-..mm..", "x.....x...x...x.", "........x.......", 7.0, False),
    ("groove", 100, "x..m..x.mm..x-m.", "x..x....x.x.....", "....x.......x...", 4.0, True),
]
PROGRESSIONS = [(0, 8, 10, 7), (0, 0, 3, 5), (0, 10, 8, 10), (0, 5, 8, 7), (0, 3, 10, 5), (0, 1, 0, 8)]


def _pick(seed):
    """seed looks like 2026-12-25-reel: consecutive days never share a style."""
    day, name = seed[:10], seed[11:]
    offset = {"reel": 0, "story_1": 1, "story_2": 3, "story_3": 5}.get(name, 2)
    return STYLES[(date.fromisoformat(day).toordinal() + offset) % len(STYLES)]


def beat(seed):
    return 60 / _pick(seed)[1]


def decode(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2",
                          "-ar", str(SR), "-"], check=True, capture_output=True, timeout=120).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def string(freq, seconds, rng, decay=0.996, bright=0.6):
    """Karplus-Strong string."""
    n, period = int(SR * seconds), max(2, int(round(SR / freq)))
    out = np.zeros(n + period)
    burst = rng.uniform(-1, 1, period)
    out[:period] = bright * burst + (1 - bright) * np.convolve(burst, np.ones(6) / 6, "same")
    for i in range(period, n, period):
        prev = out[i - period:i]
        out[i:i + period] = decay * 0.5 * (prev + np.roll(prev, 1))
    out = out[:n]
    edge = min(200, n)
    out[:edge] *= np.linspace(0, 1, edge)
    out[-edge:] *= np.linspace(1, 0, edge)
    return out


def band_filter(x, low, high):
    """Smooth band-pass in the frequency domain (our guitar cabinet)."""
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR) + 1e-6
    spec *= 1 / (1 + (low / f) ** 4) / (1 + (f / high) ** 6)
    return np.fft.irfft(spec, len(x))


def reverb(x, rng, seconds=1.2):
    t = np.arange(int(SR * seconds)) / SR
    ir = rng.standard_normal(len(t)) * np.exp(-t * 6)
    ir[: int(SR * 0.012)] = 0
    n = len(x) + len(ir)
    wet = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(ir, n), n)[: len(x)]
    return wet / (np.sqrt(np.sum(ir ** 2)) + 1e-9)


def noise_hit(rng, seconds, decay, low, high):
    t = np.arange(int(SR * seconds)) / SR
    return band_filter(rng.standard_normal(len(t)), low, high) * np.exp(-t * decay)


def synth(seconds, seed):
    name, bpm, pattern, kicks, snares, drive, has_lead = _pick(seed)
    key = zlib.crc32(seed.encode())
    rnd, rng = random.Random(key), np.random.default_rng(key)
    step = 60 / bpm / 4
    total = int(SR * seconds)
    root = rnd.choice([82.41, 87.31, 92.5, 98.0, 110.0])
    prog = rnd.choice(PROGRESSIONS)
    left, right, bass, drums, lead = (np.zeros(total) for _ in range(5))

    def add(track, start, sound, gain=1.0):
        a = int(start * SR)
        if a < total:
            end = min(total, a + len(sound))
            track[a:end] += gain * sound[: end - a]

    t = np.arange(int(SR * 0.3)) / SR
    kick = np.sin(2 * np.pi * (48 * t + 3.2 * (1 - np.exp(-t * 35)))) * np.exp(-t * 14)
    snare = noise_hit(rng, 0.25, 22, 250, 7000) * 1.6 + np.sin(2 * np.pi * 190 * t[:11025]) * np.exp(-t[:11025] * 30) * 0.7
    hat = noise_hit(rng, 0.08, 70, 6000, 16000)
    open_hat = noise_hit(rng, 0.3, 14, 5000, 15000)
    crash = noise_hit(rng, 1.6, 2.6, 3000, 14000)

    bars = int(seconds / (step * 16)) + 1
    for bar in range(bars):
        chord = root * 2 ** (prog[bar % 4] / 12)
        t0 = bar * step * 16
        section_b = (bar // 4) % 2 == 1
        for k, c in enumerate(pattern):
            at = t0 + k * step
            if c in "xm":
                length = step
                for nxt in pattern[k + 1:]:
                    if nxt != "-":
                        break
                    length += step
                muted = c == "m"
                for side, detune in ((left, 0.997), (right, 1.003)):  # two real takes = wide sound
                    if name == "clean":  # arpeggio
                        ratio = [1, 1.5, 2, 2.4, 3, 2.4, 2, 1.5][(k // 2) % 8]
                        add(side, at, string(chord * 2 * ratio * detune, 0.9, rng, 0.997, 0.45), 0.7)
                    else:
                        notes = sum(string(chord * r * detune, length * (0.8 if muted else 1.05), rng,
                                           0.95 if muted else 0.998) for r in (1, 1.5, 2))
                        add(side, at + rng.uniform(0, 0.006), notes, 0.45)
                add(bass, at, np.tanh(2 * string(chord / 2, length, rng, 0.998, 0.2)), 0.8)
            if kicks[k] == "x":
                add(drums, at, kick, 1.0)
            if snares[k] == "x":
                add(drums, at, snare, 0.55)
            if k % (2 if not section_b else 4) == 0:
                add(drums, at, open_hat if section_b else hat, 0.22 if section_b else 0.3)
            if bar % 4 == 3 and k >= 12 and name != "clean":  # fill
                add(drums, at, snare, 0.25 + 0.1 * (k - 12))
        if bar % 4 == 0 and bar:
            add(drums, t0, crash, 0.45)
        if has_lead and bar >= 1:
            scale = [0, 3, 5, 7, 10, 12, 15]
            idx = rnd.randrange(2, 6)
            for q in (0, 6, 10):
                idx = max(0, min(6, idx + rnd.choice([-2, -1, 1, 2])))
                f = root * 4 * 2 ** (scale[idx] / 12)
                add(lead, t0 + q * step, string(f, step * 6, rng, 0.999, 0.5))

    def amp(x):
        x = band_filter(x, 90, 9000)
        x = np.tanh(x * drive) if drive > 1 else x * 0.8
        return band_filter(x, 110, 4800 if drive > 1 else 8000)

    left, right = amp(left), amp(right)
    lead = band_filter(np.tanh(lead * 3), 300, 5000)
    echo = np.zeros(total)
    add(echo, step * 3, lead, 0.45)
    lead = lead + echo
    room = reverb(drums * 0.5 + lead, rng)
    gtr = 0.22 if drive > 1 else 0.55
    center = bass * 0.28 + drums * 0.6 + lead * 0.2 + room * 0.14
    out = np.stack([left * gtr + center, right * gtr + center], axis=1)
    return np.tanh(out * 0.9 / (np.percentile(np.abs(out), 99) + 1e-9)).astype(np.float32)


def music(seconds, seed):
    files = sorted(p for p in MUSIC.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a"))
    if files:
        offset = {"reel": 0, "story_1": 1, "story_2": 2, "story_3": 3}.get(seed[11:], 0)
        chosen = files[(date.fromisoformat(seed[:10]).toordinal() * 4 + offset) % len(files)]
        try:
            return np.resize(decode(chosen), (int(SR * seconds), 2))
        except Exception as exc:
            print("Own music failed, using synth:", exc)
    return synth(seconds, seed)


def soundtrack(path, seconds, seed):
    track = music(seconds, seed).copy()
    fade = min(int(SR * 0.6), len(track))
    track[-fade:] *= np.linspace(1, 0, fade)[:, None]
    track *= 0.9 / max(0.9, float(np.abs(track).max()))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((track * 32767).astype("<i2").tobytes())
    return Path(path)
