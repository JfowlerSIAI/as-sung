"""Read a planned score: the notes, the chords, the sections, and what the tune is like.

YuE2 writes a score in ABC notation before it sings: a `Vocal` part, an `Ins` part, chord names in quotes, and comments
such as `% verse` where a section begins. The score is a plan. It has no words under its notes, and the singer may add
to it or leave it, so it can't tell you what was sung.

    parse(text) -> {"bpm", "key", "meter", "end", "tempos", "unfinished",
                    "notes":    [{"t", "d", "midi", "voice", "section"}],
                    "sections": [{"t", "name"}],
                    "chords":   [{"name", "t", "bar", "beat", "voice", "section"}],
                    "bars":     {voice: [where each bar begins, and last where the final bar ends]}}
    tune(score)     the lead voice in numbers: range, pace, repeats, the lift into the chorus
    shape(score)    when the voice comes in, when it stops, and its longest rest

Every `t` and `d` is in seconds on the score's own clock. `bar` counts from 1 in its own voice, and `beat` is quarter
notes from the start of that bar.

This reads the part of ABC that YuE2 writes: notes, rests, multi-bar rests (Z), ties, accidentals, bar lines, chord
names, and changes of metre and tempo. Every line of music has to end with a bar line. Tuplets, grace notes, repeats,
modes, instructions to transpose and the rest of ABC raise ValueError, because a score read wrongly is worse than one
that's refused.

Two habits of YuE2's are read as they stand. It often writes a tie between two different notes; that joins nothing here,
and both notes are kept. And it sometimes stops in the middle of a bar, when a plan was never finished; `unfinished` is
then true.
"""
import argparse
import json
import re
import statistics as st
import sys
from pathlib import Path

BASE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
MAJOR = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7, "F": -1, "Bb": -2, "Eb": -3, "Ab": -4, "Db": -5,
         "Gb": -6, "Cb": -7}
MINOR = {"A": 0, "E": 1, "B": 2, "F#": 3, "C#": 4, "G#": 5, "D#": 6, "A#": 7, "D": -1, "G": -2, "C": -3, "F": -4, "Bb": -5,
         "Eb": -6, "Ab": -7}
NAMES = "C C# D D# E F F# G G# A A# B".split()
TOKEN = re.compile(r"\|+|Z(\d*)|([\^_=]*)([A-Ga-gz])([,']*)(\d*)(/*)(\d*)(-?)|(\s+)|(.)")
QUOTED = re.compile(r'"([^"]*)"')
HEADER = re.compile(r"[A-Za-z]:(?![|:])")         # `G:|` is a note and a repeat sign, and must not be passed over as a header
BAR = re.compile(r'(?:"[^"]*"|[^|"])*\|+')      # one bar as text: anything up to its bar line; a quoted name may hold anything
LEAD = "Vocal"               # what YuE2 calls the part the lead voice sings
SUNG_OCTAVE = -12            # YuE2's lead sings that part an octave under the page (in all 40 recordings we checked)


def _extras(text, line):
    """What may follow a key or a part's name: a clef or a label. Anything that could move the notes is refused."""
    for word in re.findall(r'[^\s=]+=(?:"[^"]*"|\S*)|\S+', text):
        name, _, value = word.partition("=")
        if name.lower() in ("octave", "transpose", "middle", "m", "score", "shift") or re.search(r"[+\-_^]8", word) or \
                not value and name not in ("treble", "bass", "alto", "tenor", "perc", "none"):
            raise ValueError(f"not understood: {word} in {line}")


def _key(text):
    """A key as written ("Dm", "Bb", "F# minor", "Cmaj") as (home note, minor). Raises for a mode it does not know."""
    line = "K:" + (text or "").strip()
    m = re.match(r"\s*([A-G][#b]?)(?:\s*(maj(?:or)?|m(?:in(?:or)?)?))?(?=\s|$)", text or "", re.I)
    if not m or m[1][0] not in "ABCDEFG":
        raise ValueError(f"key not understood: {line} (major and minor only)")
    try:
        _extras(text[m.end():], line)
    except ValueError:
        raise ValueError(f"key not understood: {line} (major and minor only, and nothing that moves the notes)") from None
    return m[1], (m[2] or "").lower() in ("m", "min", "minor")


