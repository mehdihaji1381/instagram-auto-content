"""Free soundtrack: original synthesized rock riffs (no copyright) + optional Persian voiceover."""
import asyncio
import random
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 44100
MUSIC = Path(__file__).parent / "music"  # optional: your own royalty-free mp3/wav files
VOICE = "fa-IR-FaridNeural"  # female: fa-IR-DilaraNeural


def decode(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1",
                          "-ar", str(SR), "-"], check=True, capture_output=True, timeout=120).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def pluck(freq, seconds, rng):
    """Karplus-Strong plucked string."""
    n, period = int(SR * seconds), int(SR / freq)
    out = np.zeros(n + period)
    out[:period] = rng.uniform(-1, 1, period)
    for i in range(period, n, period):
        prev = out[i - period:i]
        out[i:i + period] = 0.498 * (prev + np.roll(prev, 1))
    return out[:n]


def riff(seconds, seed):
    rnd, rng = random.Random(seed), np.random.default_rng(random.Random(seed).randrange(2 ** 31))
    beat = 60 / rnd.choice([92, 104, 116, 128])
    step = beat / 2
    root = rnd.choice([82.41, 87.31, 98.0, 110.0])  # E2 F2 G2 A2
    pattern = [rnd.choice([0, 0, 0, 3, 5, 7, 10]) for _ in range(8)]
    total = int(SR * seconds)
    guitar, drums = np.zeros(total), np.zeros(total)

    def add(track, start, sound):
        end = min(total, start + len(sound))
        track[start:end] += sound[:end - start]

    for k in range(int(seconds / step) + 1):
        start = int(k * step * SR)
        if start >= total:
            break
        f = root * 2 ** (pattern[k % 8] / 12)
        length = step * (1.0 if k % 4 == 0 else 0.7)
        chord = pluck(f, length, rng) + pluck(f * 1.5, length, rng) + pluck(f * 2, length, rng)
        chord *= np.minimum(1, np.linspace(8, 0, len(chord)))  # no clicks
        add(guitar, start, chord)
        t = np.arange(int(SR * 0.18)) / SR
        hat = rng.uniform(-1, 1, len(t)) * np.exp(-t * 80)
        add(drums, start, hat * 0.12)
        if k % 4 == 0:  # kick
            add(drums, start, np.sin(2 * np.pi * (50 * t + 4 * (1 - np.exp(-t * 30)))) * np.exp(-t * 18) * 0.8)
        if k % 4 == 2:  # snare
            add(drums, start, rng.uniform(-1, 1, len(t)) * np.exp(-t * 28) * 0.45)
    guitar = np.tanh(guitar * 2.5)  # distortion
    guitar = np.convolve(guitar, np.ones(8) / 8, mode="same")  # cabinet-like low pass
    return (guitar * 0.55 + drums * 0.6).astype(np.float32)


def music(seconds, seed):
    files = sorted(p for p in MUSIC.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a"))
    if files:
        try:
            data = decode(random.Random(seed).choice(files))
            return np.resize(data, int(SR * seconds))
        except Exception as exc:
            print("Own music failed, using synth:", exc)
    return riff(seconds, seed)


def speak(text, path):
    """Voiceover is a bonus: any failure returns None and the reel keeps its music."""
    try:
        import edge_tts
        job = edge_tts.Communicate(text, VOICE, rate="+8%").save(str(path))
        asyncio.run(asyncio.wait_for(job, 60))
        return decode(path)
    except Exception as exc:
        print("Voiceover unavailable:", exc)
        return None


def soundtrack(path, durations, voices, seed):
    seconds = sum(durations)
    voiced = any(v is not None for v in voices)
    mix = music(seconds, seed) * (0.22 if voiced else 0.8)
    start = 0.0
    for length, voice in zip(durations, voices):
        if voice is not None:
            a = int((start + 0.2) * SR)
            part = voice[:len(mix) - a]
            mix[a:a + len(part)] += part
        start += length
    fade = min(SR, len(mix))
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix *= 0.9 / max(0.9, float(np.abs(mix).max()))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((mix * 32767).astype("<i2").tobytes())
    return Path(path)
