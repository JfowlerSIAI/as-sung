"""Sentences about a recording that can be played. A notes file goes in, and a page comes out on this machine only.

"Listen at 2:49" makes someone else do the work. Here they touch the sentence and hear the place, from a second before.
The sentence is lit while its place is playing. Where the place ends, the light leaves it and the recording goes on.
(The idea is GPT-6.3 Astra's.)

A notes file is JSON that you can write by hand:

    {"title": "Three places in the second take",
     "by": "Ana", "to": "Joe", "date": "2026-05-01",                 all optional
     "preface": "A line before the first sentence.",                 optional
     "room": 1.0,                                                    optional: seconds of sound before a beginning
     "notes": [
       {"recording": "take-2.mp3",                                   from this file's folder, unless it begins with / or ~
        "name": "The Piano, take 2",                                 optional
        "begin": "0:11.2", "end": 14.5,                              minutes:seconds, or seconds
        "sentence": "She drops the *not*, and now it's a promise.",
        "by": "Joe",                                                 optional: when someone else wrote this one
        "marks": [{"at": "0:12.9", "words": "here"}],                optional: a thread drawn at one moment
        "beside": [{"begin": 40, "end": 43, "words": "the second time"}],
        "voice": "take-2-voice.wav",                                 optional: the voice alone, as long as the recording
        "score": "take-2.abc", "score_starts": 0.0}]}                optional: the plan, and where its first bar begins

`*Stars*` are italics. Several sentences can share a recording. `beside` sets other places of the same recording under
the sentence, one strip each on one scale: give them the same length, begin each at the same point of its phrase, and
they line up. `voice` draws the voice alone in place of the whole band. `score` draws the notes and chords that were
planned. They're lined up with the recording by `score_starts` alone, and nobody checks that the singer kept to them.

The page never shows a path or a file's name. A recording without a `name` has no name there, which helps when someone
should listen without knowing whose it is. The sentence can still give it away, and so can the title and tags inside the
sound file, which is served as it is.

**Serve only a notes file you trust.** It can name any sound file on your machine, and while the page is up, any program
on your machine can fetch the ones it names.

ffprobe and ffmpeg give the length and the shape of the sound. Without them the page still plays, and draws a plain line.
The notes are read again on every load, so a changed word shows when the page is reloaded.
"""
import argparse
import array
import hashlib
import json
import math
import re
import secrets
import shutil
import subprocess
import sys
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import score as planned
from .files import as_input, tracks
from .score import clock

HERE = Path(__file__).resolve().parent
PAGE = HERE / "page.html"
FONTS = HERE / "fonts"
FONT_FILES = ("Newsreader.ttf", "Newsreader-Italic.ttf", "IBMPlexMono-Regular.ttf")

BEFORE_S = 1.0                   # the room before a beginning: the sound comes up out of quiet over the first of it, so a
                                 # word caught half-way is not heard (a notes file's "room" gives another, 0 to 10)
AFTER_S = 1.0                    # how far past a place's end its drawing runs; the sound itself goes on
NEAR_POINTS = 1200               # at most this many points in one drawn stretch
WHOLE_POINTS = 1400              # points in a whole recording's shape
NEAR_PER_S = 50                  # points a second in the stretch drawn under a sentence
KINDS = {".flac": "audio/flac", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".m4a": "audio/mp4",
         ".opus": "audio/ogg"}
NOTE_KEYS = {"recording", "name", "begin", "end", "sentence", "by", "marks", "beside", "voice", "score", "score_starts"}
TOP_KEYS = {"title", "by", "to", "date", "preface", "room", "notes"}


def seconds(x):
    """A place on a recording: a number of seconds, or "2:52.75", or "1:02:03"."""
    if isinstance(x, bool) or x is None:
        raise ValueError("no time given")
    if isinstance(x, (int, float)):
        if not math.isfinite(x):
            raise ValueError(f"{x} is not a time")
        return float(x)
    parts = str(x).strip().split(":")
    if not 1 <= len(parts) <= 3 or not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts):
        raise ValueError(f"{x!r} is not a time (use seconds, or minutes:seconds)")
    t = 0.0
    for p in parts:
        t = t * 60 + float(p)
    return t