def _fraction(m, i, line):
    if not int(m[i]) or not int(m[i + 1]):
        raise ValueError(f"not understood: {line}")
    return int(m[i]) / int(m[i + 1])


def note_name(midi):
    return f"{NAMES[int(round(midi)) % 12]}{int(round(midi)) // 12 - 1}"


def parse(text):
    bpm, unit, meter, key, unit_given = 120.0, 1 / 8, 1.0, {}, False
    notes, sections, clock, voice, bar_acc, section = [], [], {}, LEAD, {}, "intro"
    tied = {}                                             # voice -> (index of a note waiting for its tied continuation, its name on the page)
    chords, bars, key_as, meter_as, tempos = [], {}, None, None, []
    unfinished = None                                     # the line that stopped before its bar line, if one did
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("Q:"):
            m = re.fullmatch(r"Q:\s*(\d+)/(\d+)\s*=\s*(\d+(?:\.\d+)?)", line)
            if not m or not float(m[3]):
                raise ValueError(f"tempo not understood: {line} (write it as Q:1/4=96)")
            if clock and not tempos:                                  # music came before the first tempo, at the usual one
                tempos.append({"t": 0.0, "bpm": bpm})
            bpm = float(m[3]) * _fraction(m, 1, line) / 0.25        # as quarter notes a minute
            tempos.append({"t": round(max(clock.values(), default=0.0), 4), "bpm": bpm})
            continue
        if line.startswith("L:"):
            m = re.fullmatch(r"L:\s*(\d+)/(\d+)", line)
            if not m:
                raise ValueError(f"note length not understood: {line} (write it as L:1/8)")
            unit, unit_given = _fraction(m, 1, line), True
            continue
        if line.startswith("M:"):
            m = re.fullmatch(r"M:\s*(?:(\d+)/(\d+)|(C\|?))", line)
            if not m:
                raise ValueError(f"metre not understood: {line} (write it as M:4/4)")
            meter = _fraction(m, 1, line) if m[1] else 1.0
            meter_as = meter_as or (f"{int(m[1])}/{int(m[2])}" if m[1] else "2/2" if m[3] == "C|" else "4/4")
            if not unit_given and not clock:                         # what ABC says when there is no L: line
                unit = 1 / 16 if meter < 0.75 else 1 / 8
            continue
        if line.startswith("K:"):
            home, minor = _key(line[2:])
            table = MINOR if minor else MAJOR
            if home not in table:
                raise ValueError(f"key not understood: {line}")
            n = table[home]
            key = {c: 1 for c in "FCGDAEB"[:n]} if n > 0 else {c: -1 for c in "BEADGCF"[:-n]}
            key_as = key_as or home + ("m" if minor else "")
            continue
        if m := re.match(r"V:\s*(\w+)(.*)", line):
            voice = m[1]
            _extras(m[2], line)
            continue
        if line.startswith("%%"):                         # an instruction to a typesetter, and not a section
            if re.search(r"transpose|octave", line, re.I):
                raise ValueError(f"not understood: {line}")
            continue
        if line.startswith("%"):
            section = line[1:].strip().lower()
            sections.append({"t": round(max(clock.values(), default=0.0), 4), "name": section})
            continue
        if HEADER.match(line):
            if line[0] not in "ABCDFGHNORSTWXZrw":        # a title or a remark can be passed over; an order of parts or a macro changes the music
                raise ValueError(f"not understood: {line[:60]}")
            continue
        if unfinished:
            raise ValueError(f"a line of music has to end with a bar line: {unfinished[-60:]!r}")
        whole = 60.0 / bpm / 0.25                           # seconds in a whole note
        t = clock.get(voice, 0.0)
        starts = bars.setdefault(voice, [0.0])              # where each bar of this voice begins
        body, marks, pos = "", [], 0                        # the line without its quoted names, and where each name stood
        for q in QUOTED.finditer(line):
            body += line[pos:q.start()]
            marks.append((len(body), q[1]))
            pos = q.end()
        body += line[pos:]
        after_z = False
        for tok in TOKEN.finditer(body):
            if tok[10]:
                raise ValueError(f"ABC not understood: {tok[10]!r} at {body[max(0, tok.start() - 12):tok.start() + 16]!r}")
            if tok[9]:
                continue
            if tok[0].startswith("|"):
                if marks and marks[0][0] <= tok.start():
                    raise ValueError(f"the chord name {marks[0][1]!r} has no note or rest after it in its bar: {line[:60]!r}")
                bar_acc, after_z = {}, False
                if t - starts[-1] > 1e-9:
                    starts.append(t)
                continue
            if after_z or tok[0].startswith("Z") and t - starts[-1] > 1e-9:
                raise ValueError(f"a whole-bar rest (Z) has to stand alone in its bar: {line[:60]!r}")
            while marks and marks[0][0] <= tok.start():         # a name belongs to the note, rest or Z that follows it
                chords.append({"name": marks.pop(0)[1], "t": round(t, 4), "bar": len(starts), "beat": round((t - starts[-1]) / (whole / 4), 3),
                               "voice": voice, "section": section})
            if tok[0].startswith("Z"):
                k = int(tok[1] or 1)
                if not 0 < k <= 1000:
                    raise ValueError(f"not understood: a rest of {k} bars")
                starts += [t + i * meter * whole for i in range(1, k + 1)]
                t += k * meter * whole
                tied.pop(voice, None)
                after_z = True
                continue
            acc, letter, octs, num, slashes, den, tie = tok[2], tok[3], tok[4], tok[5], tok[6], tok[7], tok[8]
            if num and not int(num) or den and (not int(den) or not slashes):
                raise ValueError(f"not understood: a length in {tok[0]!r}")
            dur = unit * int(num or 1)
            if slashes:
                dur /= int(den) if den else 2 ** len(slashes)
            dur *= whole
            if letter == "z":
                tied.pop(voice, None)
            else:
                name = letter.upper()
                written = 60 + BASE[name] + (12 if letter.islower() else 0) + 12 * octs.count("'") - 12 * octs.count(",")
                prev = tied.pop(voice, None)
                if acc:
                    bar_acc[(voice, written)] = acc.count("^") - acc.count("_")
                if prev and prev[1] == written and not acc and (voice, written) not in bar_acc:
                    midi = notes[prev[0]]["midi"]               # a tie carries its accidental over the bar line, for this note only
                else:
                    midi = written + bar_acc.get((voice, written), key.get(name, 0))
                if prev and notes[prev[0]]["midi"] == midi:
                    idx = prev[0]
                    notes[idx]["d"] = round(notes[idx]["d"] + dur, 4)
                else:
                    notes.append({"t": round(t, 4), "d": round(dur, 4), "midi": midi, "voice": voice, "section": section})
                    idx = len(notes) - 1
                if tie:
                    tied[voice] = (idx, written)
            t += dur
        if marks:
            raise ValueError(f"the chord name {marks[0][1]!r} has no note or rest after it: {line[-60:]!r}")
        clock[voice] = t
        if after_z or t - starts[-1] > 1e-9:                    # fine on the last line of all: a plan that was cut off
            unfinished = line
    return {"bpm": tempos[0]["bpm"] if tempos else bpm, "end": round(max(clock.values(), default=0.0), 3), "notes": notes, "sections": sections,
            "chords": chords, "bars": {v: [round(x, 4) for x in b] for v, b in bars.items()}, "key": key_as, "meter": meter_as,
            "tempos": tempos, "unfinished": bool(unfinished), "ends": {v: round(t, 4) for v, t in clock.items()}}


