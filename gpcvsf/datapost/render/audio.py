"""Royalty-free soundtrack: a procedurally generated ambient pad (no samples,
no licensing), or the user's own file, or silence."""
from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 48000


def _note(n: str) -> float:
    names = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}
    octave = int(n[-1])
    semis = names[n[:-1]] + 12 * (octave + 1)
    return 440.0 * 2 ** ((semis - 69) / 12)


PROGRESSIONS = {
    "calm": [["A2", "E3", "G3", "B3", "C4"], ["F2", "C3", "E3", "A3"], ["C3", "G3", "B3", "E4"], ["G2", "D3", "E3", "B3"]],
    "bright": [["D3", "A3", "C#4", "F#4"], ["B2", "F#3", "A3", "D4"], ["G2", "D3", "F#3", "B3"], ["A2", "E3", "G3", "C#4"]],
    "space": [["D2", "A2", "E3", "F3"], ["A#1", "F2", "D3", "A3"], ["C2", "G2", "D3", "E3"], ["A1", "E2", "C#3", "G3"]],
}


def ambient(duration: float, mood: str = "calm", seed: int = 1, chord_len: float = 4.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(duration * SR)
    t = np.arange(n) / SR
    out = np.zeros((n, 2), np.float32)
    prog = PROGRESSIONS.get(mood, PROGRESSIONS["calm"])
    k = 0
    start = 0.0
    while start < duration:
        chord = prog[k % len(prog)]
        s0, s1 = int(start * SR), min(n, int((start + chord_len + 1.6) * SR))
        tt = t[s0:s1] - start
        env = np.minimum(1, tt / 1.4) * np.clip((chord_len + 1.6 - tt) / 1.6, 0, 1)
        env = env ** 1.5
        for j, name in enumerate(chord):
            f = _note(name)
            for side, det in ((0, -0.0012), (1, 0.0012)):
                ph = rng.uniform(0, 2 * np.pi)
                w = np.sin(2 * np.pi * f * (1 + det) * tt + ph) + 0.18 * np.sin(4 * np.pi * f * tt + ph)
                trem = 0.85 + 0.15 * np.sin(2 * np.pi * (0.13 + 0.03 * j) * tt + ph)
                out[s0:s1, side] += (w * env * trem * (0.11 if j == 0 else 0.065)).astype(np.float32)
        # sparse soft plucks from the chord, an octave up
        for p in range(int(chord_len / 0.5)):
            if rng.random() < 0.45:
                f = _note(chord[rng.integers(1, len(chord))]) * 2
                p0 = s0 + int(p * 0.5 * SR)
                ln = min(n - p0, int(1.8 * SR))
                if ln <= 0:
                    continue
                tp = np.arange(ln) / SR
                pl = np.sin(2 * np.pi * f * tp) * np.exp(-tp * 3.2) * np.minimum(1, tp / 0.008) * 0.05
                pan = rng.uniform(0.25, 0.75)
                out[p0:p0 + ln, 0] += (pl * (1 - pan)).astype(np.float32)
                out[p0:p0 + ln, 1] += (pl * pan).astype(np.float32)
        start += chord_len
        k += 1
    # cheap reverb: convolve with a decaying noise tail (FFT)
    ir_n = int(2.2 * SR)
    ir = rng.standard_normal((ir_n, 2)).astype(np.float32) * np.exp(-np.arange(ir_n) / SR * 2.6)[:, None]
    ir[0] = 0
    nfft = 1 << int(np.ceil(np.log2(n + ir_n)))
    wet = np.stack([np.fft.irfft(np.fft.rfft(out[:, c], nfft) * np.fft.rfft(ir[:, c], nfft), nfft)[:n]
                    for c in range(2)], axis=1)
    wet *= np.abs(out).max() / (np.abs(wet).max() + 1e-9)
    mix = 0.72 * out + 0.38 * wet
    fade_in, fade_out = int(0.8 * SR), int(1.8 * SR)
    mix[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    mix[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]
    mix *= 0.42 / (np.abs(mix).max() + 1e-9)   # about -7.5 dBFS peak: a bed, not a track
    return mix.astype(np.float32)


def write_wav(path: Path, data: np.ndarray) -> Path:
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path


def prepare_audio(spec: str, duration: float, workdir: Path, mood: str = "calm", seed: int = 1,
                  start: float = 0.0) -> Path | None:
    """spec: 'ambient' | 'silent' | 'none' | path to an audio file. Returns a WAV/AAC path or None (silent)."""
    if spec in (None, "", "silent", "none"):
        return None
    workdir.mkdir(parents=True, exist_ok=True)
    if spec == "ambient":
        return write_wav(workdir / f"ambient_{mood}_{seed}_{duration:.1f}.wav", ambient(duration + 0.2, mood, seed))
    src = Path(spec).expanduser()
    if not src.exists():
        raise FileNotFoundError(f"audio file not found: {src}")
    dst = workdir / f"track_{duration:.1f}.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-ss", f"{start:.2f}", "-i", str(src),
                    "-t", f"{duration:.2f}", "-af", f"afade=t=in:d=0.5,afade=t=out:st={max(0, duration - 1.8):.2f}:d=1.8,"
                    "loudnorm=I=-16:TP=-1.5:LRA=11",
                    "-ar", str(SR), "-ac", "2", str(dst)], check=True)
    return dst
