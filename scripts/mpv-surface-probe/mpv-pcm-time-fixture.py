#!/usr/bin/env python3
"""Source-local audio proof: different time-indexed tones in two synthetic tracks."""
import array
import math
from pathlib import Path
import sys
import wave

PROFILES = ((48000, (509, 643, 767)), (44100, (881, 997, 1151)))
CHECK_WINDOWS = ((.12, .29), (.65, .85), (1.33, 1.49))


def generate(out: Path) -> None:
    for n, (rate, tones) in enumerate(PROFILES, 1):
        samples = array.array("h")
        for i in range(round(2.4 * rate)):
            t = i / rate
            tone = tones[0] if t < .75 else tones[1] if t < 1.45 else tones[2]
            samples.append(round(11000 * math.sin(math.tau * tone * t)))
        if sys.byteorder != "little":
            samples.byteswap()
        with wave.open(str(out / f"pcm-input-{n}.wav"), "wb") as output:
            output.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            output.writeframes(samples.tobytes())


def estimate(samples: array.array, start: float, end: float, rate: int) -> float:
    a, b = round(start * rate), round(end * rate)
    window = samples[a:b]
    assert len(window) == b - a and sum(abs(v) for v in window) > len(window) * 2000
    positive_crossings = sum(x <= 0 < y for x, y in zip(window, window[1:]))
    return positive_crossings / (end - start)


def verify(out: Path) -> None:
    for n, (_, tones) in enumerate(PROFILES, 1):
        with wave.open(str(out / f"pcm-output-{n}.wav"), "rb") as source:
            assert (source.getframerate(), source.getnchannels(), source.getsampwidth()) == (48000, 1, 2)
            frames = source.getnframes()
            assert 74400 <= frames <= 79200, frames
            samples = array.array("h", source.readframes(frames))
            if sys.byteorder != "little":
                samples.byteswap()
        measured = tuple(round(estimate(samples, start, end, 48000)) for start, end in CHECK_WINDOWS)
        assert all(abs(actual - want) <= 11 for actual, want in zip(measured, tones)), (measured, tones)
        print(f"PASS: audio {n} genuine timed PCM clip: {frames} samples, expected tone sequence {tones}, measured {measured}")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("generate", "verify"):
        raise SystemExit("usage: mpv-pcm-time-fixture.py generate|verify <temporary directory>")
    (generate if sys.argv[1] == "generate" else verify)(Path(sys.argv[2]))