def playable(path):
    """Whether this is a sound file by its ending. A link must lead to one: the file it leads to is the one sent."""
    return path.suffix.lower() in KINDS and path.resolve().suffix.lower() in KINDS


def where(p, notes_path):
    """A path in a notes file: from that file's folder, unless it begins with / or ~."""
    p = str(p)
    try:
        p = Path(p).expanduser() if p.startswith("~") else Path(p)
    except RuntimeError:                                       # ~mix.wav is a file's name, and nobody's home
        p = Path(p)
    return p if p.is_absolute() else Path(notes_path).resolve().parent / p


_lengths = {}


def length(path):
    """A recording's length in seconds, or None when it cannot be measured."""
    return measured(path)[0]


def measured(path):
    """(its length or None, whether the file itself says so rightly). Measured once for each state of the file."""
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _lengths:
        _lengths[key] = _length(path)
    return _lengths[key]


def _length(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", *as_input(path)],
                           capture_output=True, text=True, timeout=30)
        secs = float(r.stdout.strip())
        if path.suffix.lower() == ".mp3":                      # an MP3 may not say how long it is, and then this was a guess: count it
            r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "packet=pts_time,duration_time", "-of", "csv=p=0", *as_input(path)],
                               capture_output=True, text=True, timeout=60)
            at, long = r.stdout.split()[-1].split(",")[:2]
            counted = float(at) + float(long)
            return counted, abs(counted - secs) < 0.5
        return (secs, True) if math.isfinite(secs) and secs > 0 else (None, True)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        pass
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path)) as w:
                return w.getnframes() / w.getframerate(), True
        except (OSError, wave.Error, EOFError):
            pass
    return None, True