def triad(name):
    """A written chord name as the triad on its root: (root pitch class, minor), or None when it does not begin with a
    note name. Whatever is stacked above the triad is folded away: `Am7/G` is A minor, `D6` is D major, `Bdim` counts as
    minor because its third is, and a `sus` chord, which has no third, counts as the major triad on its root."""
    m = re.match(r"([A-G])([#b]?)([^/]*)", name or "")
    if not m:
        return None
    minor = (m[3].startswith("m") and not m[3].startswith("maj")) or m[3].startswith("dim")
    return (BASE[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]]) % 12, minor


def tonic(key):
    """A key as written ("Dm", "Bb") as (home pitch class, minor), or None."""
    try:
        home, minor = _key(key)
    except ValueError:
        return None
    return (BASE[home[0]] + {"#": 1, "b": -1, "": 0}[home[1:]]) % 12, minor


def lead(score, voice=LEAD):
    return [n for n in score["notes"] if n["voice"] == voice]


def spans(score):
    """Sections as [{name, t0, t1, i}] in score time."""
    s = score["sections"]
    return [{"name": a["name"], "t0": a["t"], "t1": s[i + 1]["t"] if i + 1 < len(s) else score["end"], "i": i} for i, a in enumerate(s)]


def shape(score, voice=LEAD):
    """How the plan lays the voice out in time: the score's length, when the first note of the voice starts, when its
    last one ends, and the longest stretch between them with no note in it. None when the voice has no notes."""
    v = sorted(lead(score, voice), key=lambda n: n["t"])
    if not v:
        return None
    rest, at, end = 0.0, None, v[0]["t"] + v[0]["d"]
    for n in v[1:]:
        if n["t"] - end > rest:
            rest, at = n["t"] - end, end
        end = max(end, n["t"] + n["d"])
    return {"length_s": round(score["end"], 1), "first_note_s": round(v[0]["t"], 1), "last_note_end_s": round(end, 1),
            "longest_rest_s": round(rest, 1), "longest_rest_at_s": round(at, 1) if at is not None else None}


