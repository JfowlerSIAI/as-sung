"""The listening tool with a stand-in for Codex. Nothing here sends anything."""
import base64
import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import wave
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from as_sung import ear
from as_sung.phrase import tones

THREAD = "01234567-89ab-cdef-0123-456789abcdef"

# A program that stands where the Codex CLI would: it reads the letter, "hears" the pieces it is told to, and writes a log.
CODEX = """#!%s
import json, os, sys
from pathlib import Path
sys.stdin.read()
Path(os.environ["SAW"]).write_text(json.dumps({"args": sys.argv[1:], "room": sorted(os.listdir(".")), "cwd": os.getcwd()}))
names = [n for n in sorted(os.listdir(".")) if n not in os.environ.get("LOSE", "").split()]
log = Path(os.environ["SESSIONS"]) / "2026" / "05" / "01" / "rollout-x-%s.jsonl"
log.parent.mkdir(parents=True, exist_ok=True)
kind = os.environ.get("AS", "custom_tool_call_output")
with log.open("a") as f:
    for n in names:
        f.write(json.dumps({"type": "response_item", "payload": {"type": kind, "output": [{"type": "input_audio", "audio_url": "data:audio/mpeg;base64," + open(n).read()}]}}) + "\\n")
for line in os.environ.get("DID", "").splitlines():
    print(line)
for e in ({"type": "thread.started", "thread_id": "%s"}, {"type": "item.completed", "item": {"type": "agent_message", "text": "A piano, then a voice."}}, {"type": "turn.completed"}):
    print(json.dumps(e))
""" % (sys.executable, THREAD, THREAD)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg and ffprobe are not here")
class Ear(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.t = Path(self.tmp.name)
        self.song = t / "The Secret Title.wav"
        tones([(0, 100, 60)], 0, 100, self.song)
        exe = t / "codex"
        exe.write_text(CODEX)
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        env = mock.patch.dict(os.environ, CODEX_BIN=str(exe), SESSIONS=str(t / "sessions"), SAW=str(t / "saw.json"))
        env.start()
        self.addCleanup(env.stop)
        s = mock.patch.object(ear, "SESSIONS", t / "sessions")
        s.start()
        self.addCleanup(s.stop)
        self.addCleanup(self.tmp.cleanup)

    def saw(self):
        return json.loads((self.t / "saw.json").read_text())

    def test_the_whole_song_goes_in_pieces_that_overlap(self):
        samples = ear.cut(self.song)
        long = len(samples) / 48000
        parts = ear.pieces(samples)
        self.assertEqual([round(at, 2) for at, _ in parts], [0.0, round((long - 1) / 2, 2)])
        for (_, data), secs in zip(parts, ((long - 1) / 2 + 1,) * 2):         # the first runs a second into the second
            f = self.t / "piece.mp3"
            f.write_bytes(base64.b64decode(data))
            p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags", "-of", "json", str(f)], capture_output=True, text=True)
            fmt = json.loads(p.stdout)["format"]
            self.assertAlmostEqual(float(fmt["duration"]), secs, delta=0.2)
            self.assertNotIn("tags", fmt)

    def test_a_stretch_of_it(self):
        self.assertEqual([at for at, _ in ear.pieces(ear.cut(self.song, 60, 20), 60)], [60])
        self.assertAlmostEqual(len(ear.cut(self.song, 60, 20)) / 48000, 20, delta=.01)
        nan = float("nan")
        for start, secs in ((200, None), (-1, 5), (0, 0), (0, -5), (0, nan), (nan, 5), (0, .1), (float("inf"), None)):       # 0 is not "all of it"
            with self.subTest((start, secs)), self.assertRaises(ValueError):
                ear.cut(self.song, start, secs)

    def test_a_stretch_is_where_it_says(self):
        """A jump into an Ogg file could land somewhere else, with no word about it."""
        make = lambda *a: subprocess.run(["ffmpeg", "-v", "error", *a], check=True)  # noqa: E731
        if "libvorbis" not in subprocess.run(["ffmpeg", "-v", "error", "-encoders"], capture_output=True, text=True).stdout:
            self.skipTest("this ffmpeg cannot write Ogg Vorbis")
        for name, hz, secs in (("a.ogg", 200, 10), ("b.ogg", 440, 30)):
            make("-f", "lavfi", "-i", f"sine=frequency={hz}:duration={secs}", "-c:a", "libvorbis", str(self.t / name))
        with self.assertRaisesRegex(ValueError, "ends at 0:10.0"):
            ear.cut(self.t / "a.ogg", 60, 20)
        (self.t / "ab.ogg").write_bytes((self.t / "a.ogg").read_bytes() + (self.t / "b.ogg").read_bytes())
        for start, hz in ((2, 200), (20, 440)):
            y = memoryview(ear.cut(self.t / "ab.ogg", start, 2)).cast("h")
            self.assertAlmostEqual(sum(a < 0 <= b for a, b in zip(y, y[1:])) / 2, hz, delta=3)

    def test_a_file_with_two_tracks_is_not_sent(self):
        f = self.t / "both.m4a"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=d=3", "-f", "lavfi", "-i", "sine=d=3", "-map", "0", "-map", "1", str(f)], check=True)
        with self.assertRaisesRegex(ValueError, "more than one audio track"):
            ear.cut(f)

    def test_no_piece_is_longer_than_it_may_be(self):
        with mock.patch.object(ear, "RATE", 8000):                                 # quicker, and the arithmetic is the same
            for secs in (1, 84, 85, 85.5, 86, 169, 170, 300):
                parts = ear.pieces(bytes(int(secs * 8000) * 2))
                ends = [at for at, _ in parts[1:]] + [secs - 1]
                self.assertTrue(all(b - a + 1 <= ear.PIECE_S + 1e-6 for (a, _), b in zip(parts, ends)), secs)
                self.assertEqual(len(parts), max(1, -(-(int(secs * 10) - 10) // 840)), secs)

    def test_a_name_is_a_name(self):
        """ffmpeg reads `file:`, `concat:` and playlists as orders to open something else."""
        odd = self.t / "file:a.wav"
        tones([(0, 1, 60)], 0, 2, odd)
        tones([(0, 5, 72)], 0, 5, self.t / "a.wav")
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.t)
        self.assertLess(len(ear.cut("file:a.wav")), len(ear.cut("a.wav")))
        for name, text in (("list.m3u8", "#EXTM3U\n#EXTINF:5,\na.wav\n#EXT-X-ENDLIST\n"), ("list.mp3", "ffconcat version 1.0\nfile 'a.wav'\n")):
            Path(name).write_text(text)
            with self.subTest(name), self.assertRaisesRegex(ValueError, "no sound that ffmpeg can read"):
                ear.cut(name)

    def test_a_hearing(self):
        said, receipt = ear.ask("What happens?", self.song)
        self.assertEqual((said, receipt["pieces"], receipt["missing"], receipt["thread"]), ("A piano, then a voice.", 2, [], THREAD))
        self.assertEqual(self.saw()["room"], ["1", "2"])                 # no name goes with the sound
        self.assertNotIn("Secret", json.dumps(self.saw()))
        self.assertFalse(Path(self.saw()["cwd"]).exists())               # and nothing is left lying about

    def test_a_missing_piece_is_not_a_hearing(self):
        with mock.patch.dict(os.environ, LOSE="2"), self.assertRaises(ear.NotHeard) as e:
            ear.ask("What happens?", self.song)
        self.assertEqual((e.exception.receipt["missing"], e.exception.answer), ([2], "A piano, then a voice."))

    def test_each_of_two_pieces_that_are_the_same_has_to_come(self):
        quiet = self.t / "quiet.wav"
        with wave.open(str(quiet), "wb") as w:
            w.setparams((1, 2, 24000, 0, "NONE", ""))
            w.writeframes(bytes(2 * 24000 * 252))
        self.assertEqual(ear.ask("?", quiet)[1]["missing"], [])
        shutil.rmtree(self.t / "sessions")
        with mock.patch.dict(os.environ, LOSE="2"), self.assertRaises(ear.NotHeard) as e:
            ear.ask("?", quiet)
        self.assertEqual(len(e.exception.receipt["missing"]), 1)

    def test_a_sound_that_is_only_quoted_in_the_log_was_not_given(self):
        with mock.patch.dict(os.environ, AS="message"), self.assertRaises(ear.NotHeard):
            ear.ask("What happens?", self.song)

    def test_an_older_letters_sound_does_not_count(self):
        ear.ask("What happens?", self.song)
        with mock.patch.dict(os.environ, LOSE="1 2"), self.assertRaises(ear.NotHeard):
            ear.ask("Hear it again.", self.song, thread=THREAD)
        self.assertEqual(ear.ask("And again.", self.song, thread=THREAD)[1]["missing"], [])

    def test_whatever_else_it_did_is_said(self):
        did = [{"type": "command_execution", "command": c} for c in ("/bin/bash -lc 'cat 1'", "cat 2", "pwd && cat 1", "/bin/bash -lc 'ls; cat 1'", "cat 1 /etc/hostname", "cat 99")]
        did += [{"type": "reasoning", "text": "hm"}, {"type": "mcp_tool_call", "server": "files", "tool": "read"}, {"type": "web_search", "query": "a song"}]
        with mock.patch.dict(os.environ, DID="\n".join(json.dumps({"type": "item.completed", "item": i}) for i in did)):
            also = ear.ask("What happens?", self.song)[1]["also"]
        self.assertEqual(also, ["pwd && cat 1", "/bin/bash -lc 'ls; cat 1'", "cat 1 /etc/hostname", "cat 99", "mcp_tool_call files read", "web_search a song"])

    def test_a_reply_carries_no_sound(self):
        said, receipt = ear.ask("And the end?", thread=THREAD)
        self.assertEqual((receipt["pieces"], self.saw()["room"], self.saw()["args"][-3:]), (0, [], ["resume", THREAD, "-"]))
        for bad in (dict(), dict(thread="../../etc")):
            with self.assertRaises(ValueError):
                ear.ask("?", **bad)

    def test_the_log_is_read_by_what_it_holds(self):
        ear.ask("What happens?", self.song, 0, 5)
        want = {hashlib.sha256(ear.pieces(ear.cut(self.song, 0, 5))[0][1].encode()).hexdigest(): 1}
        self.assertEqual(ear.arrived(THREAD), want)
        self.assertEqual(ear.arrived("ffffffff-0000-0000-0000-000000000000"), {})

    def command(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            ear.main([str(a) for a in args])
        return out.getvalue(), err.getvalue()

    def test_nothing_goes_without_send(self):
        out, _ = self.command(self.song, "What happens?")
        self.assertIn("Nothing was sent", out)
        self.assertIn("from 0:10.0 to 0:30.0 (20.0 s of sound)", self.command(self.song, "?", "--from", 10, "--for", 20)[0])
        self.assertIn("(10.", self.command(self.song, "?", "--from", 90, "--for", 60)[0])       # what there is, and not what was asked
        self.assertFalse((self.t / "saw.json").exists())

    def test_only_the_whole_word_sends(self):
        for args in ((self.song, "?", "--sen"), (self.song, "?", "--s"), (self.song, "?", "--send", "--for", 0), (self.song, "?", "--send", "--for", "nan")):
            with self.subTest(args), self.assertRaises(SystemExit):
                self.command(*args)
        self.assertFalse((self.t / "saw.json").exists())

    def test_there_must_be_a_place_to_keep_it_first(self):
        (self.t / "taken").write_text("mine")
        os.symlink("nowhere", self.t / "dangling")
        for name in ("taken", "dangling", "."):
            with self.subTest(name), self.assertRaises(SystemExit):
                self.command(self.song, "?", "--send", "--keep", self.t / name)
        self.assertFalse((self.t / "saw.json").exists())
        self.assertEqual((self.t / "taken").read_text(), "mine")

    def test_with_send(self):
        out, err = self.command(self.song, "What happens?", "--send", "--keep", self.t / "kept")
        self.assertEqual(out.strip(), "A piano, then a voice.")
        self.assertRegex(err, r"all 2 pieces given to it as sound, 100\S* s, joined at 0:49\.\d")
        self.assertEqual(sorted(p.name for p in (self.t / "kept").iterdir()), ["asked.md", "heard.md", "receipt.json"])

    def test_with_send_and_a_piece_lost(self):
        with mock.patch.dict(os.environ, LOSE="1"), self.assertRaises(SystemExit) as e:
            self.command(self.song, "What happens?", "--send", "--keep", self.t / "kept")
        self.assertIn("not a hearing", str(e.exception))
        self.assertTrue((self.t / "kept" / "not-a-hearing.md").exists())


if __name__ == "__main__":
    unittest.main()
