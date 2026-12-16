"""Turn text (via macOS `say`) into a trackpad burst schedule for `happlay`.

Output lines: t_ms click_amp n  then n x (square amp delay_ms dur_ms hz)
"""
import argparse, os, subprocess, sys, tempfile
import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter, medfilt

SR = 16000
HOP = 160
WIN = 400
FW_RATE = 24000.0           # trackpad synth clock
MAX_TONE_MS = 255 / FW_RATE * 1000

# measured trackpad loudness (dB) per frequency via built-in mic, click-free tones at equal drive
RESP_HZ = [150, 164, 180, 196, 215, 235, 257, 281, 308, 337, 369, 403, 441, 483, 528, 578, 632, 692, 757, 828, 906, 991, 1084, 1186, 1298, 1420, 1554, 1700, 1860, 2035, 2226, 2435, 2665, 2915, 3190, 3490, 3818, 4177, 4570, 5000]
RESP_DB = [89.3, 90.0, 92.8, 94.5, 94.6, 98.0, 103.9, 108.2, 109.8, 111.3, 109.5, 109.2, 106.2, 101.1, 100.7, 105.2, 102.8, 101.2, 97.8, 109.9, 105.5, 103.2, 106.6, 104.6, 111.0, 110.0, 119.1, 113.0, 113.5, 107.6, 95.5, 114.0, 97.4, 95.4, 95.4, 95.3, 85.1, 85.1, 90.3, 90.3]


def eq_gain(hz, ceiling_db=18.0):
    resp = np.interp(np.log(hz), np.log(RESP_HZ), RESP_DB)
    return 10 ** (min(108.0 - resp, ceiling_db) / 20)


def synth_speech(text, voice, rate):
    fd, path = tempfile.mkstemp(suffix=".wav"); os.close(fd)
    subprocess.run(["say", "-v", voice, "-r", str(rate), "--file-format=WAVE", "--data-format=LEI16@16000", "-o", path, "--", text], check=True)
    sr, x = wavfile.read(path); os.unlink(path)
    assert sr == SR
    return x.astype(float) / 32768


def lpc(frame, order):
    r = np.correlate(frame, frame, "full")[len(frame) - 1:len(frame) + order]
    if r[0] <= 1e-9:
        return None
    a = np.zeros(order + 1); a[0] = 1; e = r[0]
    for i in range(1, order + 1):
        k = -(r[i] + a[1:i] @ r[i - 1:0:-1]) / e
        a[1:i + 1] = a[1:i + 1] + k * np.r_[a[i - 1:0:-1], 1]
        e *= 1 - k * k
    return a


def formants(frame, prev):
    a = lpc(frame * np.hamming(len(frame)), 14)
    if a is None:
        return prev
    roots = [z for z in np.roots(a) if np.imag(z) > 0]
    cand = sorted((np.angle(z) * SR / (2 * np.pi), -np.log(abs(z)) * SR / np.pi) for z in roots)
    cand = [(f, bw) for f, bw in cand if 150 < f < 4000 and bw < 500]
    out, lo = [], [(200, 1000), (650, 2700), (1700, 3600)]
    for i, (fmin, fmax) in enumerate(lo):
        choices = [c for c in cand if fmin <= c[0] <= fmax and (not out or c[0] > out[-1][0] + 150)]
        out.append(min(choices, key=lambda c: abs(c[0] - prev[i][0])) if choices else prev[i])
    return out


def envelope_db(frame, hz):
    spec = np.abs(np.fft.rfft(frame * np.hanning(len(frame)), 1024))
    k = np.clip((np.asarray(hz) / SR * 1024).astype(int), 0, len(spec) - 1)
    return np.array([20 * np.log10(spec[max(i - 2, 0):i + 3].max() + 1e-9) for i in k])


def pitch(frame):
    f = frame - frame.mean()
    ac = np.correlate(f, f, "full")[len(f) - 1:]
    if ac[0] <= 1e-9:
        return 0.0, 0.0
    lo, hi = int(SR / 300), int(SR / 70)
    lag = lo + int(np.argmax(ac[lo:hi]))
    return SR / lag, ac[lag] / ac[0]


def analyze(x):
    pre = lfilter([1, -0.95], 1, x)
    n = (len(x) - WIN) // HOP
    rms, f0, clar, fm, lev, zcr = [], [], [], [], [], []
    prev = [(500, 100), (1500, 150), (2500, 200)]
    for i in range(n):
        seg, pseg = x[i * HOP:i * HOP + WIN], pre[i * HOP:i * HOP + WIN]
        rms.append(np.sqrt(np.mean(seg ** 2)))
        p, c = pitch(seg); f0.append(p); clar.append(c)
        prev = formants(pseg, prev); fm.append(prev)
        lev.append(envelope_db(pseg, [f for f, _ in prev]))
        zcr.append(np.mean(np.abs(np.diff(np.sign(seg)))) / 2)
    rms = np.array(rms); loud = rms / (np.percentile(rms, 98) + 1e-9)
    voiced = (np.array(clar) > 0.45) & (loud > 0.05) & (np.array(zcr) < 0.25)
    voiced = medfilt(voiced.astype(float), 3) > 0.5
    fm = np.array(fm)
    for k in range(3):
        fm[:, k, 0] = medfilt(fm[:, k, 0], 5)
    f0 = medfilt(np.array(f0), 5)
    return dict(loud=loud, voiced=voiced, f0=f0, fm=fm, lev=np.array(lev), zcr=np.array(zcr))