def read(notes_path):
    """A notes file as (doc, wrong, odd). `wrong` are things that keep a sentence from playing; `odd` are things worth
    a second look that stop nothing. A sentence that is wrong stays in the doc with its reasons, so the page can still
    show the writing. Raises ValueError only when the file is not a notes file at all."""
    try:
        raw = json.loads(Path(notes_path).read_text(encoding="utf-8-sig"))
    except OSError as e:
        raise ValueError(f"cannot be read: {e.strerror}") from e              # its words go to the page, so they hold no path
    except ValueError as e:
        raise ValueError(f"cannot be read as JSON: {e}") from e
    if not isinstance(raw, dict) or not isinstance(raw.get("notes"), list):
        raise ValueError('wants an object with a "notes" list')
    wrong, odd, recs, notes, index, lengths = [], [], [], [], {}, {}
    room = BEFORE_S
    if raw.get("room") is not None:
        if isinstance(raw["room"], (int, float)) and not isinstance(raw["room"], bool) and 0 <= raw["room"] <= 10:
            room = float(raw["room"])
        else:
            wrong.append('"room" wants a number of seconds from 0 to 10')
    for k in sorted(set(raw) - TOP_KEYS):
        odd.append(f'"{k}" is not a word a notes file knows (it is ignored)')
    if not raw["notes"]:
        wrong.append("there are no notes in it")
    for i, n in enumerate(raw["notes"], 1):
        mine = []
        if not isinstance(n, dict):
            wrong.append(f"note {i}: is not an object")
            continue
        for k in sorted(set(n) - NOTE_KEYS):
            odd.append(f'note {i}: "{k}" is not a word a note knows (it is ignored)')
        sentence = n.get("sentence")
        if not isinstance(sentence, str) or not sentence.strip():
            mine.append("has no sentence")
            sentence = ""
        rec, path, dur = None, None, None
        if not isinstance(n.get("recording"), str) or not n["recording"].strip():
            mine.append("names no recording")
        else:
            path = where(n["recording"], notes_path)
            if not path.is_file():
                mine.append("its recording is not on this machine")
                path = None
            elif not playable(path):
                mine.append(f"its recording is a {path.resolve().suffix or 'file with no ending'}, which the page cannot play")
                path = None
            elif length(path) is None and shutil.which("ffprobe"):
                mine.append("its recording doesn't seem to hold any sound")
                path = None
        if path is not None:
            key = str(path.resolve())
            if key not in index:
                if key not in lengths:
                    lengths[key] = length(path)
                    if lengths[key] is None:
                        odd.append(f"note {i}: its recording's length could not be measured, so no time was checked against it")
                    if not measured(path)[1]:
                        odd.append(f"note {i}: its MP3 doesn't say how long it is, so a browser may play the wrong place. A copy that does: "
                                   "ffmpeg -i in.mp3 -map 0:a -c copy out.mp3")
                    try:
                        if tracks(path) > 1:
                            odd.append(f"note {i}: its recording holds more than one audio track, and the browser may play another than the one that's drawn")
                    except OSError:
                        pass
                index[key] = len(recs)
                recs.append({"path": path, "name": None, "dur": lengths[key], "marks": [], "voice": None, "score": None, "score_starts": None})
            rec, dur = index[key], lengths[key]
            name = n.get("name")
            if isinstance(name, str) and name.strip():
                if recs[rec]["name"] and recs[rec]["name"] != name.strip():
                    odd.append(f"note {i}: calls its recording \"{name.strip()}\", an earlier note \"{recs[rec]['name']}\" (the earlier name is kept)")
                recs[rec]["name"] = recs[rec]["name"] or name.strip()
            for k in ("voice", "score"):
                if n.get(k) is None:
                    continue
                f = where(n[k], notes_path) if isinstance(n[k], str) and n[k].strip() else None
                if f is None or not f.is_file():
                    odd.append(f"note {i}: its {k} is not on this machine (the page does without it)")
                elif recs[rec][k] and recs[rec][k] != f:
                    odd.append(f"note {i}: gives its recording another {k} than an earlier note (the earlier one is kept)")
                else:
                    apart = abs((length(f) or dur) - dur) if k == "voice" and dur else 0
                    if apart >= 0.75:
                        odd.append(f"note {i}: its voice and its recording differ in length by {apart:.1f} s (the page does without the voice)")
                    else:
                        recs[rec][k] = f
            if n.get("score_starts") is not None:
                try:
                    starts = seconds(n["score_starts"])
                    if recs[rec]["score_starts"] not in (None, starts):
                        odd.append(f"note {i}: starts its recording's score somewhere else than an earlier note (the earlier one is kept)")
                    else:
                        recs[rec]["score_starts"] = starts
                except ValueError as e:
                    odd.append(f"note {i}: where its score starts: {e} (0 is used)")
            if recs[rec]["score"] is not None:
                try:
                    planned.parse(recs[rec]["score"].read_text(encoding="utf-8-sig"))
                except (OSError, ValueError) as e:
                    odd.append(f"note {i}: its score can't be read (the page does without it): {e}")
                    recs[rec]["score"] = None
        begin = end = None
        try:
            begin, end = seconds(n.get("begin")), seconds(n.get("end"))
        except ValueError as e:
            mine.append(f"its beginning or end: {e}")
        if begin is not None and end is not None:
            if begin < 0:
                mine.append("it begins before the recording does")
            elif end <= begin:
                mine.append(f"its end ({clock(end)}) is not after its beginning ({clock(begin)})")
            elif dur is not None and end > dur + 0.05:
                mine.append(f"its end ({clock(end)}) is past the recording's end ({clock(dur)})")
        for j, m in enumerate(n.get("marks") or [], 1) if isinstance(n.get("marks") or [], list) else []:
            try:
                at = seconds(m.get("at") if isinstance(m, dict) else None)
                words = m.get("words")
                if not isinstance(words, str) or not words.strip():
                    raise ValueError("it has no words")
                if dur is not None and not 0 <= at <= dur + 0.05:
                    raise ValueError(f"{clock(at)} is past the recording's end ({clock(dur)})")
                if rec is not None and not any(abs(x["at"] - at) < 1e-6 and x["words"] == words.strip() for x in recs[rec]["marks"]):
                    recs[rec]["marks"].append({"at": at, "words": words.strip()})
            except ValueError as e:
                wrong.append(f"note {i}, mark {j}: {e}")
        if n.get("marks") is not None and not isinstance(n["marks"], list):
            wrong.append(f"note {i}: its marks are not a list")
        beside = []
        if n.get("beside") is not None and not isinstance(n["beside"], list):
            wrong.append(f"note {i}: what is set beside it is not a list")
        for j, b in enumerate(n["beside"] if isinstance(n.get("beside"), list) else [], 1):
            try:
                if not isinstance(b, dict):
                    raise ValueError("it is not an object")
                b0, b1 = seconds(b.get("begin")), seconds(b.get("end"))
                if b0 < 0:
                    raise ValueError("it begins before the recording does")
                if b1 <= b0:
                    raise ValueError(f"its end ({clock(b1)}) is not after its beginning ({clock(b0)})")
                if dur is not None and b1 > dur + 0.05:
                    raise ValueError(f"its end ({clock(b1)}) is past the recording's end ({clock(dur)})")
                words = b.get("words")
                beside.append({"begin": b0, "end": b1, "words": words.strip() if isinstance(words, str) else ""})
            except ValueError as e:
                wrong.append(f"note {i}, beside {j}: {e}")
        wrong += [f"note {i}: {w}" for w in mine]
        notes.append({"rec": rec if not mine else None, "begin": begin, "end": end, "sentence": sentence.strip(),
                      "by": n["by"].strip() if isinstance(n.get("by"), str) and n["by"].strip() else None, "wrong": mine,
                      "beside": beside if not mine else []})
    used = sorted({n["rec"] for n in notes if n["rec"] is not None})          # a recording that no sentence can play isn't given out
    for n in notes:
        n["rec"] = used.index(n["rec"]) if n["rec"] is not None else None
    recs = [{**recs[i], "score_starts": recs[i]["score_starts"] or 0.0} for i in used]
    text = lambda k: raw[k].strip() if isinstance(raw.get(k), str) and raw[k].strip() else None  # noqa: E731
    return {"title": text("title"), "by": text("by"), "to": text("to"), "date": text("date"), "preface": text("preface"),
            "room": room, "recordings": recs, "notes": notes}, wrong, odd


