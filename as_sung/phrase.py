"""Change one phrase of a planned score, and check that nothing else in the score moved.

YuE2 will sing a score you give it. So you can take the plan of a song you like, rewrite a few bars of its tune, and
hand the plan back. This does the middle part: it lays your bars into the file and refuses them when

- a bar has changed its length, so the voice and the band would come apart,
- a note, chord name or section outside the place has changed (a tie that reaches out of it will do that),
- the last chord of the place would now carry on past it, because the next bar names none,
- the new bars use notation that the reader doesn't know, or
- nothing was changed at all.

A tie joins two notes only when they are the same note. YuE2 itself often writes one between two different notes, and it's
let through here and joins nothing. The tones are the voice alone, so they can't tell you about a changed chord.

It writes over nothing. The promise is about the score. A singing model given a changed score makes
a new performance, and that can differ anywhere.
"""
import argparse
import json
import math
import io
import re
import struct
import sys
import wave
from pathlib import Path

from .files import free, write_new
from .score import BAR, LEAD, SUNG_OCTAVE, clock, counted, lead, note_name, parse

SR = 22050


def lay(text, first, last, new, voice=LEAD):
    """The score with bars first..last of a voice replaced by `new`. The bars must stand on one line as plain bars (not
    inside a multi-bar rest), and `new` must be as many bars."""
    places = {p[0]: p for p in counted(text, parse(text), voice)}
    if first not in places or last not in places or last < first:
        raise ValueError(f"the {voice} part has bars 1 to {max(places, default=0)}; asked for {first} to {last}")
    span = [places[b] for b in range(first, last + 1)]
    if any(p[4] != 1 for p in span):
        raise ValueError("a bar in the place is part of a multi-bar rest; write the rest out first")
    if len({p[1] for p in span}) != 1:
        raise ValueError("the place runs over more than one line of the file; rewrite one line at a time")
    new = new.strip()
    if "\n" in new:
        raise ValueError("write the new bars on one line")
    got = [m.group(0) for m in BAR.finditer(new)]
    if "".join(got) != new or len(got) != last - first + 1:
        raise ValueError(f"the place is {last - first + 1} bars; the rewrite is {len(got)} (each bar ends with its bar line)")
    lines = text.split("\n")
    li = span[0][1]
    lines[li] = lines[li][:span[0][2]] + new + lines[li][span[-1][3]:]
    return "\n".join(lines)


def key_note(n):
    return (n["voice"], round(n["t"], 3), round(n["d"], 3), n["midi"])