MAX_SAMPLES = 255


def tone(hz, amp, delay_s, periods, square=0):
    """Tone of whole periods, so it starts and ends on a zero crossing (no click)."""
    p = max(2, min(256, round(FW_RATE / hz)))
    return [square, amp, delay_s / FW_RATE * 1000, periods * p / FW_RATE * 1000, FW_RATE / p], periods * p


def voiced_burst(fm, lev_db, loud, period_ms):
    rel = 10 ** ((lev_db - lev_db.max()) / 20)
    budget = min(int(period_ms * FW_RATE / 1000) - 4, 2 * MAX_SAMPLES)
    tones = []
    for (hz, bw), r in zip(fm, rel):
        bw = np.clip(bw, 60, 300)
        p = round(FW_RATE / hz)
        per_seg = max(1, round(budget / 3 / p))
        delay = 0
        while len(tones) < 11 and delay <= MAX_SAMPLES and delay + per_seg * p <= budget and per_seg * p <= MAX_SAMPLES:
            amp = loud * r * np.exp(-np.pi * bw * delay / FW_RATE) * eq_gain(hz)
            t, n = tone(hz, amp, delay, per_seg)
            tones.append(t); delay += n
    return tones


def noise_burst(loud, rng, span_ms=10.0):
    tones, delay = [], 0
    while len(tones) < 10 and delay <= MAX_SAMPLES:
        hz = rng.uniform(2500, 6000)
        t, n = tone(hz, 0.6 * loud * eq_gain(hz) * rng.uniform(0.5, 1), delay, int(rng.integers(2, 5)), int(rng.random() < 0.3))
        if delay + n > span_ms * FW_RATE / 1000:
            break
        tones.append(t); delay += n
    return tones


def sine_burst(fm, lev_db, loud, frame_ms):
    rel = 10 ** ((lev_db - lev_db.max()) / 20)
    budget = int(frame_ms * FW_RATE / 1000)
    out = []
    for (hz, _), r in zip(fm, rel):
        p = round(FW_RATE / hz)
        out.append(tone(hz, loud * r * eq_gain(hz), 0, max(1, min(MAX_SAMPLES, budget) // p))[0])
    return out


def schedule(an, click, gain, mode="pulse"):
    rng = np.random.default_rng(1)
    out, t, frame_ms = [], 0.0, HOP / SR * 1000
    total = len(an["loud"]) * frame_ms
    while t < total:
        i = min(int(t / frame_ms), len(an["loud"]) - 1)
        loud = an["loud"][i]
        if loud < 0.03:
            t += frame_ms; continue
        if an["voiced"][i] and mode == "sine":
            out.append((t, 0.0, sine_burst(an["fm"][i], an["lev"][i], loud, frame_ms)))
            t += frame_ms
        elif an["voiced"][i] and 70 < an["f0"][i] < 260:
            period = 1000 / an["f0"][i]
            out.append((t, click * loud, voiced_burst(an["fm"][i], an["lev"][i], loud, period)))
            t += period
        else:
            out.append((t, 0.0, noise_burst(loud * 0.7, rng)))
            t += frame_ms
    peak = np.percentile([max(tn[1] for tn in b[2]) for b in out], 90)
    lines = []
    for t, c, tones in out:
        parts = [f"{t:.2f} {c:.2f} {len(tones)}"] + [f"{sq} {min(1.0, a * gain / peak):.3f} {d:.2f} {du:.2f} {hz:.1f}" for sq, a, d, du, hz in tones]
        lines.append(" ".join(parts))
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("text")
    ap.add_argument("-v", "--voice", default="Fred")
    ap.add_argument("-r", "--rate", type=int, default=110)
    ap.add_argument("--click", type=float, default=0.0, help="Gaussian click per glottal pulse (0-~20)")
    ap.add_argument("--gain", type=float, default=1.0)
    ap.add_argument("-m", "--mode", choices=["pulse", "sine"], default="sine", help="pulse: formant bursts per pitch cycle; sine: sine-wave speech")
    a = ap.parse_args()
    an = analyze(synth_speech(a.text, a.voice, a.rate))
    print("\n".join(schedule(an, a.click, a.gain, a.mode)))
    print(f"frames={len(an['loud'])} voiced={an['voiced'].mean():.0%}", file=sys.stderr)


if __name__ == "__main__":
    main()