# ---- what a recording looks like: how loud it is from moment to moment, and what lies beside it

def _levels(path, t0, t1, n, rate):
    """n levels (root mean square, as floats) between t0 and t1 of a recording, or None when ffmpeg cannot say."""
    try:
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t0):.3f}", "-t", f"{max(0.01, t1 - t0):.3f}", *as_input(path),
                            "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"], capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    y = array.array("h")
    y.frombytes(r.stdout[:len(r.stdout) // 2 * 2])
    if sys.byteorder == "big":
        y.byteswap()
    want = int(round((t1 - t0) * rate))
    if r.returncode != 0 or want <= 0 or len(y) < min(want, rate) // 4:
        return None
    out = []
    for i in range(n):
        seg = y[i * want // n:max(i * want // n + 1, (i + 1) * want // n)]
        out.append(math.sqrt(sum(v * v for v in seg) / len(seg)) / 32768.0 if len(seg) else 0.0)
    return out


def _percent(levels, top):
    return [min(100, round(100 * v / top)) for v in levels] if levels and top > 0 else None


_seen = {}


def _look(rec):
    """What a recording looks like, kept while the server runs and looked at again if a file changes:
    {"level": [0..100], "top": loudest level, "voice": {"path", "top"} or None, "score": {...} or None}."""
    path, dur, stem, abc = rec["path"], rec["dur"], rec["voice"], rec["score"]
    key = tuple((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in (path, stem, abc) if f) + (rec["score_starts"],)
    if key in _seen:
        return _seen[key]
    whole = _levels(path, 0.0, dur, WHOLE_POINTS, 2000) if dur else None
    top = max(whole) if whole else 0.0
    seen = {"level": _percent(whole, top), "top": top, "voice": None, "score": None}
    if dur and stem:
        v = _levels(stem, 0.0, dur, WHOLE_POINTS // 2, 2000)
        if v and max(v) > 0:
            seen["voice"] = {"path": stem, "top": max(v)}
    if abc:
        seen["score"] = _score(abc, rec["score_starts"])
    _seen[key] = seen
    return seen


def _score(f, starts):
    """The planned notes of the lead (or of the first part, when no part is called Vocal) and the chord names, moved to
    the recording's clock. None for a score that can't be read."""
    try:
        sc = planned.parse(f.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    voice = planned.LEAD if planned.LEAD in sc["bars"] else next(iter(sc["bars"]), None)
    notes = [[round(n["t"] + starts, 3), round(n["d"], 3), n["midi"]] for n in planned.lead(sc, voice)]
    ch = [c for c in sc["chords"] if c["voice"] == voice] or sc["chords"]
    chords = [[round(c["t"] + starts, 3), round((ch[i + 1]["t"] if i + 1 < len(ch) else sc["end"]) + starts, 3), c["name"][:12]] for i, c in enumerate(ch)]
    return {"notes": notes, "chords": chords} if notes or chords else None


_SALT = secrets.token_bytes(16)


def ident(path):
    """The name a recording is fetched by. It says nothing, it is another one every time the server starts, and it belongs to
    this file as it is now: a page left open never gets another take because the notes were put in another order."""
    st = path.stat()
    return hashlib.blake2b(repr((str(path.resolve()), st.st_mtime_ns, st.st_size)).encode(), key=_SALT, digest_size=12).hexdigest()


def for_page(notes_path):
    """Everything the page is given. No path and no file's name is in it."""
    doc, wrong, odd = read(notes_path)

    recs = []
    for r in doc["recordings"]:
        seen = _look(r)
        recs.append({"id": ident(r["path"]), "name": r["name"], "dur": r["dur"], "level": seen["level"], "marks": r["marks"],
                     "score": seen["score"], "of": "voice" if seen["voice"] else "band"})

    def stretch(r, seen, a, b):
        """The sound between a and b as the page draws it: the voice alone when it was kept, the whole band when not."""
        src, top = (seen["voice"]["path"], seen["voice"]["top"]) if seen["voice"] else (r["path"], seen["top"])
        key = (str(src), src.stat().st_mtime_ns, top, round(a, 3), round(b, 3))
        if key not in _seen:
            _seen[key] = _percent(_levels(src, a, b, max(24, min(NEAR_POINTS, int((b - a) * NEAR_PER_S))), 4000), top)
        return _seen[key]

    notes = []
    for n in doc["notes"]:
        out = {k: n[k] for k in ("rec", "begin", "end", "sentence", "by", "wrong")}
        if n["rec"] is not None:
            r = doc["recordings"][n["rec"]]
            seen = _look(r)
            a = max(0.0, n["begin"] - doc["room"])
            b = min(r["dur"], n["end"] + AFTER_S) if r["dur"] else n["end"] + AFTER_S
            out["near"] = {"a": round(a, 3), "b": round(b, 3), "level": stretch(r, seen, a, b)}
            out["beside"] = [{"begin": x["begin"], "end": x["end"], "words": x["words"], "a": round(max(0.0, x["begin"] - doc["room"]), 3),
                              "level": stretch(r, seen, x["begin"], x["end"])} for x in n["beside"]]
        notes.append(out)
    return {"title": doc["title"], "by": doc["by"], "to": doc["to"], "date": doc["date"], "preface": doc["preface"],
            "room": {"before": doc["room"], "after": AFTER_S}, "recordings": recs, "notes": notes, "wrong": wrong}, doc


# ---- the server: this machine only, and only the recordings the notes file names

class Handler(BaseHTTPRequestHandler):
    notes_path = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, kind):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _file(self, path, kind):
        """A file, whole or the part a Range header asks for, so the page can seek."""
        size = path.stat().st_size
        start, end, code = 0, size - 1, 200
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", (self.headers.get("Range") or "").strip())
        if m and (m[1] or m[2]):
            if m[1]:
                start, end = int(m[1]), min(int(m[2]), size - 1) if m[2] else size - 1
            else:
                start = max(0, size - int(m[2]))
            if start >= size or start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-store")
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with path.open("rb") as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(262144, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        # A page elsewhere can point its own name at 127.0.0.1 and ask for this. Its name is then in the Host header.
        if re.sub(r":\d+$", "", self.headers.get("Host") or "") not in ("127.0.0.1", "localhost"):
            return self._send(403, b"this machine only", "text/plain")
        p = self.path.split("?", 1)[0]
        try:
            if p in ("/", "/index.html"):
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if p == "/notes.json":
                try:
                    page, _ = for_page(self.notes_path)
                except ValueError as e:
                    page = {"title": None, "recordings": [], "notes": [], "room": {"before": BEFORE_S, "after": AFTER_S},
                            "wrong": [f"the notes file {e}"]}
                return self._send(200, json.dumps(page, ensure_ascii=False).encode(), "application/json")
            if p.startswith("/audio/"):
                for r in read(self.notes_path)[0]["recordings"]:
                    if ident(r["path"]) == p[7:]:
                        return self._file(r["path"], KINDS[r["path"].suffix.lower()])
            if p.startswith("/fonts/") and p[7:] in FONT_FILES and (FONTS / p[7:]).is_file():
                return self._send(200, (FONTS / p[7:]).read_bytes(), "font/ttf")
        except (OSError, ValueError):
            pass
        self._send(404, b"not here", "text/plain")


def server(notes_path, port=8831):
    """The server for one notes file, not yet serving: on 127.0.0.1 and nowhere else. Port 0 takes a free one."""
    handler = type("NotesHandler", (Handler,), {"notes_path": Path(notes_path)})
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    httpd.daemon_threads = True
    return httpd


def say(notes_path, out=sys.stdout):
    """Print what a notes file holds and what is wrong with it. True when nothing is wrong."""
    try:
        doc, wrong, odd = read(notes_path)
    except ValueError as e:
        print(f"{notes_path}: {e}", file=out)
        return False
    good = sum(1 for n in doc["notes"] if not n["wrong"])
    print(f"{notes_path}: {len(doc['notes'])} sentence{'s' * (len(doc['notes']) != 1)} on "
          f"{len(doc['recordings'])} recording{'s' * (len(doc['recordings']) != 1)}, {good} that can be played", file=out)
    for w in wrong:
        print(f"  wrong: {w}", file=out)
    for o in odd:
        print(f"  odd:   {o}", file=out)
    if not wrong:
        print("  nothing wrong", file=out)
    return not wrong


def main(argv=None):
    ap = argparse.ArgumentParser(prog="as_sung page", allow_abbrev=False, description="Serve a page of sentences that can be played, on this machine only. "
                                 "The first lines of as_sung/page.py show how to write a notes file.",
                                 epilog="Give a note a `score` and the planned notes are drawn over the sound. A notes file can name any sound file "
                                 "on your machine, so serve only one you trust.")
    ap.add_argument("notes", type=Path)
    ap.add_argument("--check", action="store_true", help="only say what is wrong with the notes file")
    ap.add_argument("--port", type=int, default=8831)
    a = ap.parse_args(argv)
    fine = say(a.notes)                                     # a sentence that can't be played is still shown as writing
    if a.check:
        return 0 if fine else 1
    try:
        httpd = server(a.notes, a.port)
    except OSError as e:
        sys.exit(f"port {a.port}: {e.strerror}. Name another with --port.")
    print(f"http://127.0.0.1:{httpd.server_address[1]}/   (Ctrl-C stops it)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
