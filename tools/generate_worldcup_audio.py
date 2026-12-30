from pathlib import Path
import math
import random
import struct
import subprocess
import wave

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "fresh-world" / "audio"
OUT.mkdir(parents=True, exist_ok=True)
RATE = 22050


def write(name, duration, sample):
    frames = bytearray()
    for index in range(int(RATE * duration)):
        t = index / RATE
        value = max(-0.95, min(0.95, sample(t, index)))
        frames.extend(struct.pack("<h", round(value * 32767)))
    path = OUT / f"{name}.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        wav.writeframes(frames)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"], check=True)
    return {"name": name, "bytes": path.stat().st_size, "seconds": duration}


def tone(t, frequency):
    return math.sin(math.tau * frequency * t)


def main():
    rng = random.Random(2026)
    reports = [
        write("whistle", 0.9, lambda t, _: 0.35 * tone(t, 1900 + 500 * min(t * 4, 1)) * (1 if t < 0.28 or 0.4 < t < 0.72 else 0) * min(1, t * 30, (0.9 - t) * 15)),
        write("kick", 0.22, lambda t, _: (0.7 * tone(t, 95 - 180 * t) + 0.2 * rng.uniform(-1, 1)) * math.exp(-t * 24)),
        write("goal", 2.2, lambda t, _: (0.22 * tone(t, 523.25) + 0.18 * tone(t, 659.25) + 0.16 * tone(t, 783.99)) * min(1, t * 4) * (0.55 + 0.45 * math.sin(t * 10) ** 2) * min(1, (2.2 - t) * 2)),
        write("save", 0.38, lambda t, _: (0.55 * tone(t, 160 - 220 * t) + 0.22 * rng.uniform(-1, 1)) * math.exp(-t * 12)),
        write("win", 3.0, lambda t, _: (0.2 * tone(t, 523.25) + 0.18 * tone(t, 659.25) + 0.16 * tone(t, 783.99) + 0.1 * tone(t, 1046.5)) * min(1, t * 3) * min(1, (3 - t))),
        write("crowd-loop", 8.0, lambda t, _: (0.055 * rng.uniform(-1, 1) + 0.025 * tone(t, 180 + 12 * math.sin(t * 1.7)) + 0.018 * tone(t, 240 + 18 * math.sin(t * 0.9))) * (0.75 + 0.25 * math.sin(t * 1.3) ** 2)),
    ]
    print({"status": "generated", "audio": reports})


if __name__ == "__main__":
    main()
