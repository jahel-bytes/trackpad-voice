"""Score how intelligible the trackpad is: play, record with the mic, transcribe with Whisper.

Usage: eval/evaluate.py NAME -- [analyze.py args]   (results appended to eval/results.jsonl)

Scores per sentence: gain (how much the audio raises Whisper's log-probability of the true words
over hearing silence; clean speech is about +5.6, noise about 0), STOI, and Whisper word accuracy.
Caveat: macOS processes the built-in mic and suppresses steady tones, so quiet steady sounds score
lower than they sound. Trust your ear over this for final calls.
"""
import json, os, re, subprocess, sys, tempfile, time
import numpy as np
from scipy.io import wavfile
from scipy.signal import correlate
from pystoi import stoi

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)
import analyze as A  # noqa: E402

SENTENCES = [
    "Hello, this is your trackpad speaking.",
    "The birch canoe slid on the smooth planks.",
    "Glue the sheet to the dark blue background.",
    "It's easy to tell the depth of a well.",
    "These days a chicken leg is a rare dish.",
    "Rice is often served in round bowls.",
]
_model = None


def model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        _model = WhisperModel("small.en", device="cpu", compute_type="int8")
    return _model


def words(s):
    return re.sub(r"[^a-z' ]", " ", s.lower().replace("-", " ")).split()


def wer(ref, hyp):
    r, h = words(ref), words(hyp)
    d = np.arange(len(h) + 1)
    for i in range(1, len(r) + 1):
        prev, d[0] = d.copy(), i
        for j in range(1, len(h) + 1):
            d[j] = min(prev[j] + 1, d[j - 1] + 1, prev[j - 1] + (r[i - 1] != h[j - 1]))
    return d[len(h)] / len(r)


def transcribe(x):
    segs, _ = model().transcribe(x.astype(np.float32), language="en", beam_size=5, temperature=0, condition_on_previous_text=False, vad_filter=False)
    return " ".join(s.text.strip() for s in segs)


def logprob(x, text):
    """Mean log-probability Whisper gives the true words, given audio x (teacher-forced)."""
    from faster_whisper.audio import pad_or_trim
    from faster_whisper.tokenizer import Tokenizer
    m = model()
    tok = Tokenizer(m.hf_tokenizer, m.model.is_multilingual, task="transcribe", language="en")
    feat = m.feature_extractor(x.astype(np.float32))
    frames = min(feat.shape[-1], 3000)
    enc = m.encode(pad_or_trim(feat))
    toks = tok.encode(" " + text.strip())
    res = m.model.align(enc, tok.sot_sequence, [toks], frames)
    return float(np.mean(np.log(np.array(res[0].text_token_probs) + 1e-9)))


def gain_over_silence(x, text):
    """How much the audio raises the true sentence's log-probability above hearing nothing."""
    return logprob(x, text) - logprob(np.random.default_rng(0).normal(0, 1e-3, len(x)), text)


def align(ref, rec):
    def env(v):
        e = np.abs(v)
        return np.array([e[i:i + 160].mean() for i in range(0, len(e) - 160, 160)])
    er, ec = env(ref), env(rec)
    lag = int(np.argmax(correlate(ec - ec.mean(), er - er.mean(), mode="valid"))) * 160 if len(ec) > len(er) else 0
    out = rec[lag:lag + len(ref)]
    return np.pad(out, (0, len(ref) - len(out)))


def record_play(sched, seconds):
    fd, wav = tempfile.mkstemp(suffix=".wav"); os.close(fd)
    rec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "avfoundation", "-i", ":0", "-t", f"{seconds:.2f}", "-ac", "1", "-ar", "16000", wav])
    time.sleep(0.6)
    subprocess.run([os.path.join(REPO, "happlay")], input=sched, text=True, capture_output=True)
    rec.wait()
    sr, x = wavfile.read(wav); os.unlink(wav)
    return x.astype(float) / 32768


def main():
    name, args = sys.argv[1], sys.argv[sys.argv.index("--") + 1:]
    voice = args[args.index("-v") + 1] if "-v" in args else "Fred"
    rate = int(args[args.index("-r") + 1]) if "-r" in args else 110
    rows = []
    for s in SENTENCES:
        ref = A.synth_speech(s, voice, rate)
        sched = subprocess.run([sys.executable, "-W", "ignore", os.path.join(REPO, "analyze.py"), *args, "--", s], capture_output=True, text=True, check=True).stdout
        rec = record_play(sched, len(ref) / A.SR + 1.6)
        hyp = transcribe(rec)
        st = stoi(ref, align(ref, rec), A.SR, extended=False)
        g = gain_over_silence(rec, s)
        rows.append(dict(sentence=s, hyp=hyp, wer=wer(s, hyp), stoi=st, gain=g))
        print(f"  gain={g:+.2f} wer={rows[-1]['wer']:.2f} stoi={st:.3f}  {hyp!r}", flush=True)
        time.sleep(0.5)
    res = dict(name=name, args=args, wer=float(np.mean([r["wer"] for r in rows])), stoi=float(np.mean([r["stoi"] for r in rows])), gain=float(np.mean([r["gain"] for r in rows])), rows=rows)
    print(f"== {name}: GAIN {res['gain']:+.2f}  STOI {res['stoi']:.3f}  word accuracy {max(0, 1 - res['wer']):.0%}")
    with open(os.path.join(HERE, "results.jsonl"), "a") as f:
        f.write(json.dumps(res) + "\n")


if __name__ == "__main__":
    main()
