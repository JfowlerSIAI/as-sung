"""The phrase changer, on scores written by hand: what passes, and what is refused."""
import io
import json
import tempfile
import unittest
import wave
from contextlib import redirect_stdout
from pathlib import Path

from as_sung import phrase as R
from as_sung import score as S

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "piano"
HEAD = "X:1\nT:\nM:4/4\nL:1/8\nQ:1/4=120\nV: Vocal clef=treble\nV: Ins clef=treble\nK:C\n"
SCORE = HEAD + ('% verse\nV: Vocal\n"C"C2 D2 E2 F2|"G"G4 z4|Z2|\nV: Ins\nZ4|\n'
                '% chorus\nV: Vocal\n"F"c2 c2 d2 c2|"C"c4-c4|"G"B4 z2 G2|"C"c8|\nV: Ins\nC8|C8|G,8|C8|\n')


def refused(fn, *a):
    try:
        fn(*a)
        return "accepted"
    except ValueError as e:
        return str(e)[:28]


class Bench(unittest.TestCase):
    def test_what_passes_and_what_is_refused(self):
        def check(name, got, want):
            with self.subTest(name):
                self.assertEqual(got, want)

        places = S.bar_places(SCORE)
        check("bars are counted through the file, a Z2 as two", [p[0] for p in places], [1, 2, 3, 4, 5, 6, 7, 8])
        check("the two bars of a multi-bar rest share one piece of text", [p[4] for p in places], [1, 1, 2, 2, 1, 1, 1, 1])
        check("the other part is counted by itself", [p[0] for p in S.bar_places(SCORE, "Ins")], [1, 2, 3, 4, 5, 6, 7, 8])
        new = R.lay(SCORE, 5, 5, '"F"e2 e2 f2 e2|')
        check("one bar is replaced where it stands", [ln for ln in new.split("\n") if ln.startswith('"F"')], ['"F"e2 e2 f2 e2|"C"c4-c4|"G"B4 z2 G2|"C"c8|'])
        check("everything else in the file is as it was", [a == b for a, b in zip(SCORE.split("\n"), new.split("\n"))].count(False), 1)
        check("two bars for a place of one are refused", refused(R.lay, SCORE, 5, 5, '"F"e2 e2 f2 e2|"C"c8|'), "the place is 1 bars; the rew")
        check("a rewrite that does not end on its bar line is refused", refused(R.lay, SCORE, 5, 5, '"F"e2 e2 f2 e2'), "the place is 1 bars; the rew")
        check("a place inside a multi-bar rest is refused", refused(R.lay, SCORE, 3, 3, "C8|"), "a bar in the place is part o")
        check("a place over two lines is refused", refused(R.lay, SCORE, 2, 5, "C8|C8|C8|C8|"), "a bar in the place is part o")
        check("a bar that is not there is refused", refused(R.lay, SCORE, 9, 9, "C8|"), "the Vocal part has bars 1 to")

        w = R.weigh(SCORE, new, 5, 5)
        check("a change of pitch alone passes", (w["ok"], w["changed"]), (True, {"pitches": 4, "lengths": 0, "notes_gone": 0, "notes_new": 0}))
        check("the place is known in seconds", w["place"]["t"], [8.0, 10.0])
        check("both parts keep their bars and end together", (w["bars"], w["seconds"]), ({"Vocal": 8, "Ins": 8}, {"Vocal": 16.0, "Ins": 16.0}))
        check("the chords under the place are the same", w["chords_in_place"]["same"], True)
        w = R.weigh(SCORE, R.lay(SCORE, 5, 5, '"F"e2 e2 f2 e4|'), 5, 5)
        check("a bar that grew is refused: the parts no longer come out together", (w["ok"], w["why"][0][:22]), (False, "a bar changed its leng"))
        w = R.weigh(SCORE, R.lay(SCORE, 6, 6, '"C"c4-c2 d2|'), 6, 6)
        check("a new note in the place is counted", (w["ok"], w["changed"]["notes_new"]), (True, 1))
        w = R.weigh(SCORE, R.lay(SCORE, 5, 5, '"F"c2 c2 d2 c2-|'), 5, 5)
        check("a tie that reaches out of the place is refused: it changes a note outside", (w["ok"], w["why"][0][:24]), (False, "notes outside the place "))
        w = R.weigh(SCORE, R.lay(SCORE, 5, 5, '"Am"c2 c2 d2 c2|'), 5, 5)
        check("a new chord name in the place is a change, and is written down", (w["chords_in_place"]["same"], w["ok"]), (False, True))
        w = R.weigh(SCORE, R.lay(SCORE, 5, 5, '"F"(3cde c2 d2 c2|'), 5, 5)
        check("a rewrite the parser does not know is refused, not guessed at", (w["ok"], w["why"][0][:36]), (False, "the rewritten score does not parse: "))
        w = R.weigh(SCORE, R.lay(SCORE, 5, 5, '"F"c2 c2 d2 c2|'), 5, 5)
        check("a rewrite that changes nothing is refused", (w["ok"], w["why"]), (False, ["the rewrite changes nothing"]))

    def test_the_refusal_names_what_moved(self):
        w = R.weigh(SCORE, R.lay(SCORE, 5, 5, '"F"c2 c2 d2 c2-|'), 5, 5)
        self.assertIn("C5 at 0:10.0 in Vocal", w["why"][0])

    def test_a_part_that_had_no_notes(self):
        text = HEAD + "V: Vocal\nC8|D8|\nV: Ins\nz8|z8|\n"
        w = R.weigh(text, R.lay(text, 2, 2, "E8|", "Ins"), 2, 2, "Ins")
        self.assertEqual((w["ok"], w["changed"]["notes_new"], w["range"]["was"]), (True, 1, None))

    def test_a_chord_at_the_edge_of_the_place(self):
        """At 92 BPM a bar line falls between two thousandths of a second, and the chord on it must still be on its own side."""
        text = (EXAMPLE / "score.abc").read_text()
        for bar, new, ok in ((3, '"F"z2A2A2G2|', True), (10, '"Gm"d4d2c2|', True)):
            w = R.weigh(text, R.lay(text, bar, bar, new), bar, bar)
            self.assertEqual((w["ok"], len(w["chords_in_place"]["was"]), len(w["chords_in_place"]["now"])), (ok, 1, 1), w["why"])
        self.assertIn("no note or rest after it", R.weigh(text, R.lay(text, 2, 2, '"C"z8"Am"|'), 2, 2)["why"][0])

    def test_a_chord_that_would_carry_on_past_the_place(self):
        text = HEAD + 'V: Vocal\n"C"C8|D8|"F"E8|\n'
        w = R.weigh(text, R.lay(text, 1, 1, '"G"C8|'), 1, 1)
        self.assertIn("would carry on past it (C became G)", w["why"][0])
        self.assertTrue(R.weigh(text, R.lay(text, 1, 2, '"G"C8|D8|'), 1, 2)["ok"])
        self.assertTrue(R.weigh(text, R.lay(text, 1, 1, '"G"C4"C"D4|'), 1, 1)["ok"])

    def test_a_tie_between_two_notes_joins_nothing(self):
        text = HEAD + "V: Vocal\nC8|D8|\n"
        w = R.weigh(text, R.lay(text, 1, 1, "E8-|"), 1, 1)
        self.assertEqual((w["ok"], w["changed"]["pitches"]), (True, 1))

    def test_new_bars_stand_on_one_line(self):
        self.assertEqual(refused(R.lay, SCORE, 5, 6, "c8|\nc8|"), "write the new bars on one li")

    def test_bars_are_named(self):
        self.assertEqual([R.span("9"), R.span(" 9 - 10 ")], [(9, 9), (9, 10)])


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "new"

    def tearDown(self):
        self.tmp.cleanup()

    def run_it(self, bars, new, *more):
        out = io.StringIO()
        with redirect_stdout(out):
            R.main([str(EXAMPLE / "score.abc"), "--bars", bars, "--new", new, "--out", str(self.out), *more])
        return out.getvalue()

    def test_a_good_rewrite(self):
        before = (EXAMPLE / "score.abc").read_bytes()
        said = self.run_it("14-15", (EXAMPLE / "new-bars.txt").read_text())
        self.assertIn("3 pitches changed", said)
        self.assertEqual((EXAMPLE / "score.abc").read_bytes(), before)
        self.assertEqual(json.loads((self.out / "check.json").read_text())["place"]["bars"], [14, 15])
        with wave.open(str(self.out / "phrase rewritten.wav")) as f:                  # the bar before, the place, the bar after
            self.assertAlmostEqual(f.getnframes() / f.getframerate(), 4 * 4 * 60 / 92 + 0.25, places=2)
        new = S.parse((self.out / "score.abc").read_text())
        self.assertEqual([n["midi"] for n in S.lead(new)][-4:], [76, 74, 69, 62])

    def test_it_writes_over_nothing(self):
        self.run_it("15", '"Dm"F2E2D4|')
        with self.assertRaises(SystemExit) as e:
            self.run_it("15", '"Dm"F2G2D4|')
        self.assertIn("already there", str(e.exception))

    def test_a_refusal_writes_nothing(self):
        for bars, new, says in (("13", '"Bb"d4d2c4|', "a bar changed its length"), ("5", '"F"C2F2A2G2-|', "notes outside the place changed"),
                                ("15", '"Dm"A2G2(3DDD|', "does not parse"), ("99", "C8|", "asked for 99 to 99"), ("15", '"Dm"A2G2D4|', "changes nothing")):
            with self.subTest(says):
                with self.assertRaises(SystemExit) as e:
                    self.run_it(bars, new)
                self.assertIn(says, str(e.exception))
                self.assertFalse(self.out.exists())

    def test_what_reaches_out_of_the_place(self):
        head = "X:1\nM:4/4\nL:1/8\nQ:1/4=120\nK:C\nV: Vocal\n"
        for old, new, passes in (("^F8-|F4F4|", "F8-|", False), ("^F8-|F4F4|", "E4^F4-|", True), ("C8-|C8|", "D8|", False),
                                 ('"C"C8|D4', '"G"C8|', False), ('"C"C8|"F"D4', '"G"C8|', True), ('"C"C8|D8|"C"E8|', '"C"D8|', True)):
            with self.subTest((old, new)):
                text = head + old + "\n"
                self.assertEqual(R.weigh(text, R.lay(text, 1, 1, new), 1, 1)["ok"], passes)


if __name__ == "__main__":
    unittest.main()
