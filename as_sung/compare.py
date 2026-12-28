"""Set the sheet beside what a transcriber heard, and list the places where they differ.

A place is somewhere to listen. It isn't a fault: the transcriber mishears sung words, and often it's the one that is
wrong. It can also be silent about a real change, when it writes down the word it expected. So this can send your ear to
a line, and it can't clear a recording.
"""
import argparse
import json
import os
import sys
from pathlib import Path

from .files import free, write_new
from .score import clock
from .words import HELD_S, LINE_GAP_S, UNSPACED, align, drop_strays, joined, norm, parts, sung_lines


def compare(sheet, heard):
    """The places that differ, in order: [{"begin", "end", "sheet", "heard", "where", "text"}]. `where` counts
    the sheet's lines from 1. Capitals, punctuation, apostrophes and accents are not compared, nor is where one word ends and the
    next begins: "now here" and "nowhere" agree. `apart` marks a place where the right words were heard, too far from the
    rest of their line to belong to it."""
    lines = sung_lines(sheet)
    if UNSPACED.search(" ".join(t for _, toks in lines for t in toks)):
        raise ValueError("this sheet is in a script that puts no spaces between words, and this compares words split at spaces")
    flat = [(n, p, norm(p)) for n, toks in lines for tok in toks for p in parts(tok)]
    if not flat:
        raise ValueError("there are no sung words on this sheet")
    try:
        words = []
        for w in heard["words"]:
            ps, t0, t1 = parts(str(w[2])), float(w[0]), float(w[1])
            words += [(t0 + (t1 - t0) * k / len(ps), t0 + (t1 - t0) * (k + 1) / len(ps), p) for k, p in enumerate(ps)]
        duration = float(heard.get("duration") or (words[-1][1] if words else 0.0))
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        raise ValueError("this isn't a transcript as `hear` writes it") from None
    got = align([f[2] for f in flat], [norm(w[2]) for w in words])
    got = {i: g for i, g in got.items() if g[0] == g[1] or words[g[1]][0] - words[g[0]][1] <= LINE_GAP_S / 2}      # not one word in two halves far apart
    times = {i: (words[a][0], words[b][1]) for i, (a, b, _) in got.items()}
    after = 0.0
    for n, _ in lines:
        idx = [i for i, f in enumerate(flat) if f[0] == n]
        drop_strays(idx, times, after)
        after = max([times[i][1] for i in idx if i in times], default=after)
    got = {i: g for i, g in got.items() if i in times}
    # Two written words heard as one are one agreement; if one half was dropped as a stray, so is the other.
    pairs = {}
    for i, (a, b, share) in got.items():
        pairs.setdefault((a, b), []).append(i)
    agree = []                                                  # [(first sheet word, last, first heard word, last)]
    for (a, b), idx in sorted(pairs.items()):
        idx.sort()
        if "".join(flat[i][2] for i in idx) == "".join(norm(w[2]) for w in words[a:b + 1]):
            agree.append((idx[0], idx[-1], a, b))               # anything looser is a place to listen: "can" and "can't" are much alike
    places, spaced = [], 0
    edges = [(-1, -1, -1, -1), *agree, (len(flat), len(flat), len(words), len(words))]
    for before, nxt in zip(edges, edges[1:]):
        missing, extra = list(range(before[1] + 1, nxt[0])), list(range(before[3] + 1, nxt[2]))
        if not missing and not extra:
            continue
        # Without its own words a place runs from the agreeing word before it to the one after, so both are heard.
        begin = words[extra[0]][0] if extra else words[before[2]][0] if before[3] >= 0 else 0.0
        end = words[extra[-1]][1] if extra else words[nxt[3]][1] if nxt[2] < len(words) else duration
        end = min(max(end, begin + 0.1), max(duration, words[-1][1] if words else 0.0))
        begin = max(0.0, min(begin, end - 0.1))
        ns = sorted({flat[i][0] for i in missing})
        if not ns and before[1] >= 0 and nxt[0] < len(flat) and flat[before[1]][0] == flat[nxt[0]][0]:
            ns = [flat[nxt[0]][0]]                              # added in the middle of a line
        last = flat[before[1]][0] + 1 if before[1] >= 0 else None
        where = (f"line {ns[0] + 1}" if len(ns) == 1 else f"lines {ns[0] + 1} to {ns[-1] + 1}") if ns else f"after line {last}" if last else "before the first line"
        same = bool(missing and extra) and "".join(flat[i][2] for i in missing) == "".join(norm(words[j][2]) for j in extra)
        if same:                                                # the same letters: only the spaces between them differ, unless the time between them is long
            gap = lambda a, b: words[b][0] - min(words[a][1], words[a][0] + HELD_S)
            line_before = before[1] >= 0 and flat[before[1]][0] == flat[missing[0]][0]
            line_after = nxt[0] < len(flat) and flat[nxt[0]][0] == flat[missing[-1]][0]
            if all(gap(j, j + 1) <= LINE_GAP_S / 2 for j in extra[:-1]) and (not line_before or gap(before[3], extra[0]) <= LINE_GAP_S) \
                    and (not line_after or gap(extra[-1], nxt[2]) <= LINE_GAP_S):
                spaced += len(missing)
                continue
        places.append({"begin": round(begin, 2), "end": round(end, 2),
                       "sheet": joined(flat[i][1] for i in missing), "heard": joined(words[j][2] for j in extra),
                       "where": where, "text": " / ".join(sheet.split("\n")[n].strip() for n in ns), "apart": same})
    agreed = sum(j - i + 1 for i, j, _, _ in agree) + spaced
    return {"sheet_words": len(flat), "heard_words": len(words), "agree": agreed, "duration": duration, "places": places}