def _repeat_share(notes, n=4):
    """Share of notes that sit inside a run of n intervals-and-lengths that happens more than once: how much of the
    tune is made of repeated figures."""
    if len(notes) <= n:
        return 0.0
    shape = [(b["midi"] - a["midi"], round(b["d"] / a["d"], 2) if a["d"] else 0) for a, b in zip(notes, notes[1:])]
    grams = {}
    for i in range(len(shape) - n + 1):
        grams.setdefault(tuple(shape[i:i + n]), []).append(i)
    inside = set()
    for starts in grams.values():
        if len(starts) > 1:
            for i in starts:
                inside.update(range(i, i + n + 1))
    return round(len(inside) / len(notes), 2)


def tune(score, voice=LEAD):
    """One part in numbers. Pitches are as written."""
    v = lead(score, voice)
    if not v:
        return {"notes": 0}
    by = {}
    for sp in spans(score):
        ns = [n for n in v if sp["t0"] <= n["t"] < sp["t1"]]
        if ns:
            by.setdefault(sp["name"], []).append((sp, ns))
    kinds = {}
    for name, groups in by.items():
        ns = [n for _, g in groups for n in g]
        secs = sum(sp["t1"] - sp["t0"] for sp, _ in groups)
        sung = sum(max(0.0, min(n["t"] + n["d"], sp["t1"]) - max(n["t"], sp["t0"])) for sp, _ in groups for n in v)
        kinds[name] = {"sections": len(groups), "notes": len(ns), "median": st.median(n["midi"] for n in ns),
                       "low": min(n["midi"] for n in ns), "high": max(n["midi"] for n in ns),
                       "distinct_pitches": len({n["midi"] for n in ns}), "notes_per_s": round(len(ns) / max(sung, 1e-6), 2),
                       "rest_share": max(0.0, round(1 - sung / max(secs, 1e-6), 2)),
                       "longest_note_s": round(max(n["d"] for n in ns), 2)}
    out = {"notes": len(v), "low": min(n["midi"] for n in v), "high": max(n["midi"] for n in v),
           "range_st": max(n["midi"] for n in v) - min(n["midi"] for n in v), "distinct_pitches": len({n["midi"] for n in v}),
           "repeat_share": _repeat_share(v), "by_kind": kinds,
           "steps_share": round(sum(abs(b["midi"] - a["midi"]) <= 2 for a, b in zip(v, v[1:])) / max(len(v) - 1, 1), 2),
           "biggest_leap_st": max((abs(b["midi"] - a["midi"]) for a, b in zip(v, v[1:])), default=0)}
    if "chorus" in kinds and "verse" in kinds:
        out["chorus_lift_st"] = round(kinds["chorus"]["median"] - kinds["verse"]["median"], 1)
    ch = [g for _, g in by.get("chorus", [])]
    if len(ch) >= 2:                                        # do the first two choruses open with the same notes?
        a, b = ([n["midi"] for n in g[:12]] for g in ch[:2])
        k = min(len(a), len(b))
        out["choruses_open_alike"] = round(sum(x == y for x, y in zip(a, b)) / k, 2) if k else None
    return out


