"""The score reader, on scores written by hand."""
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from as_sung import score as A

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "piano" / "score.abc"
HEAD = "X:1\nT:\nM:4/4\nL:1/8\nQ:1/4=120\n"


class Reading(unittest.TestCase):
    def test_hand_written_scores(self):
        def check(name, got, want):
            with self.subTest(name):
                self.assertEqual(got, want)

        s = A.parse(HEAD + "K:D\nV: Vocal\n% verse\nV: Vocal\n\"D\"D2 F2 A2 d2-|d4 z4|\nV: Ins\nZ2|\n% chorus\nV: Vocal\n^G2 G2 =G2 c'2|Z|\n")
        v = A.lead(s)
        check("key signature sharpens F and C", [A.note_name(n["midi"]) for n in v][:4], ["D4", "F#4", "A4", "D5"])
        check("a tie across a bar line is one note", (v[3]["t"], v[3]["d"]), (1.5, 1.5))
        check("an accidental holds to the end of its bar; = cancels it", [A.note_name(n["midi"]) for n in v][4:7], ["G#4", "G#4", "G4"])
        check("an apostrophe raises an octave", A.note_name(v[7]["midi"]), "C#6")
        check("multi-bar rests and both voices keep one clock", s["end"], 8.0)
        check("sections start where the comment stands", [(x["name"], x["t"]) for x in s["sections"]], [("verse", 0.0), ("chorus", 4.0)])
        s = A.parse(HEAD + "K:D#m\nV: Vocal\nV: Vocal\nD2 E2 F2 G2|A2 B2 c2 d2|\n")
        check("D-sharp minor has six sharps", [A.note_name(n["midi"]) for n in A.lead(s)], ["D#4", "F4", "F#4", "G#4", "A#4", "B4", "C#5", "D#5"])
        s = A.parse(HEAD + "K:C\nV: Vocal\nV: Vocal\nC4 D4|\nM:2/4\nV: Vocal\nE4|Z|\nM:4/4\nV: Vocal\nF8|\n")
        check("the metre can change mid-score", [n["t"] for n in A.lead(s)], [0.0, 1.0, 2.0, 4.0])
        s = A.parse("X:1\nM:4/4\nL:1/16\nQ:1/4=60\nK:C\nV: Vocal\nV: Vocal\nC,4 c/2c/2 z3|\n")
        check("commas lower an octave; halves of a unit", [(A.note_name(n["midi"]), n["d"]) for n in A.lead(s)], [("C3", 1.0), ("C5", 0.125), ("C5", 0.125)])
        try:
            A.parse(HEAD + "K:C\nV: Vocal\nV: Vocal\n(3CDE [CEG]2|\n")
            check("an unknown construct is refused", "parsed", "ValueError")
        except ValueError:
            check("an unknown construct is refused", "ValueError", "ValueError")
        s = A.parse(HEAD + "K:C\nV: Vocal\n% verse\nV: Vocal\nC2 D2 C2 D2|C2 D2 C2 D2|\n% chorus\nV: Vocal\nc2 d2 e2 d2|c2 d2 e2 d2|\n% chorus\nV: Vocal\nc2 d2 e2 d2|c2 d2 e2 f2|\n")
        t = A.tune(s)
        check("the chorus lift is the difference of the medians (D5 over C#4-and-a-half)", t["chorus_lift_st"], 13.0)
        check("choruses that open alike say so", t["choruses_open_alike"], 0.88)
        check("repeated figures are counted", t["repeat_share"] > 0.8, True)
        s = A.parse(HEAD + "K:C\nV: Vocal\n% intro\nV: Vocal\nZ2|\n% verse\nV: Vocal\nC4 D4|Z3|E8|Z|\n")
        check("the plan's shape: length, first note, last note's end, the longest rest and where it starts", A.shape(s),
              {"length_s": 16.0, "first_note_s": 4.0, "last_note_end_s": 14.0, "longest_rest_s": 6.0, "longest_rest_at_s": 6.0})
        check("a score with no vocal notes has no shape", A.shape(A.parse(HEAD + "K:C\nV: Vocal\nV: Vocal\nZ4|\n")), None)
        # The changes and their places: every quoted name with its bar, its beat and its second.
        s = A.parse(HEAD + "K:Dm\nV: Vocal\n% verse\nV: Vocal\n\"Dm\"D4 \"C\"E4|F8|Z2|\"Bb\"d8-|\"F/A\"d8|\nV: Ins\nZ6|\n")
        ch = [(c["name"], c["t"], c["bar"], c["beat"]) for c in s["chords"]]
        check("two names in one bar keep their beats", ch[:2], [("Dm", 0.0, 1, 0.0), ("C", 1.0, 1, 2.0)])
        check("a bar with no name gives no event, and a name after a Z counts the rest's bars", ch[2], ("Bb", 8.0, 5, 0.0))
        check("a tie carries the note across a change, and the change still has its own bar", (ch[3], [n["d"] for n in A.lead(s)][-1]), (("F/A", 10.0, 6, 0.0), 4.0))
        check("every name is in the voice and section it was written in", {(c["voice"], c["section"]) for c in s["chords"]}, {("Vocal", "verse")})
        check("the bar lines: where each bar starts, and last where the final bar ends", s["bars"], {"Vocal": [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0], "Ins": [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0]})
        check("the key and the metre as the headers write them", (s["key"], s["meter"]), ("Dm", "4/4"))
        check("what parse returned before is unchanged by a name", [(n["t"], n["d"], A.note_name(n["midi"])) for n in A.lead(s)],
              [(0.0, 1.0, "D4"), (1.0, 1.0, "E4"), (2.0, 2.0, "F4"), (8.0, 4.0, "D5")])
        s = A.parse(HEAD + "K:C\nV: Vocal\nV: Vocal\n\"C\"C4 D4|\nM:3/8\nV: Vocal\n\"G\"E3|z \"Am\"E2|\nM:4/4\nV: Vocal\n\"F\"F8|\n")
        check("a change of metre keeps bar and beat right", [(c["name"], c["t"], c["bar"], c["beat"]) for c in s["chords"]],
              [("C", 0.0, 1, 0.0), ("G", 2.0, 2, 0.0), ("Am", 3.0, 3, 0.5), ("F", 3.5, 4, 0.0)])     # a 3/8 bar is 0.75 s here
        check("the first metre is the one kept as written", s["meter"], "4/4")
        try:
            A.parse(HEAD + "K:C\nV: Vocal\nV: Vocal\n\"C\"C8|\"G\"D8|\"Am\nV: Ins\nZ2|\n")
            check("a name the line ends inside is refused", "parsed", "ValueError")
        except ValueError:
            check("a name the line ends inside is refused", "ValueError", "ValueError")
        check("a chord name as the triad on its root", [A.triad(x) for x in ("Dm", "D", "F#m7", "Bbmaj7", "Am7/G", "Csus4", "Bdim", "Em7b5", "G/B", "x")],
              [(2, True), (2, False), (6, True), (10, False), (9, True), (0, False), (11, True), (4, True), (7, False), None])
        check("a key's home note", [A.tonic(x) for x in ("Dm", "D#m", "Bb", "C", None)], [(2, True), (3, True), (10, False), (0, False), None])

    def refused(self, text, says):
        with self.assertRaises(ValueError) as e:
            A.parse(text)
        self.assertIn(says, str(e.exception))

    def test_keys(self):
        for written, home in (("D", "D"), ("Dm", "Dm"), ("D major", "D"), ("Dmaj", "D"), ("D minor", "Dm"), ("Bbmin", "Bbm"), ("D clef=treble", "D")):
            with self.subTest(written):
                self.assertEqual(A.parse(HEAD + f"K:{written}\nV: Vocal\nF8|\n")["key"], home)
        self.assertEqual(A.parse(HEAD + "K:D major\nV: Vocal\nF8|\n")["notes"][0]["midi"], 66)       # F sharp
        for written in ("D dorian", "Dmix", "HP", "none", ""):
            with self.subTest(written):
                self.refused(HEAD + f"K:{written}\nV: Vocal\nF8|\n", "key not understood")

    def test_headers_it_does_not_know_are_refused(self):
        self.refused("X:1\nQ:120\nK:C\nC8|\n", "tempo not understood")
        self.refused("X:1\nQ:1/4=0\nK:C\nC8|\n", "tempo not understood")
        self.refused("X:1\nM:none\nK:C\nC8|\n", "metre not understood")
        self.refused("X:1\nL:auto\nK:C\nC8|\n", "note length not understood")

    def test_what_could_move_a_note_is_refused(self):
        for head, music in (("K:C ^F", "C8|"), ("K:C octave=1", "C8|"), ("K:C\nV: Vocal octave=1", "C8|"), ("K:C\nV: Vocal clef=treble-8", "C8|"),
                            ("K:C\n%%MIDI transpose 2", "C8|"), ("K:C", "C/0|"), ("K:C", "C0|"), ("K:C", "Z0|"), ("K:C", "Z10000000|"), ("K:C\nL:1/0", "C|"), ("K:C\nM:0/4", "C|")):
            with self.subTest(head + " " + music), self.assertRaises(ValueError):
                A.parse(HEAD + head + "\n" + music + "\n")
        self.assertEqual(len(A.parse(HEAD + 'K:C clef=treble\nV: Vocal clef=treble name="Vocal Melody" snm="Vocal"\nC8|\n')["notes"]), 1)

    def test_a_refusal_shows_the_place(self):
        self.refused(HEAD + "K:C\nV: Vocal\n" + "C2D2E2F2|" * 9 + "C2 (3DEF G2|\n", "'(' at 'C2D2E2F2|C2 (3DEF G2|'")

    def test_every_line_of_music_ends_with_a_bar_line(self):
        self.refused(HEAD + "K:C\nV: Vocal\nC8|\nZ2\nD8|\n", "has to end with a bar line")
        self.refused(HEAD + "K:C\nV: Vocal\nC4\nD4|\n", "has to end with a bar line")
        self.refused(HEAD + "K:C\nV: Vocal\nC4Z|\n", "stand alone")
        self.refused(HEAD + 'K:C\nV: Vocal\nC8"G"|D8|\n', "no note or rest after it")
        s = A.parse(HEAD + "K:C\nV: Vocal\nC8|D8\n")
        self.assertEqual((s["unfinished"], len(s["notes"]), len(A.list_bars(HEAD + "K:C\nV: Vocal\nC8|D8\n"))), (True, 2, 1))

    def test_a_tie_carries_its_accidental_over_the_bar_line(self):
        s = A.parse(HEAD + "K:C\nV: Vocal\n^F8-|F4F4|\n")
        self.assertEqual([(n["midi"], n["d"]) for n in s["notes"]], [(66, 3.0), (65, 1.0)])

    def test_a_note_on_the_line_between_two_sections(self):
        t = A.tune(A.parse("X:1\nM:4/4\nL:1/8\nQ:1/4=110\nK:C\n% verse\nC8|\n% chorus\nc8|\n"))
        self.assertEqual((t["by_kind"]["verse"]["notes"], t["by_kind"]["verse"]["rest_share"], t["chorus_lift_st"]), (1, 0, 12))
        t = A.tune(A.parse(HEAD + "K:C\n% verse\nC8-|\n% chorus\nC4D4|\n"))            # held over from one into the other
        self.assertEqual([t["by_kind"][k]["rest_share"] for k in ("verse", "chorus")], [0, 0])

    def test_a_tempo_that_changes(self):
        s = A.parse(HEAD + "K:C\nC8|\nQ:1/4=60\nC8|\n")
        self.assertEqual((s["bpm"], [(x["t"], x["bpm"]) for x in s["tempos"]], s["end"]), (120, [(0, 120), (2, 60)], 6))

    def test_a_metre_that_changes_leaves_the_lengths_alone(self):
        self.assertEqual([n["d"] for n in A.parse("X:1\nM:4/4\nQ:1/4=120\nK:C\nC4|\nM:2/4\nC4|\n")["notes"]], [1, 1])

    def test_a_note_and_a_repeat_sign_are_not_a_header(self):
        self.refused(HEAD + "K:C\nV: Vocal\nG:|\n", "not understood")

    def test_what_the_metre_says_when_nobody_gives_a_length(self):
        for metre, first in (("C", 0.25), ("C|", 0.25), ("2/4", 0.125), ("3/4", 0.25)):
            with self.subTest(metre):
                self.assertEqual(A.parse(f"X:1\nM:{metre}\nQ:1/4=120\nK:C\nV: Vocal\nC\n")["notes"][0]["d"], first)

    def test_a_typesetters_line_is_no_section(self):
        self.assertEqual(A.parse(HEAD + "%%score Vocal\nK:C\nV: Vocal\n% verse\nC8|\n")["sections"], [{"t": 0.0, "name": "verse"}])

    def test_bars_as_text_and_as_time_agree(self):
        for text in (EXAMPLE.read_text(), HEAD + "K:C\nV: Vocal\n|C8|D8|\n|E8|Z3|\n"):
            s = A.parse(text)
            for v in s["bars"]:
                self.assertEqual(len(A.bar_places(text, v)), len(s["bars"][v]) - 1)

    def test_each_bar_is_listed_in_its_own_section(self):
        rows = [r.split() for r in A.list_bars(EXAMPLE.read_text())]
        self.assertEqual([r[2] for r in rows], ["intro"] * 2 + ["verse"] * 7 + ["chorus"] * 6 + ["outro"] * 2)
        self.assertEqual(rows[13][:2], ["14", "0:33.9"])