def warnings(res):
    out = []
    if not res["heard_words"]:
        out.append("The transcriber wrote down no words at all. Check the recording and the language before you read anything into this.")
    elif res["agree"] < res["sheet_words"] / 2:
        out.append(f"Only {res['agree']} of the {res['sheet_words']} words on the sheet were heard as written. Is it the right sheet, and the right language? "
                   "If it is, have someone listen to the whole song.")
    return out


def told(res):
    """The report, in words."""
    k = len(res["places"])
    out = [f"{res['sheet_words']} words on the sheet, {res['heard_words']} heard. " + (f"{k} place{'s differ' if k > 1 else ' differs'}." if k else "No place differs.")]
    out += warnings(res)
    for p in res["places"]:
        out.append(f"\n{clock(p['begin'])}  {p['where']}" + (f": {p['text']}" if p["text"] else ""))
        if p["apart"]:
            out.append(f"        \u201c{p['heard']}\u201d was heard, far in time from the rest of its line")
            continue
        out.append(f"        sheet: {p['sheet'] or '(nothing)'}\n        heard: {p['heard'] or '(nothing)'}")
    out.append("\nEach place is somewhere to listen. The transcriber may be the one that's wrong." if k else
               "\nThat isn't proof: a transcriber can write down the word it expected.")
    return "\n".join(out)


def as_notes(res, recording, title="Places to listen"):
    """The same places as a notes file for `page`, where each one can be played."""
    def say(p):
        clean = lambda s: s.replace("*", "").strip(" .,;:")
        s, h, text = clean(p["sheet"]), clean(p["heard"]), clean(p["text"])
        if not p["heard"]:
            return f"The sheet has \u201c{s}\u201d and the transcriber heard nothing there." + (f" *{text}*" if text else "")
        if not p["sheet"]:
            return f"The transcriber heard \u201c{h}\u201d, which isn't on the sheet." + (f" *{text}*" if text else "")
        if p["apart"]:
            return f"The transcriber heard \u201c{h}\u201d here, far from the rest of its line." + (f" *{text}*" if text else "")
        return f"The sheet has \u201c{s}\u201d and the transcriber heard \u201c{h}\u201d." + (f" *{text}*" if text else "")
    return {"title": title, "preface": "Here the sheet and a transcriber disagree. The transcriber may be the one that's wrong. What do you hear?",
            "notes": [{"recording": str(recording), "begin": p["begin"], "end": p["end"], "sentence": say(p)} for p in res["places"]]}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="as_sung compare", allow_abbrev=False, description="List the places where the sheet and a transcript differ: words not heard, heard "
                                 "differently, or heard and not on the sheet.",
                                 epilog="Capitals, punctuation, apostrophes and accents are not compared, nor is where one word ends and the next "
                                 "begins. One song at a time, and no sheet in a script that puts no spaces between words. An empty list proves "
                                 "nothing: a transcriber can write down the word it expected.")
    ap.add_argument("sheet", type=Path, help="the lyrics as text, a line to a line; [Section] tags are skipped")
    ap.add_argument("heard", type=Path, help="the JSON that `hear` wrote")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--notes", type=Path, metavar="NOTES.json", help="also write the places to a new notes file for `page`, to play each one")
    ap.add_argument("--recording", type=Path, help="with --notes: the recording that was transcribed")
    a = ap.parse_args(argv)
    if bool(a.notes) != bool(a.recording):
        ap.error("--notes and --recording go together")
    if a.recording and not a.recording.is_file():
        sys.exit(f"{a.recording}: no such file")
    try:
        if a.notes:
            free(a.notes)
        res = compare(a.sheet.read_text(encoding="utf-8-sig"), json.loads(a.heard.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError) as e:
        sys.exit(str(e))
    print(json.dumps(res, indent=1, ensure_ascii=False) if a.json else told(res))
    if a.notes and not res["places"]:
        print(f"\n{a.notes} wasn't written, because there is no place to put in it.", file=sys.stderr)
    elif a.notes:
        try:                                                   # the path from the notes file's folder, which says less about whose machine this is
            sound = Path(os.path.relpath(a.recording.resolve(), a.notes.resolve().parent)).as_posix()
            sound = "./" + sound if sound.startswith("~") else sound        # or it would mean somebody's home folder
            write_new(a.notes, json.dumps(as_notes(res, sound), indent=1, ensure_ascii=False) + "\n")
        except (OSError, ValueError) as e:
            sys.exit(str(e))
        print(f"\nTo hear them: python3 -m as_sung page {a.notes}", file=sys.stderr)
    return 0