def describe(t):
    """The tune in plain words."""
    if not t.get("notes"):
        return "This part has no notes."
    k = t["by_kind"]
    bits = [f"{t['notes']} notes on {t['distinct_pitches']} pitches over {t['range_st']} semitones, "
            f"written {note_name(t['low'])} to {note_name(t['high'])}"]
    for name in ("verse", "chorus", "bridge"):
        if name in k:
            bits.append(f"{name}: {k[name]['distinct_pitches']} pitches around {note_name(k[name]['median'])}, "
                        f"{k[name]['notes_per_s']} notes a second while singing, {k[name]['rest_share']:.0%} rests")
    if "chorus_lift_st" in t:
        bits.append(f"the chorus sits {t['chorus_lift_st']:+.0f} semitones from the verse")
    bits.append(f"{t['repeat_share']:.0%} of the notes are in repeated figures")
    bits.append(f"{t['steps_share']:.0%} of the moves are steps, and the biggest leap is {t['biggest_leap_st']} semitones")
    if t.get("choruses_open_alike") is not None:
        bits.append(f"the first two choruses open {t['choruses_open_alike']:.0%} alike")
    return "\n".join("  " + b for b in bits)


def bar_places(text, voice=LEAD):
    """Where each bar of one voice stands in the file: [(bar number from 1, line index, first column, column after its
    bar line, how many bars share this text)]. A multi-bar rest `Z4|` is four bars sharing one piece of text."""
    out, cur, n = [], LEAD, 0
    for li, raw in enumerate(text.split("\n")):
        line = raw.strip()
        if m := re.match(r"V:\s*(\w+)", line):
            cur = m[1]
            continue
        if not line or line.startswith("%") or HEADER.match(line) or cur != voice:
            continue
        for m in BAR.finditer(raw):
            if not m.group(0).strip(" \t|"):                 # a bar line that opens a line of music closes no bar
                continue
            z = re.fullmatch(r'\s*(?:"[^"]*")?\s*Z(\d*)\s*\|+\s*', m.group(0))
            k = int(z[1] or 1) if z else 1
            for _ in range(k):
                n += 1
                out.append((n, li, m.start(), m.end(), k))
    return out


def clock(t):
    m, s = divmod(round(max(0.0, t) * 10) / 10, 60)
    return f"{int(m)}:{s:04.1f}"


