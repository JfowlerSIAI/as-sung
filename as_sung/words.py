"""Line up the words on a sheet with the words a transcriber heard.

Both are sung in order, so one alignment that never runs backwards finds which heard word is which written one. The
match is loose, because sung words are misheard: one written word may have been heard as two ("sinkholes", "sink
holes"), or two as one. This only says what matched. What a mismatch means is for whoever listens.
"""
import re
import unicodedata
from functools import lru_cache

MATCH_FROM = 0.6           # how alike a heard word must be to count as a written one, 0 to 1
SKIP = -0.15               # the cost of leaving a word on either side without a partner
LINE_GAP_S = 5.0           # two heard words of one line further apart than this: one of them is a stray match
HELD_S = 2.5               # counting a heard word as at most this long, since a transcriber can stretch one over a break

# Scripts written without spaces between words. Splitting on spaces would call a whole line one word.
UNSPACED = re.compile("[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")


def norm(token):
    """A word as it is compared: small letters and digits, with no punctuation and no accents on Latin letters."""
    s = unicodedata.normalize("NFKD", token.casefold())
    s = "".join(c for c in s if not "\u0300" <= c <= "\u036f")
    return "".join(c for c in unicodedata.normalize("NFC", s) if c.isalnum() or unicodedata.category(c).startswith("M"))


def parts(token):
    """A word split at its hyphens and dashes, each part keeping its mark ("merry-go-round" is "merry-", "go-", "round"),
    since a transcriber may write the same sound joined or apart."""
    return [p for p in re.findall(r"[^\-\u2010-\u2015]+[\-\u2010-\u2015]*", token) if norm(p)]


def joined(tokens):
    return re.sub(r"([\-\u2010-\u2015]) (?=\S)", r"\1", " ".join(tokens)).strip()


def sung_lines(sheet):
    """(line number from 0, words) for every line that is sung: not blank, and not a [Section] tag."""
    out = []
    for n, line in enumerate(sheet.split("\n")):
        s = line.strip()
        if s and not (s.startswith("[") and s.endswith("]")):
            out.append((n, line.split()))
    return out


@lru_cache(maxsize=200_000)
def sim(a, b):
    """0..1 similarity of two normalised words (1 - edit distance / longer length)."""
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    if abs(len(a) - len(b)) > max(len(a), len(b)) / 2:
        return 0.0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return 1 - prev[-1] / max(len(a), len(b))


def _gain(s):
    """What a match is worth. A word heard as written counts double, or a long "do do do do" outbids the line after it."""
    return 2.0 if s == 1 else 2 * s - 1 if s >= MATCH_FROM else None


def align(lyric, heard):
    """One alignment, never running backwards, of written words to heard words. `lyric` and `heard` are lists of normalised
    words. Returns {lyric index: (first heard index, last heard index, share)}: share splits one heard
    word between two lyric words (0 = all of it, or the first/second half)."""
    L, H = len(lyric), len(heard)
    if L * H > 4_000_000:
        raise ValueError(f"{L} written words against {H} heard is more than one song; compare a song at a time")
    NEG = float("-inf")
    score = [[NEG] * (H + 1) for _ in range(L + 1)]
    back = [[None] * (H + 1) for _ in range(L + 1)]
    for i in range(L + 1):
        for j in range(H + 1):
            if i == 0 and j == 0:
                score[0][0] = 0.0
                continue
            best, how = NEG, None
            if i and score[i - 1][j] > NEG and score[i - 1][j] + SKIP > best:
                best, how = score[i - 1][j] + SKIP, "skip_l"
            if j and score[i][j - 1] > NEG and score[i][j - 1] + SKIP > best:
                best, how = score[i][j - 1] + SKIP, "skip_h"
            if i and j and lyric[i - 1]:
                g = _gain(sim(lyric[i - 1], heard[j - 1]))
                if g is not None and score[i - 1][j - 1] + g > best:
                    best, how = score[i - 1][j - 1] + g, "match"
                if j > 1:                                   # one lyric word heard as two ("my apple")
                    g = _gain(sim(lyric[i - 1], heard[j - 2] + heard[j - 1]))
                    if g is not None and score[i - 1][j - 2] + g + 0.2 > best:
                        best, how = score[i - 1][j - 2] + g + 0.2, "split"
                if i > 1 and lyric[i - 2]:                  # two lyric words heard as one ("sinkholes")
                    g = _gain(sim(lyric[i - 2] + lyric[i - 1], heard[j - 1]))
                    if g is not None and score[i - 2][j - 1] + g + 0.2 > best:
                        best, how = score[i - 2][j - 1] + g + 0.2, "merge"
            score[i][j], back[i][j] = best, how
    out, i, j = {}, L, H
    while i or j:
        how = back[i][j]
        if how == "match":
            out[i - 1] = (j - 1, j - 1, 0)
            i, j = i - 1, j - 1
        elif how == "split":
            out[i - 1] = (j - 2, j - 1, 0)
            i, j = i - 1, j - 2
        elif how == "merge":
            out[i - 2], out[i - 1] = (j - 1, j - 1, 1), (j - 1, j - 1, 2)
            i, j = i - 2, j - 1
        elif how == "skip_l":
            i -= 1
        else:
            j -= 1
    return out


def drop_strays(idx, times, after):
    """A sung line is sung in one go. When the heard words matched to one line (`idx`, looked up in `times`) fall in
    stretches more than LINE_GAP_S apart, one stretch is the line and the rest are strays: a word of it matched in the
    intro, or an echo in a break. Keep the stretch with the most words, on a tie the one nearest `after`, where the line
    before it ended. Forget the others."""
    runs = []
    for i in (i for i in idx if i in times):
        s, e = times[runs[-1][-1]] if runs else (0.0, 0.0)
        if runs and times[i][0] - min(e, s + HELD_S) <= LINE_GAP_S:
            runs[-1].append(i)
        else:
            runs.append([i])
    if len(runs) < 2:
        return
    best = max(runs, key=lambda r: (len(r), -abs(times[r[0]][0] - after)))
    for r in runs:
        if r is not best:
            for i in r:
                del times[i]
