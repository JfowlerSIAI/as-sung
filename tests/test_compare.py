"""The sheet beside the transcript, on invented words. No sound and no model."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from as_sung import compare as C
from as_sung import page
from as_sung.phrase import tones

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "piano"
SHEET = "[Verse]\nZe keeps the count in chalk\nnine thousand tins to seal\n\n[Chorus]\nstop the line at dawn"


def heard(*runs, duration=60):
    """A transcript from (start, "some words") runs, 0.4 s to a word."""
    words = [[t + 0.4 * k, t + 0.4 * k + 0.35, w, 0.9] for t, text in runs for k, w in enumerate(text.split())]
    return {"words": sorted(words), "duration": duration}


def differs(sheet, h):
    return [(p["where"], p["sheet"], p["heard"]) for p in C.compare(sheet, h)["places"]]


class Compare(unittest.TestCase):
    GOOD = ((10, "ze keeps the count in chalk"), (14, "nine thousand tins to seal"), (20, "stop the line at dawn"))

    def test_nothing_differs(self):
        res = C.compare(SHEET, heard(*self.GOOD))
        self.assertEqual((res["places"], res["agree"], res["sheet_words"]), ([], 16, 16))
        self.assertIn("isn't proof", C.told(res))

    def test_the_piano(self):
        got = differs((EXAMPLE / "lyrics.txt").read_text(), json.loads((EXAMPLE / "heard.json").read_text()))
        self.assertEqual(got, [("line 3", "not", ""), ("line 4", "movers", "mothers"), ("after line 7", "", "The bench can stay.")])

    def test_one_small_word_is_enough(self):
        for word in ("now", "can't"):                          # much like the written word, and the opposite of it
            sheet = "I will not go" if word == "now" else "I can go home"
            with self.subTest(word):
                self.assertEqual(len(differs(sheet, heard((3, sheet.replace("not", word).replace("can ", word + " "))))), 1)

    def test_a_dropped_word_is_played_between_its_neighbours(self):
        p = C.compare(SHEET, heard((10, "ze keeps the in chalk"), *self.GOOD[1:]))["places"]
        self.assertEqual([(x["sheet"], x["heard"], x["begin"], x["end"]) for x in p], [("count", "", 10.8, 11.55)])

    def test_the_first_and_the_last_word(self):
        p = C.compare(SHEET, heard((10, "keeps the count in chalk"), self.GOOD[1], (20, "stop the line at")))["places"]
        self.assertEqual([(x["sheet"], x["begin"], x["end"]) for x in p], [("Ze", 0.0, 10.35), ("dawn", 21.2, 60.0)])

    def test_a_skipped_line(self):
        self.assertEqual(differs(SHEET, heard(self.GOOD[0], self.GOOD[2])), [("line 3", "nine thousand tins to seal", "")])

    def test_words_nobody_wrote(self):
        self.assertEqual(differs(SHEET, heard((2, "oh oh"), *self.GOOD, (30, "one more time"))), [("before the first line", "", "oh oh"), ("after line 6", "", "one more time")])
        self.assertEqual(differs(SHEET, heard((10, "ze keeps the old count in chalk"), *self.GOOD[1:])), [("line 2", "", "old")])

    def test_a_stray_word_in_the_intro_is_not_the_line(self):
        got = differs(SHEET, heard((2, "ze"), (40.4, "keeps the count in chalk"), (44, "nine thousand tins to seal"), (50, "stop the line at dawn")))
        self.assertEqual(got, [("line 2", "Ze", "ze")])

    def test_a_skipped_line_after_a_long_doo_doo_doo(self):
        """Twelve times "do" is two choruses' worth of a loose match for "doo". The words that were sung as written decide."""
        sheet = "Doo-doo-doo, down the front stair\nDoo-doo-doo, the van stands wide\nFour of us and one long strap"
        res = C.compare(sheet, heard((0, " ".join(["do"] * 12) + " down the front stair"), (9, "Four of us and one long strap")))
        self.assertEqual([(p["sheet"], p["heard"][:5]) for p in res["places"]], [("Doo-doo-doo,", "do do"), ("Doo-doo-doo, the van stands wide", "")])

    def test_words_far_from_their_line_say_so(self):
        res = C.compare("I will go", heard((0, "I"), (9, "will go")))
        self.assertEqual([(p["sheet"], p["heard"], p["apart"]) for p in res["places"]], [("I", "I", True)])
        self.assertIn("far in time from the rest of its line", C.told(res))

    def test_two_halves_of_a_word_half_a_minute_apart(self):
        self.assertGreater(len(differs("I cannot stay", heard((1, "I can"), (35, "not stay")))), 0)

    def test_one_word_heard_as_three(self):
        res = C.compare("I go nonetheless", heard((0, "I go none the less")))
        self.assertEqual((res["places"], res["agree"]), ([], 3))
        self.assertEqual([p["apart"] for p in C.compare("I go nonetheless", heard((0, "I go"), (9, "none the less")))["places"]], [True])

    def test_a_place_never_runs_past_the_recording(self):
        res = C.compare("Hello dear", {"words": [[4, 4.5, "Hello"], [4.96, 5.0, "there"]], "duration": 5.0})
        self.assertEqual([(p["begin"], p["end"]) for p in res["places"]], [(4.9, 5.0)])

    def test_more_than_a_song(self):
        with self.assertRaises(ValueError):
            C.compare("a b " * 1500, {"words": [[0, 1, "a"]] * 3000, "duration": 1})

    def test_spelling_is_not_singing(self):
        sheet = "Don\u2019t close the sinkholes, Jos\u00e9! \u2014 nobody can not know"
        self.assertEqual(differs(sheet, heard((3, "dont close the sink holes Jose nobody cannot know"))), [])

    def test_hyphens(self):
        self.assertEqual(differs("The merry-go-round is sea-green", heard((3, "the merry go round is sea green"))), [])
        self.assertEqual(differs("The merry go round", heard((3, "the merry-go-round"))), [])
        self.assertEqual(differs("The merry-go-round is still", heard((3, "the is still"))), [("line 1", "merry-go-round", "")])

    def test_accents_and_other_alphabets(self):
        self.assertEqual(differs("Coraz\u00f3n, ma\u00f1ana", heard((3, "coraz\u00f3n ma\u00f1ana"))), [])
        self.assertEqual(differs("\u041d\u0435 \u0433\u0430\u0441\u0438 \u0441\u0432\u0435\u0442", heard((3, "\u0433\u0430\u0441\u0438 \u0441\u0432\u0435\u0442"))), [("line 1", "\u041d\u0435", "")])

    def test_what_it_cannot_read_it_refuses(self):
        for sheet, h, says in (("\u660e\u304b\u308a\u3092\u6d88\u3055\u306a\u3044\u3067", heard((1, "a")), "no spaces between words"), ("[Verse]\n\n", heard((1, "a")), "no sung words"),
                               (SHEET, {"text": "hello"}, "isn't a transcript"), (SHEET, ["a"], "isn't a transcript"), (SHEET, {"words": [["a"]]}, "isn't a transcript")):
            with self.subTest(says), self.assertRaises(ValueError) as e:
                C.compare(sheet, h)
            self.assertIn(says, str(e.exception))

    def test_it_says_when_it_should_not_be_believed(self):
        self.assertIn("no words at all", C.told(C.compare(SHEET, heard())))
        self.assertIn("right sheet", C.told(C.compare(SHEET, heard((3, "some other song about a boat")))))