def counted(text, score, voice=LEAD):
    """bar_places, once it's certain that the bars counted on the page are the bars counted in time."""
    places, full = bar_places(text, voice), len(score["bars"].get(voice, [0.0])) - 1
    if len(places) != full:
        raise ValueError(f"the {voice} part has {len(places)} bars on the page and {full} in time, so its bars can't be numbered")
    return places


def list_bars(text, voice=LEAD):
    """Every bar of one voice on a line of its own: its number, where it begins, its section, and what is written there."""
    score, lines, out, last = parse(text), text.split("\n"), [], None
    starts, parts = score["bars"].get(voice, [0.0]), spans(score)
    for n, li, a, b, k in counted(text, score, voice):
        if (li, a) == last:                                  # the other bars of a multi-bar rest
            continue
        last = (li, a)
        t = starts[n - 1]
        where = next((s["name"] for s in reversed(parts) if s["t0"] <= t), "")
        out.append(f"{f'{n}-{n + k - 1}' if k > 1 else n!s:>7}  {clock(t):>7}  {where:<10} {lines[li][a:b].strip()}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="as_sung score", allow_abbrev=False, description="What a planned score says: its key, tempo, chords and tune. It can't say what was sung.",
                                 epilog="It reads the part of ABC that YuE2 writes. Tuplets, repeats, an order of parts, modes and the rest are refused.")
    ap.add_argument("score", type=Path, help="an ABC file as YuE2 writes it")
    ap.add_argument("--voice", default=LEAD, help=f"the part to describe (default {LEAD}, YuE2's lead)")
    ap.add_argument("--bars", action="store_true", help="list that part bar by bar, numbered as `phrase` numbers them")
    ap.add_argument("--json", action="store_true", help="print every note, chord, section and bar line instead")
    ap.add_argument("--tones", type=Path, metavar="OUT.wav", help="write every part as plain tones to a new file, to hear the plan (chord names aren't played)")
    a = ap.parse_args(argv)
    try:
        text = a.score.read_text(encoding="utf-8-sig")
        s = parse(text)
        if a.voice not in s["bars"]:
            sys.exit(f"{a.score}: no part called {a.voice}. It has {', '.join(s['bars']) or 'no music'}.")
        rows = list_bars(text, a.voice) if a.bars else []
    except (OSError, ValueError) as e:
        sys.exit(f"{a.score}: {e}")
    if a.tones:
        from .phrase import everything, tones
        try:
            tones(everything(s), 0.0, s["end"], a.tones)
        except OSError as e:
            sys.exit(str(e))
        print(f"wrote {a.tones}", file=sys.stderr)
    if a.json:
        print(json.dumps(s, indent=1, ensure_ascii=False))
        return 0
    if a.bars:
        print("\n".join(rows))
        if s["unfinished"]:
            print("The score stops in the middle of a bar, which isn't listed. The plan may never have been finished.")
        return 0
    names = [c["name"] for c in s["chords"]]
    changes = "".join(f", {x['bpm']:g} from {clock(x['t'])}" for x in s["tempos"][1:])
    print(f"{s['key'] or 'no key given'}, {s['meter'] or 'no metre given'}, {s['bpm']:g} BPM{changes}, {clock(s['end'])} long")
    if s["unfinished"]:
        print("It stops in the middle of a bar. The plan may never have been finished.")
    print("sections: " + (", ".join(f"{x['name']} {clock(x['t'])}" for x in s["sections"]) or "none marked"))
    print("chords: " + (", ".join(dict.fromkeys(names)) if names else "none named") + (f" ({len(names)} changes)" if names else ""))
    sh = shape(s, a.voice)
    if sh:
        rest = f"; its longest rest is {sh['longest_rest_s']} s, from {clock(sh['longest_rest_at_s'])}" if sh["longest_rest_at_s"] is not None else ""
        print(f"{a.voice}: comes in at {clock(sh['first_note_s'])}, last note ends at {clock(sh['last_note_end_s'])}{rest}")
    print(describe(tune(s, a.voice)))
    print("This is the plan. Only the recording knows what was sung.")
    return 0
