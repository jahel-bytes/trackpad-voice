"""Score a design offline: render the burst schedule with a linear model of the trackpad
(measured response + room noise), then score it with Whisper.

Usage: eval/simulate.py [analyze.py args]
Room noise: eval/room_noise.wav if present (silence recorded with the mic, scaled so a full-drive
400 Hz tone is a unit sine), else synthetic noise 22 dB below that tone, as measured.
"""
import os
import numpy as np
from scipy.signal import resample_poly
import evaluate as E

A = E.A


from scipy.io import wavfile
from scipy.signal import lfilter

_ROOM_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "room_noise.wav")
if os.path.exists(_ROOM_FILE):
    _, ROOM = wavfile.read(_ROOM_FILE)
else:
    _w = np.random.default_rng(0).normal(size=16000 * 10)
    ROOM = lfilter([1], [1, -0.95], _w)                     # room noise is mostly low frequency
    ROOM = ROOM / np.sqrt(np.mean(ROOM ** 2)) * 0.7071 * 10 ** (-22 / 20)


def render(lines, device=True, noise=True):
    bursts = []
    for ln in lines:
        v = ln.split(); t, n = float(v[0]), int(v[2])
        tones = [tuple(map(float, v[3 + 5 * k:8 + 5 * k])) for k in range(n)]
        bursts.append((t, tones))
    total = int((bursts[-1][0] + 30) * 24) if bursts else 1
    y = np.zeros(total)
    for b, (t, tones) in enumerate(bursts):
        s0 = int(round(t * 24)); stop = int(round(bursts[b + 1][0] * 24)) if b + 1 < len(bursts) else total
        for sq, amp, d, du, hz in tones:
            p = round(24000 / hz); a0 = s0 + int(round(d * 24)); a1 = min(a0 + int(round(du * 24)), stop, total)
            if a1 <= a0:
                continue
            ph = 2 * np.pi * np.arange(a1 - a0) / p
            w = np.sign(np.sin(ph)) if sq else np.sin(ph)
            g = 10 ** ((np.interp(np.log(24000 / p), np.log(A.RESP_HZ), A.RESP_DB) - 108) / 20) if device else 1
            y[a0:a1] += amp * g * w
    y = resample_poly(y, 2, 3)
    if noise:
        y = np.pad(y, (8000, 8000))
        y = y + np.resize(ROOM, len(y))
    return 0.3 * y / (np.abs(y).max() + 1e-9)


def score(args, sentences=E.SENTENCES, voice="Fred", rate=110, noise=True):
    import subprocess, sys
    gains, hyps = [], []
    for s in sentences:
        out = subprocess.run([sys.executable, "-W", "ignore", os.path.join(E.REPO, "analyze.py"), "-v", voice, "-r", str(rate), *args, "--", s], capture_output=True, text=True, check=True).stdout
        y = render(out.strip().splitlines(), noise=noise)
        gains.append(E.gain_over_silence(y, s)); hyps.append(E.transcribe(y))
    acc = np.mean([max(0, 1 - E.wer(s, h)) for s, h in zip(sentences, hyps)])
    return float(np.mean(gains)), float(acc), hyps


if __name__ == "__main__":
    import sys
    g, acc, hyps = score(sys.argv[1:])
    print(f"SIM {' '.join(sys.argv[1:])}: GAIN {g:+.2f}  word acc {acc:.0%}  | {hyps[0]!r} | {hyps[1]!r}")