class Command(unittest.TestCase):
    def test_the_places_can_be_played(self):
        with tempfile.TemporaryDirectory() as d:
            wav, notes = Path(d) / "song.wav", Path(d) / "places.json"
            from as_sung.phrase import tones
            tones([(0, 44, 60)], 0, 44.5, wav)
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                C.main([str(EXAMPLE / "lyrics.txt"), str(EXAMPLE / "heard.json"), "--notes", str(notes), "--recording", str(wav)])
            doc, wrong, odd = page.read(notes)
            self.assertEqual((wrong, odd, len(doc["notes"])), ([], [], 3))
            self.assertNotIn(d, notes.read_text())                     # no path of yours in a file you might pass on
            self.assertEqual(doc["notes"][0]["sentence"], "The sheet has \u201cnot\u201d and the transcriber heard nothing there. *I will not come back for the piano*")

    def run_it(self, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            C.main([str(a) for a in args])
        return out.getvalue(), err.getvalue()

    def test_a_recording_that_is_not_there(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(SystemExit) as e:
            self.run_it(EXAMPLE / "lyrics.txt", EXAMPLE / "heard.json", "--notes", Path(d) / "n.json", "--recording", Path(d) / "gone.wav")
        self.assertIn("no such file", str(e.exception))

    def test_a_recording_in_a_folder_named_like_a_home(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            for i, rec in enumerate((t / "~" / "take.wav", t / "~mix.wav")):
                rec.parent.mkdir(exist_ok=True)
                tones([(0, 44, 60)], 0, 44, rec)
                self.run_it(EXAMPLE / "lyrics.txt", EXAMPLE / "heard.json", "--notes", t / f"n{i}.json", "--recording", rec)
                doc, wrong, _ = page.read(t / f"n{i}.json")
                self.assertEqual((wrong, doc["recordings"][0]["path"].resolve()), ([], rec.resolve()))

    def test_a_sheet_from_a_windows_editor(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            (t / "l.txt").write_bytes(b"\xef\xbb\xbf[Verse]\r\nHello\r\n")
            (t / "h.json").write_text(json.dumps(heard((0, "Hello"))))
            self.assertIn("1 words on the sheet, 1 heard. No place differs.", self.run_it(t / "l.txt", t / "h.json")[0])

    def test_no_places_no_notes_file_and_it_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            (t / "l.txt").write_text(SHEET)
            (t / "h.json").write_text(json.dumps(heard(*Compare.GOOD)))
            (t / "s.wav").write_bytes(b"x")
            self.assertIn("wasn't written", self.run_it(t / "l.txt", t / "h.json", "--notes", t / "n.json", "--recording", t / "s.wav")[1])
            self.assertFalse((t / "n.json").exists())


if __name__ == "__main__":
    unittest.main()
