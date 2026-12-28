"""The page of sentences that can be played, on tones made here."""
import io
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import wave
from pathlib import Path

from as_sung import page as M


def tone(path, secs, hz, loud=(0.0, 0.0), rate=8000):
    """A quiet tone with one loud stretch, as a WAV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int((12000 if loud[0] <= i / rate < loud[1] else 1500) * math.sin(2 * math.pi * hz * i / rate)))
                               for i in range(int(secs * rate))))


def get(url, headers=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=20) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def write(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return path


def said(path):
    out = io.StringIO()
    ok = M.say(path, out)
    return ok, out.getvalue()


class Page(unittest.TestCase):
    def test_the_notes_file_and_the_server(self):
        def check(name, got, want=True):
            with self.subTest(name):
                self.assertEqual(got, want)

        with tempfile.TemporaryDirectory() as d:
            self.all_of_it(Path(d).resolve(), check)

    def all_of_it(self, tmp, check):
        have = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
        one, two, three = tmp / "a" / "one.wav", tmp / "b" / "two.wav", tmp / "c" / "three.wav"
        tone(one, 10, 440, loud=(4.0, 5.0))
        tone(two, 6, 330)
        tone(three, 8, 550)
        # for the first: a plan that begins two seconds into the recording, and (when ffmpeg is here) the voice alone
        (tmp / "a" / "plan.abc").write_text("X:1\nM:4/4\nL:1/8\nQ:1/4=120\nV: Vocal\nK:Dm\n% verse\nV: Vocal\n\"Dm\"D4E4|\"Bb\"D8|\n")
        (tmp / "b" / "broken.abc").write_text("X:1\nK:Dm\nV: Vocal\n(3DEF|\n")
        if have:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(one), str(tmp / "a" / "voice.flac")], check=True)

        # ---- times
        check("a time is seconds, or minutes:seconds, or hours too", [M.seconds(177.89), M.seconds("2:52.75"), M.seconds("1:02:03"), M.seconds("7")],
              [177.89, 172.75, 3723.0, 7.0])
        for bad in ("soon", "2:xx", "", None, True, "1:2:3:4"):
            try:
                M.seconds(bad)
                check(f"{bad!r} is not a time", "taken", "refused")
            except ValueError:
                check(f"{bad!r} is not a time", "refused", "refused")

        # ---- a good notes file
        good = write(tmp / "good.json", {
            "title": "Two places", "by": "Ana", "to": "Joe", "date": "2026-05-01", "notes": [
                {"recording": "a/one.wav", "name": "The First", "begin": 3.0, "end": 4.2, "sentence": "Here it *turns*.",
                 "marks": [{"at": 4.6, "words": "the cut"}], "score": "a/plan.abc", "score_starts": 2, **({"voice": "a/voice.flac"} if have else {}), "beside": [{"begin": 1.0, "end": 3.0, "words": "the time before"}]},
                {"recording": str(one), "begin": "0:06", "end": "0:07.5", "sentence": "And here again.", "marks": [{"at": 4.6, "words": "the cut"}]},
                {"recording": str(two), "begin": 1, "end": 2, "sentence": "A recording nobody named."},
                {"recording": str(three), "name": "The Third", "begin": 1, "end": 2, "sentence": "One with nothing beside it."}]})
        doc, wrong, odd = M.read(good)
        check("a good file has nothing wrong and nothing odd", (wrong, odd), ([], []))
        check("two sentences on one recording share it", [n["rec"] for n in doc["notes"]], [0, 0, 1, 2])
        check("a recording is called only what a note calls it", [r["name"] for r in doc["recordings"]], ["The First", None, "The Third"])
        check("a mark belongs to its recording, once", doc["recordings"][0]["marks"], [{"at": 4.6, "words": "the cut"}])
        check("a time may be written minutes:seconds", (doc["notes"][1]["begin"], doc["notes"][1]["end"]), (6.0, 7.5))
        check("what is set beside a sentence is kept with it", doc["notes"][0]["beside"], [{"begin": 1.0, "end": 3.0, "words": "the time before"}])
        check("the room is a second unless the file says otherwise", doc["room"], 1.0)
        check("check says so", said(good)[0], True)

        # ---- what is wrong is said, each thing by its note
        bad = write(tmp / "bad.json", {"title": "x", "room": 99, "sentance": "typo", "notes": [
            {"recording": str(tmp / "nowhere.wav"), "begin": 1, "end": 2, "sentence": "gone"},
            {"recording": str(one), "begin": 5, "end": 4, "sentence": "backwards"},
            {"recording": str(one), "begin": 8, "end": 12, "sentence": "past the end"},
            {"recording": str(one), "begin": 1, "end": 2, "sentence": "a mark past the end", "marks": [{"at": 11, "words": "late"}, {"at": 1}]},
            {"recording": str(one), "begin": 1, "end": 2, "sentence": "   "},
            {"recording": str(one), "begin": "soon", "end": 2, "sentence": "no time"},
            {"recording": str(one), "begin": 1, "end": 2, "sentence": "beside is late", "beside": [{"begin": 9, "end": 14, "words": "x"}], "colour": "red"},
            {"recording": __file__, "begin": 1, "end": 2, "sentence": "not a recording"},
            "not a note"]})
        doc, wrong, odd = M.read(bad)
        text = "\n".join(wrong)
        for want in ('"room" wants a number', "note 1: its recording is not on this machine", "note 2: its end (0:04.0) is not after its beginning (0:05.0)",
                     "note 3: its end (0:12.0) is past the recording's end (0:10.0)", "note 4, mark 1: 0:11.0 is past the recording's end",
                     "note 4, mark 2: it has no words", "note 5: has no sentence", "note 6: its beginning or end", "note 7, beside 1: its end (0:14.0) is past",
                     "note 8: its recording is a .py", "note 9: is not an object"):
            check(f"wrong: {want}", want in text, True)
        check("a word the file does not know is odd, not wrong", sorted(o.split(":")[0] for o in odd), ['"sentance" is not a word a notes file knows (it is ignored)', "note 7"])
        check("a sentence that is wrong keeps its words and loses its player", [(n["sentence"], n["rec"]) for n in doc["notes"]][:2], [("gone", None), ("backwards", None)])
        check("a sound one beside the broken ones still plays", doc["notes"][3]["rec"] is not None or doc["notes"][6]["rec"] is not None, True)
        check("check says no", said(bad)[0], False)
        for name, content in (("a file that is not JSON", "{nope"), ("a file with no notes list", '{"title": "x"}')):
            f = tmp / "broken.json"
            f.write_text(content)
            check(f"{name} is refused by check", said(f)[0], False)
        check("a file with an empty notes list is wrong", M.read(write(tmp / "empty.json", {"notes": []}))[1], ["there are no notes in it"])

        # ---- what the page is given
        page, _ = M.for_page(good)
        blob = json.dumps(page)
        check("no path, no folder and no file's name reaches the page", [s for s in (str(tmp), "one.wav", "two", "three.wav", ".wav", ".abc", "/home/") if s in blob], [])
        check("an unnamed recording has no name on the page", [r["name"] for r in page["recordings"]], ["The First", None, "The Third"])
        ids = [r["id"] for r in page["recordings"]]
        check("each recording is fetched by a name of its own that says nothing", (len(set(ids)), all(len(i) == 24 and int(i, 16) for i in ids)), (3, True))
        n0 = page["notes"][0]
        check("a place is drawn from its room before to a second past its end", (n0["near"]["a"], n0["near"]["b"]), (2.0, 5.2))
        check("the room never begins before the recording, nor the drawing after it", [(n["near"]["a"], n["near"]["b"]) for n in M.for_page(write(tmp / "edge.json", {
            "notes": [{"recording": str(two), "begin": 0.2, "end": 5.9, "sentence": "edge to edge"}]}))[0]["notes"]], [(0.0, 6.0)])
        check("the room can be changed for a file", M.for_page(write(tmp / "room.json", {"room": 0, "notes": [
            {"recording": str(two), "begin": 2, "end": 3, "sentence": "exactly"}]}))[0]["notes"][0]["near"]["a"], 2.0)
        check("a strip set beside a sentence comes with its own beginning", [(b["begin"], b["end"], b["a"], b["words"]) for b in n0["beside"]], [(1.0, 3.0, 0.0, "the time before")])
        check("a score gives its notes and chords on the recording's clock", page["recordings"][0]["score"],
              {"notes": [[2.0, 1.0, 62], [3.0, 1.0, 64], [4.0, 2.0, 62]], "chords": [[2.0, 4.0, "Dm"], [4.0, 6.0, "Bb"]]})
        check("a recording without one has none", [r["score"] for r in page["recordings"][1:]], [None, None])
        trimmings = write(tmp / "trimmings.json", {"notes": [{"recording": str(two), "begin": 1, "end": 2, "sentence": "Still plays.", "score": "b/broken.abc", "voice": "b/gone.wav"}]})
        doc, wrong, odd = M.read(trimmings)
        check("a score that can't be read and a voice that is gone stop nothing", (wrong, len(odd), doc["notes"][0]["rec"]), ([], 2, 0))
        check("and the page does without them", [(r["score"], r["of"]) for r in M.for_page(trimmings)[0]["recordings"]], [(None, "band")])
        if have:
            lv = page["recordings"][0]["level"]
            check("the whole recording's shape is there", len(lv), M.WHOLE_POINTS)
            mid, edge = lv[int(len(lv) * 0.45)], lv[int(len(lv) * 0.1)]
            check("its loud second is thicker than the rest", mid > 3 * max(edge, 1), True)
            check("the stretch under a sentence has its own shape", len(n0["near"]["level"]) >= 24 and max(n0["near"]["level"]) > 50, True)
            check("the voice alone is drawn where it was kept, the band where not", [r["of"] for r in page["recordings"]], ["voice", "band", "band"])
        else:
            print("(ffmpeg or ffprobe is not here: the shape and the voice were not tried)")

        # ---- the server
        httpd = M.server(good, 0)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        first = "/audio/" + ids[0]
        try:
            check("it listens on this machine only", httpd.server_address[0], "127.0.0.1")
            st, hd, body = get(base + "/")
            check("the page is served, and never from a cache", (st, hd.get("Cache-Control"), b"Places to listen" in body), (200, "no-store", True))
            st, hd, body = get(base + "/notes.json")
            check("the notes are served", (st, json.loads(body)["title"]), (200, "Two places"))
            raw = one.read_bytes()
            st, hd, body = get(base + first)
            check("a recording is served whole", (st, body == raw, hd.get("Accept-Ranges")), (200, True, "bytes"))
            st, hd, body = get(base + first, {"Range": "bytes=100-199"})
            check("a part of it, so the page can seek", (st, hd.get("Content-Range"), body == raw[100:200]), (206, f"bytes 100-199/{len(raw)}", True))
            st, hd, body = get(base + first, {"Range": "bytes=-50"})
            check("its last bytes", (st, body == raw[-50:]), (206, True))
            st, hd, body = get(base + first, {"Range": f"bytes={len(raw) - 10}-"})
            check("from a place to the end", (st, body == raw[-10:]), (206, True))
            check("a part past its end is refused", get(base + first, {"Range": f"bytes={len(raw) + 5}-"})[0], 416)
            for path in ("/audio/", "/audio/r0", "/audio/one.wav", "/audio/../good.json", first + "/../../good.json", "/audio/%2e%2e/good.json",
                         "/good.json", "/fonts/../page.py", "/page.py", "/a/plan.abc"):
                check(f"nothing but what the notes name: {path}", get(base + path)[0], 404)
            check("the fonts are served", get(base + "/fonts/Newsreader.ttf")[0], 200)
            check("a page that points its own name here gets nothing", get(base + "/notes.json", {"Host": "elsewhere.example"})[0], 403)
            check("this machine by its other name is let in", get(base + "/notes.json", {"Host": f"localhost:{port}"})[0], 200)
            write(good, {"notes": [{"recording": str(p), "begin": 1, "end": 2, "sentence": "The other way round."} for p in (three, two, one)]})
            check("a page left open still gets its own recording when the notes change places", get(base + first)[2] == raw, True)
            write(good, {"title": "Two places", "notes": [{"recording": str(one), "begin": 3, "end": 4, "sentence": "A changed word."}]})
            check("a changed word shows on the next load", json.loads(get(base + "/notes.json")[2])["notes"][0]["sentence"], "A changed word.")
            good.write_text("{broken")
            st, hd, body = get(base + "/notes.json")
            check("a notes file broken while it is served is said on the page", (st, "cannot be read" in json.loads(body)["wrong"][0]), (200, True))
            check("and its recordings are no longer given out", get(base + first)[0], 404)
            good.unlink()
            check("a notes file that is gone is said without its path", str(tmp) in get(base + "/notes.json")[2].decode(), False)
        finally:
            httpd.shutdown()
            httpd.server_close()

        # ---- the page's promises, read as text
        html = M.PAGE.read_text(encoding="utf-8")
        check("the page says in one line how to touch it", "Touch a sentence to hear its place." in html and "Escape" in html, True)
        check("every playhead reads the audio's own clock", "currentTime" in html, True)
        check("nothing on the page keeps time of its own", [w for w in ("setInterval", "setTimeout") if w in html], [])
        check("it holds still for someone who asked for that", "prefers-reduced-motion" in html, True)

    def test_only_a_sound_file_that_a_sentence_can_play_is_given_out(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            (t / "diary.txt").write_text("private")
            os.symlink(t / "diary.txt", t / "take.mp3")
            tone(t / "real.wav", 3, 440)
            os.symlink(t / "real.wav", t / "link.wav")
            doc, wrong, _ = M.read(write(t / "n.json", {"notes": [
                {"recording": "take.mp3", "begin": 0, "end": 1, "sentence": "Listen"}, {"recording": "real.wav", "sentence": "No times."},
                {"recording": "link.wav", "begin": 0, "end": 1, "sentence": "A link to a recording is fine."}]}))
            self.assertIn("note 1: its recording is a .txt, which the page cannot play", wrong)
            self.assertEqual(([n["rec"] for n in doc["notes"]], len(doc["recordings"])), ([None, None, 0], 1))
            self.assertEqual(M.read(write(t / "n.json", {"notes": [{"recording": "real.wav", "sentence": "No times."}]}))[0]["recordings"], [])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg and ffprobe are not here")
    def test_recordings_that_say_the_wrong_thing_about_themselves(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            make = lambda *a: subprocess.run(["ffmpeg", "-v", "error", *a], check=True)  # noqa: E731
            here = lambda f, a=1, b=2: M.read(write(t / "n.json", {"notes": [{"recording": f, "begin": a, "end": b, "sentence": "here"}]}))  # noqa: E731
            (t / "text.mp3").write_text("not a sound " * 50)
            self.assertEqual(here("text.mp3")[1], ["note 1: its recording doesn't seem to hold any sound"])
            make("-f", "lavfi", "-i", "anullsrc=r=44100:d=30", "-f", "lavfi", "-i", "anoisesrc=r=44100:d=30:a=0.5", "-filter_complex", "[0]aformat=channel_layouts=mono[a];[a][1]concat=v=0:a=1",
                 "-q:a", "2", "-write_xing", "0", "-id3v2_version", "0", str(t / "guess.mp3"))
            doc, wrong, odd = here("guess.mp3")
            self.assertAlmostEqual(doc["recordings"][0]["dur"], 60, delta=.2)
            self.assertIn("doesn't say how long it is", odd[0])
            self.assertIn("past the recording's end", here("guess.mp3", 70, 74)[1][0])
            make("-i", str(t / "guess.mp3"), "-map", "0:a", "-c", "copy", str(t / "says.mp3"))              # the cure that the warning names
            self.assertEqual(here("says.mp3")[1:], ([], []))
            make("-f", "lavfi", "-i", "anullsrc=d=3", "-f", "lavfi", "-i", "sine=d=3", "-map", "0", "-map", "1", str(t / "both.m4a"))
            self.assertIn("more than one audio track", here("both.m4a")[2][0])

    def test_places_and_settings_that_cannot_be(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            tone(t / "x.wav", 5, 440)
            tone(t / "long.wav", 6, 440)
            (t / "s.abc").write_text("X:1\nK:C\nV: Vocal\nC8|\n")
            here = {"recording": "x.wav", "begin": 1, "end": 2, "sentence": "here"}
            read = lambda *notes: M.read(write(t / "n.json", {"notes": list(notes)}))  # noqa: E731
            self.assertEqual(read({**here, "begin": -4, "end": -1})[1], ["note 1: it begins before the recording does"])
            self.assertEqual(read({**here, "beside": [{"begin": -3, "end": -2}]})[1], ["note 1, beside 1: it begins before the recording does"])
            self.assertIn("nan is not a time", read({**here, "begin": float("nan")})[1][0])
            doc, wrong, odd = read({**here, "score": "s.abc", "score_starts": 2}, {**here, "score_starts": 0})
            self.assertEqual((doc["recordings"][0]["score_starts"], wrong, len(odd)), (2.0, [], 1))
            self.assertEqual(read({**here, "score": "s.abc", "score_starts": -1})[0]["recordings"][0]["score_starts"], -1.0)       # a recording may begin inside its plan
            doc, wrong, odd = read({**here, "voice": "long.wav"})
            self.assertEqual((doc["recordings"][0]["voice"], wrong), (None, []))
            self.assertIn("differ in length by 1.0 s", odd[0])

    def test_a_changed_recording_is_drawn_again(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("ffmpeg and ffprobe are not here")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.wav"
            notes = write(Path(d) / "n.json", {"notes": [{"recording": "x.wav", "begin": 2, "end": 4, "sentence": "here"}]})
            tone(f, 8, 440, loud=(2.0, 3.0))
            first = M.for_page(notes)[0]["notes"][0]["near"]["level"]
            tone(f, 8, 440, loud=(3.0, 4.0))
            self.assertNotEqual(M.for_page(notes)[0]["notes"][0]["near"]["level"], first)


if __name__ == "__main__":
    unittest.main()
