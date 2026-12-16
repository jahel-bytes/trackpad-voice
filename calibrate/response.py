"""Measure the trackpad's loudness per sweep frequency from a mic recording of calibrate/sweep.py.

Prints RESP_HZ / RESP_DB lists to paste into analyze.py.
Usage: .venv/bin/python calibrate/response.py sweep.wav
"""
import sys

import numpy as np
from scipy.io import wavfile

from sweep import FREQS

WIN, HOP = 4096, 1024

sr, x = wavfile.read(sys.argv[1])
x = x.astype(float)
w = np.hanning(WIN)
bins = np.fft.rfftfreq(WIN, 1 / sr)
frames = np.array([np.abs(np.fft.rfft(x[i:i + WIN] * w)) for i in range(0, len(x) - WIN, HOP)])

levels = []
for f in FREQS:
    actual = 24000 / round(24000 / f)          # firmware plays a whole-sample period
    k = int(np.argmin(abs(bins - actual)))
    band = frames[:, k - 1:k + 2].max(axis=1)
    levels.append(float(20 * np.log10(np.sort(band)[-6:].mean())))

for f, d in zip(FREQS, levels):
    print(f"{f:6.0f} Hz {d:6.1f} dB " + "#" * int(max(0, d - 80)))
print("RESP_HZ =", [round(float(f)) for f in FREQS])
print("RESP_DB =", [round(d, 1) for d in levels])
