"""How the transcriber cuts a song into windows, with a stand-in for the model."""
import sys
import types
import unittest
from unittest import mock

from as_sung import hear


class Seg:
    def __init__(self, words):
        self.words = [types.SimpleNamespace(start=a, end=b, word=w, probability=0.9) for a, b, w in words]


def stand_in(seconds, sung):
    """A faster_whisper whose model hears each word of `sung` [(second, word)] that is whole inside its window."""
    asked = []

    class Model:
        def __init__(self, name, **k):
            asked.append((name, k.get("revision"), k.get("device")))

        def transcribe(self, audio, language=None, **k):
            asked.append(language)
            at, n = audio.start / 16000, len(audio) / 16000
            return iter([Seg([(t - at, t - at + 0.4, w) for t, w in sung if at <= t and t + 0.4 <= at + n])]), None
    return types.SimpleNamespace(WhisperModel=Model, decode_audio=lambda f, sampling_rate: range(int(seconds * 16000))), asked


class Hear(unittest.TestCase):
    def test_a_word_where_two_windows_meet_is_written_once(self):
        sung = [(1, "one"), (26, "two"), (27.2, "three"), (29, "four"), (52.4, "five"), (69, "six")]
        fake, asked = stand_in(70, sung)
        with mock.patch.dict(sys.modules, faster_whisper=fake):
            res = hear.hear("x.wav")
        self.assertEqual([w[2] for w in res["words"]], [w for _, w in sung])
        self.assertEqual([w[0] for w in res["words"]], [t for t, _ in sung])
        self.assertEqual(asked, [(hear.MODEL, hear.REVISION, "cpu"), "en", "en", "en"])
        self.assertEqual(res["duration"], 70)

    def test_two_windows_that_put_a_word_at_different_times(self):
        """The middle of the overlap is 27.5 s. Cutting there wrote this word twice, or not at all."""
        rest = [[24, 24.4, "I", .9], [31, 31.4, "go", .9]]
        for first, second in ((27.2, 27.4), (27.4, 27.2)):
            before, after = [rest[0], [first, first + .4, "not", .9]], [[second, second + .4, "Not,", .9], rest[1]]
            self.assertEqual([w[2] for w in hear.join(before, after, 25, 30)], ["I", "not", "go"])

    def test_a_word_sung_over_and_over_at_the_join(self):
        sung = [[25.5 + k, 25.9 + k, "no", .9] for k in range(4)]
        late = [[a + .1, b + .1, w, p] for a, b, w, p in sung]
        self.assertEqual(len(hear.join(sung, late, 25, 30)), 4)

    def test_two_clocks_a_third_of_a_second_apart(self):
        first, second = ([[t, round(t + .3, 2), "no", .9] for t in ts] for ts in ((26.8, 27.2, 27.6, 28.0), (27.15, 27.55, 27.95, 28.35)))
        self.assertEqual(len(hear.join(first, second, 25, 30)), 4)

    def test_time_runs_one_way(self):
        got = hear.join([[27.6, 27.9, "come", .9]], [[26.9, 27.1, "come", .9], [27.2, 27.5, "back", .9], [31, 31.3, "home", .9]], 25, 30)
        self.assertEqual([(w[0], w[2]) for w in got], [(27.6, "come"), (27.6, "back"), (31, "home")])

    def test_two_windows_that_agree_on_nothing(self):
        self.assertEqual([w[2] for w in hear.join([[26, 26.4, "a", .9], [28, 28.4, "b", .9]], [[26.1, 26.5, "c", .9], [28.1, 28.5, "d", .9]], 25, 30)], ["a", "d"])

    def test_a_song_shorter_than_a_window(self):
        fake, asked = stand_in(4, [(1, "one")])
        with mock.patch.dict(sys.modules, faster_whisper=fake):
            self.assertEqual([w[2] for w in hear.hear("x.wav", language="es")["words"]], ["one"])
        self.assertEqual(asked[1:], ["es"])

    def test_without_the_package_it_says_where_to_look(self):
        with mock.patch.dict(sys.modules, faster_whisper=None), self.assertRaises(RuntimeError) as e:
            hear.hear("x.wav")
        self.assertIn("README", str(e.exception))


if __name__ == "__main__":
    unittest.main()