def weigh(old_text, new_text, first, last, voice=LEAD):
    """What a rewrite changed, and whether it passes: {"ok", "why": [...], ...}. A bad rewrite doesn't raise; a score
    that won't parse is one of the reasons."""
    res = {"ok": False, "why": []}
    old = parse(old_text)
    try:
        new = parse(new_text)
    except ValueError as e:
        res["why"].append(f"the rewritten score does not parse: {e}")
        return res
    ob, nb = old["bars"], new["bars"]
    res["bars"] = {v: len(b) - 1 for v, b in nb.items()}
    res["seconds"] = {v: b[-1] for v, b in nb.items()}
    if {v: [round(x, 3) for x in b] for v, b in ob.items()} != {v: [round(x, 3) for x in b] for v, b in nb.items()}:
        res["why"].append("a bar changed its length, so the parts no longer come out together: "
                          + ", ".join(f"{v} {len(ob[v]) - 1} bars {ob[v][-1]:.3f} s -> {len(nb.get(v, [0])) - 1} bars {nb.get(v, [0])[-1]:.3f} s" for v in ob))
        return res                                            # everything after a longer bar has moved, and saying so helps nobody
    t0, t1 = ob[voice][first - 1], ob[voice][last]
    res["place"] = {"voice": voice, "bars": [first, last], "t": [round(t0, 3), round(t1, 3)]}
    inside = lambda n: n["voice"] == voice and t0 <= n["t"] < t1       # the same clock, rounded the same way, on both sides
    out_old = sorted(key_note(n) for n in old["notes"] if not inside(n))
    out_new = sorted(key_note(n) for n in new["notes"] if not inside(n))
    # a note that begins in the place and is tied out of it sounds in the next bar too, and there it must be what it was
    tails = lambda sc: sorted((round(n["t"] + n["d"], 2), n["midi"]) for n in sc["notes"] if inside(n) and n["t"] + n["d"] > t1 + 1e-3)
    if out_old == out_new and tails(old) != tails(new):
        res["why"].append("a note tied out of the place is another note now, and so the bar after the place has changed; end the place on the note it had, or take in the next bar")
    if out_old != out_new:
        moved = sorted(set(out_old) ^ set(out_new), key=lambda n: (n[1], n[0]))[:3]
        res["why"].append("notes outside the place changed (a tie that reaches in or out of it does this): "
                          + ", ".join(f"{note_name(m)} at {clock(t)} in {v}" for v, t, _, m in moved))
    ch = lambda sc: [(c["voice"], c["name"], c["t"]) for c in sc["chords"]]
    in_place = lambda c: c[0] == voice and t0 <= c[2] < t1
    if [c for c in ch(old) if not in_place(c)] != [c for c in ch(new) if not in_place(c)]:
        res["why"].append("a chord name outside the place changed or moved")
    res["chords_in_place"] = {"was": [c[1:] for c in ch(old) if in_place(c)], "now": [c[1:] for c in ch(new) if in_place(c)]}
    res["chords_in_place"]["same"] = res["chords_in_place"]["was"] == res["chords_in_place"]["now"]
    holds = lambda sc: next((c[1] for c in reversed(ch(sc)) if c[0] == voice and c[2] < t1), None)       # the chord the place ends on
    if old["ends"][voice] > t1 + 1e-3 and holds(old) != holds(new) and not any(c[0] == voice and c[2] == t1 for c in ch(new)):
        res["why"].append(f"the last chord of the place would carry on past it ({holds(old)} became {holds(new)}), because bar {last + 1} "
                          "names no chord as it begins; take in the bars up to the next chord name, or end on the old chord")
    if old["sections"] != new["sections"]:
        res["why"].append("a section moved")
    if (old["key"], old["meter"], old["tempos"]) != (new["key"], new["meter"], new["tempos"]):
        res["why"].append("the key, metre or tempo changed")
    was = [n for n in old["notes"] if inside(n)]
    now = [n for n in new["notes"] if inside(n)]
    at_old, at_new = {round(n["t"], 3): n for n in was}, {round(n["t"], 3): n for n in now}
    both = sorted(set(at_old) & set(at_new))
    res["was"] = [[round(n["t"], 3), round(n["d"], 3), n["midi"], note_name(n["midi"])] for n in was]
    res["now"] = [[round(n["t"], 3), round(n["d"], 3), n["midi"], note_name(n["midi"])] for n in now]
    res["changed"] = {"pitches": sum(at_old[t]["midi"] != at_new[t]["midi"] for t in both),
                      "lengths": sum(round(at_old[t]["d"], 3) != round(at_new[t]["d"], 3) for t in both),
                      "notes_gone": len(set(at_old) - set(at_new)), "notes_new": len(set(at_new) - set(at_old))}
    v_old, v_new = lead(old, voice), lead(new, voice)
    res["notes_in_voice"] = {"was": len(v_old), "now": len(v_new)}
    pitches = [n["midi"] for n in v_old]
    res["range"] = {"was": [note_name(min(pitches)), note_name(max(pitches))] if pitches else None,
                    "inside_it": all(min(pitches) <= n["midi"] <= max(pitches) for n in now) if pitches else True}
    if not any(res["changed"].values()) and res["chords_in_place"]["same"]:
        res["why"].append("the rewrite changes nothing")
    res["ok"] = not res["why"]
    return res


def everything(score):
    """Every part as notes to play: the lead an octave under the page, where YuE2's singer sings it, the rest as written."""
    return [(n["t"], n["d"], n["midi"] + (SUNG_OCTAVE if n["voice"] == LEAD else 0)) for n in score["notes"]]


