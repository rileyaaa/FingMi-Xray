"""Synthetic-only EDL fixtures; their two distinct tones prove sequence, not just a load event."""
import array
import math
import pathlib
import sys
import wave

def generate(folder):
    (folder / "embedded.ass").write_text("[Script Info]\nScriptType: v4.00+\nPlayResX: 160\nPlayResY: 96\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,DejaVu Sans,18,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,2,0,0,0,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\nDialogue: 0,0:00:00.28,0:00:00.66,Default,,0,0,0,,synthetic embedded ASS\\n".replace("\\n", "\n"), encoding="ascii")
    for filename, frequency in (("lower.wav", 440), ("upper.wav", 880)):
        samples = array.array("h", (round(10000 * math.sin(2 * math.pi * frequency * i / 48000))
                                     for i in range(48000)))
        if sys.byteorder != "little":
            samples.byteswap()
        with wave.open(str(folder / filename), "wb") as output:
            output.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            output.writeframes(samples.tobytes())

def estimate(samples, start_ms, stop_ms):
    part = samples[start_ms * 48:stop_ms * 48]
    assert len(part) == (stop_ms - start_ms) * 48 and max(part) > 5000
    transitions = sum(x < 0 <= y for x, y in zip(part, part[1:]))
    return transitions * 1000 / (stop_ms - start_ms)

def verify(folder):
    with wave.open(str(folder / "edl-output.wav"), "rb") as source:
        assert (source.getnchannels(), source.getsampwidth(), source.getframerate()) == (1, 2, 48000)
        samples = array.array("h", source.readframes(source.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    assert 55000 <= len(samples) <= 61000, len(samples)
    first = estimate(samples, 150, 450)
    second = estimate(samples, 750, 1050)
    assert 420 <= first <= 460 and 850 <= second <= 910, (first, second)
    print(f"PASS: {len(samples)} decoded PCM samples; EDL order {first:.0f} Hz then {second:.0f} Hz")

if __name__ == "__main__":
    mode, directory = sys.argv[1:]
    {"generate": generate, "verify": verify}[mode](pathlib.Path(directory))