class Command(unittest.TestCase):
    def run_it(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            A.main([str(a) for a in args])
        return out.getvalue()

    def test_it_says_the_plan_is_a_plan(self):
        self.assertIn("Only the recording knows what was sung", self.run_it(EXAMPLE))

    def test_tones(self):
        with tempfile.TemporaryDirectory() as d:
            self.run_it(EXAMPLE, "--tones", Path(d) / "t.wav")
            self.assertGreater((Path(d) / "t.wav").stat().st_size, 44 * 22050 * 2)

    def test_it_writes_over_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "song.abc"
            f.write_bytes(EXAMPLE.read_bytes())
            (Path(d) / "link.wav").symlink_to(Path(d) / "nowhere")
            for out in (f, Path(d) / "link.wav"):
                with self.assertRaises(SystemExit) as e:
                    self.run_it(f, "--tones", out)
                self.assertIn("already there", str(e.exception))
            self.assertEqual(f.read_bytes(), EXAMPLE.read_bytes())

    def test_a_part_that_is_not_there(self):
        with self.assertRaises(SystemExit) as e:
            self.run_it(EXAMPLE, "--voice", "Tuba")
        self.assertIn("It has Vocal, Ins", str(e.exception))

    def test_lines_that_would_change_the_music_are_not_passed_over(self):
        for line in ("P:ABAB", "I:MIDI transpose 2", "U:T=!trill!", "m:~n2=o/n/m/n"):
            with self.subTest(line), self.assertRaisesRegex(ValueError, "not understood"):
                A.parse(f"X:1\n{line}\nK:C\nC8|\n")
        self.assertEqual(len(A.parse("X:1\nT:A title\nC:Ana\nK:C\nC8|\nw:la\n")["notes"]), 1)

    def test_a_first_tempo_that_comes_late(self):
        sc = A.parse("X:1\nK:C\nC8|\nQ:1/4=60\nE8|\n")
        self.assertEqual((sc["bpm"], [t["bpm"] for t in sc["tempos"]], sc["end"]), (120.0, [120.0, 60.0], 6.0))


if __name__ == "__main__":
    unittest.main()