def tones(notes, t0, t1, out):
    """Write the notes [(t, d, midi)] between t0 and t1 as plain tones in a new WAV file."""
    n = int((t1 - t0) * SR) + SR // 4
    y = [0.0] * n
    for t, d, midi in notes:
        if t + d <= t0 or t >= t1:
            continue
        f = 440.0 * 2 ** ((midi - 69) / 12)
        i0, i1 = max(0, int((t - t0) * SR)), min(n, int((t + d - t0) * SR))
        a, r = int(0.015 * SR), int(0.05 * SR)
        for i in range(i0, i1):
            k = i - i0
            env = min(1.0, k / a, (i1 - i) / r) * (0.3 + 0.7 * math.exp(-2.2 * k / SR))      # struck, then dying away
            x = 2 * math.pi * f * k / SR
            y[i] += 0.26 * env * (math.sin(x) + 0.3 * math.sin(2 * x) + 0.12 * math.sin(3 * x))
    made = io.BytesIO()
    with wave.open(made, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32000)) for v in y))
    write_new(Path(out), made.getvalue())


def span(text):
    """"9" or "9-10" as (9, 10)."""
    m = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", text)
    if not m:
        raise argparse.ArgumentTypeError(f"{text!r} is not a bar or a run of bars (9, or 9-10)")
    return int(m[1]), int(m[2] or m[1])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="as_sung phrase", allow_abbrev=False, description="Lay new bars into a planned score, and check that nothing else in it moved.")
    ap.add_argument("score", type=Path, help="the ABC file; it's never written over")
    ap.add_argument("--bars", required=True, type=span, metavar="9-10", help="the place, counted as `score --bars` counts it")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--new", help="the new bars, each ending with its bar line")
    g.add_argument("--new-file", type=Path, help="a text file holding the new bars")
    ap.add_argument("--out", required=True, type=Path, help="a folder for the new score, the check and both phrases as tones")
    ap.add_argument("--voice", default=LEAD)
    a = ap.parse_args(argv)
    first, last = a.bars
    made = [a.out / n for n in ("score.abc", "check.json", "phrase as it was.wav", "phrase rewritten.wav")]
    try:
        for f in made:
            free(f)
        old_text = a.score.read_text(encoding="utf-8-sig")
        parse(old_text)
        new_text = lay(old_text, first, last, a.new if a.new is not None else a.new_file.read_text(encoding="utf-8-sig"), a.voice)
    except (OSError, ValueError) as e:
        sys.exit(f"Refused: {e}")
    res = weigh(old_text, new_text, first, last, a.voice)
    if not res["ok"]:
        sys.exit("Refused:\n" + "\n".join("  " + w for w in res["why"]) + "\nNothing was written.")
    old, new = parse(old_text), parse(new_text)
    bars = old["bars"][a.voice]                               # a bar either side, so the phrase is heard in its place
    t0, t1 = bars[max(0, first - 2)], bars[min(len(bars) - 1, last + 1)]
    down = SUNG_OCTAVE if a.voice == LEAD else 0
    try:
        write_new(made[0], new_text)
        write_new(made[1], json.dumps(res, indent=1, ensure_ascii=False) + "\n")
        for path, s in ((made[2], old), (made[3], new)):
            tones([(n["t"], n["d"], n["midi"] + down) for n in lead(s, a.voice)], t0, t1, path)
    except OSError as e:
        sys.exit(str(e))
    c, chords, r = res["changed"], res["chords_in_place"], res["range"]
    print(f"Passed. {a.voice}, bars {first} to {last}, {clock(res['place']['t'][0])} to {clock(res['place']['t'][1])}")
    print(f"  was: {' '.join(n[3] for n in res['was']) or 'nothing'}")
    print(f"  now: {' '.join(n[3] for n in res['now']) or 'nothing'}")
    print(f"  {c['pitches']} pitches changed, {c['lengths']} lengths changed, {c['notes_new']} notes added, {c['notes_gone']} taken out")
    if not chords["same"]:
        print(f"  the chord names here changed: {' '.join(x[0] for x in chords['was'])} -> {' '.join(x[0] for x in chords['now'])}. The tones don't play chords")
    if not r["inside_it"]:
        print(f"  it goes outside the range of the rest of the part ({r['was'][0]} to {r['was'][1]})")
    print(f"  outside the place, no note, chord, section or bar line of the score moved\nIn {a.out}: " + ", ".join(p.name for p in made))
    return 0
