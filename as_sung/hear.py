"""Write down the words sung in a recording, each with its time. Runs on the processor.

The song is heard in separate windows of 30 seconds that share 5. Whisper told to carry its own words forward can lock
on to a phrase that nobody sang: one of our songs came back as "We'll be right back." seven times over, while every line
was being sung clearly. Separate windows can't pass a mistake along. Where two windows meet, both heard the
same few seconds. The join is made at a word they agree on, as near the middle as there is one.

It is a transcriber, and singing is hard. It mishears words, it misses lines that were sung, and in an instrumental it
may write "Thank you." when nobody spoke.

This is the one tool here that needs a package (faster-whisper) and a model. The README says how to get them.
"""
import argparse
import json
import sys
import time
from pathlib import Path

from .files import free, tracks, write_new
from .words import norm

MODEL = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
REVISION = "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"          # the commit we have used; a name alone can come to mean another model


def join(before, after, lo, hi):
    """Two windows' words [start, end, word, ...] as one run. Both heard the stretch from lo to hi, and may put the same
    word at different times. Pair up the words they agree on, in order, as many as will go, so that "no no no no" is four
    in both and four in the end. Then take the first window's words up to the pair nearest the middle, and the second's
    from there. If they agree on nothing, cut at the middle."""
    middle = lambda w: (w[0] + w[1]) / 2
    centre = (lo + hi) / 2
    A, B = [i for i, w in enumerate(before) if middle(w) >= lo - 1], [j for j, w in enumerate(after) if middle(w) <= hi + 1]
    best = {}                                                 # (how far into A, into B) -> (pairs, minus the seconds between them, the pairs)
    for x in range(len(A) + 1):
        for y in range(len(B) + 1):
            now = max(best.get((x - 1, y), (0, 0.0, ())), best.get((x, y - 1), (0, 0.0, ())), key=lambda b: b[:2])
            if x and y:
                a, b = before[A[x - 1]], after[B[y - 1]]
                apart = abs(middle(a) - middle(b))
                if apart <= 1 and norm(a[2]) and norm(a[2]) == norm(b[2]):
                    k, near, pairs = best[x - 1, y - 1]
                    now = max(now, (k + 1, near - apart, (*pairs, (A[x - 1], B[y - 1]))), key=lambda b: b[:2])
            best[x, y] = now
    pairs = best[len(A), len(B)][2]
    if not pairs:
        return [w for w in before if middle(w) < centre] + [w for w in after if middle(w) >= centre]
    i, j = min(pairs, key=lambda p: abs(middle(before[p[0]]) + middle(after[p[1]]) - 2 * centre))
    since = before[i][0]                                      # the second window may be the earlier clock of the two; time still runs one way
    return before[:i + 1] + [[max(w[0], since), max(w[1], since), *w[2:]] for w in after[j + 1:]]


def hear(path, model=MODEL, revision=None, language="en", window=30, overlap=5, threads=6):
    """{"words": [[start, end, word, how sure 0-1], ...], "duration": seconds, ...}"""
    try:
        from faster_whisper import WhisperModel, decode_audio
    except ImportError:
        raise RuntimeError("faster-whisper isn't installed in this Python. The README, under \"hear\", says how.") from None
    if not 0 <= overlap < window:
        raise ValueError("the overlap has to be shorter than the window")
    if revision is None and model == MODEL:
        revision = REVISION
    try:
        if tracks(path) > 1:
            raise ValueError(f"{Path(path).name} holds more than one audio track. Make a file with the one you mean")
    except OSError:
        pass                                                  # no ffprobe to ask; the first track is the one that's heard
    t = time.time()
    audio = decode_audio(str(Path(path).absolute()), sampling_rate=16000)      # absolute, or a name like file:x would be an order
    whisper = WhisperModel(model, revision=revision, device="cpu", compute_type="int8", cpu_threads=threads)
    words = []
    size, step = window * 16000, (window - overlap) * 16000
    starts = list(range(0, max(1, len(audio) - overlap * 16000), step))
    for k, start in enumerate(starts):
        segments, _ = whisper.transcribe(audio[start:start + size], language=language, vad_filter=False, beam_size=5,
                                         no_speech_threshold=None, log_prob_threshold=None,
                                         condition_on_previous_text=False, word_timestamps=True)
        off = start / 16000
        mine = [[round(off + w.start, 2), round(off + w.end, 2), w.word.strip(), round(w.probability, 2)]
                for s in segments for w in s.words or [] if w.word.strip()]
        words = join(words, mine, off, off + overlap) if k else mine
    return {"words": words, "duration": round(len(audio) / 16000, 2), "language": language or "guessed in each window",
            "model": model, "revision": revision, "took_s": round(time.time() - t, 1)}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="as_sung hear", allow_abbrev=False, description="Write down the sung words with their times. Nothing is sent anywhere. "
                                 "The first run downloads a model of about 1.6 GB from Hugging Face.",
                                 epilog="It mishears singing, misses lines that were sung, and may write words over an instrumental.")
    ap.add_argument("audio", type=Path)
    ap.add_argument("--out", type=Path, help="a new file for the JSON (default: print it)")
    ap.add_argument("--language", default="en", help="a code such as en or es, or `guess` (default en, the only one we have tried)")
    ap.add_argument("--threads", type=int, default=6)
    ap.add_argument("--model", default=MODEL, help="another faster-whisper model, or a folder holding one")
    ap.add_argument("--revision", help="the commit of --model to use")
    a = ap.parse_args(argv)
    if not a.audio.is_file():
        sys.exit(f"{a.audio}: no such file")
    if a.model != MODEL and not a.revision and not Path(a.model).is_dir():
        ap.error("name the --revision of another model, so the same words can be had again")
    try:
        if a.out:
            free(a.out)                                       # before the long part, and not after it
        print(f"listening to {a.audio.name} ...", file=sys.stderr)
        res = hear(a.audio, a.model, a.revision, None if a.language == "guess" else a.language, threads=a.threads)
    except (RuntimeError, ValueError, OSError) as e:
        sys.exit(str(e))
    text = json.dumps(res, ensure_ascii=False)
    try:
        if a.out:
            write_new(a.out, text + "\n")
    except OSError as e:
        print(f"{e}\nSo here it is instead:", file=sys.stderr)
        a.out = None
    if not a.out:
        print(text)
    print(f"{len(res['words'])} words in {res['duration']:.0f} s of sound, in {res['took_s']:.0f} s", file=sys.stderr)
    return 0
