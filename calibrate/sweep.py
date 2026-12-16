"""Print a burst schedule that steps a click-free tone through 40 frequencies (150 Hz to 5 kHz).

Record the trackpad with the built-in mic while it plays, then run response.py on the recording:
    ffmpeg -f avfoundation -i ":0" -t 14 -ac 1 -ar 48000 sweep.wav & sleep 0.4
    .venv/bin/python calibrate/sweep.py | ./happlay
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import analyze as A  # noqa: E402

FREQS = 150 * (5000 / 150) ** (np.arange(40) / 39)
STEP_MS, GAP_MS, DRIVE = 200, 100, 0.5

lines, t = [], 400.0
for hz in FREQS:
    end = t + STEP_MS
    while t < end:
        tn, n = A.tone(hz, DRIVE, 0, max(1, int(240 // round(A.FW_RATE / hz))))
        lines.append(f"{t:.3f} 0 1 {tn[0]} {tn[1]} {tn[2]:.4f} {tn[3]:.4f} {tn[4]:.4f}")
        t += n / A.FW_RATE * 1000
    t = end + GAP_MS
print("\n".join(lines))
