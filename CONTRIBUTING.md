# Contributing

Issues and pull requests are welcome. We'll probably join in, and we don't promise to: this is shared as is, and nobody
is on duty. If you need a change, don't wait for us. Fork it.

**Please don't attach a song that isn't yours to share,** or lyrics from one. An issue is public. A few invented words
and a transcript written by hand usually show a problem just as well, and `examples/piano` is there to be bent.

For a problem, say what you ran, what it said, and what you expected. For a score that's refused, the smallest few bars
that do it are enough. Look through a file before you attach it: a transcript holds the words of the song, and a notes
file holds the names of your recordings.

For a pull request, add a test that fails without your change, and run `python3 -m unittest`. The tests
send nothing and load no model, and the ones that need ffmpeg skip themselves if it isn't there. The tools use only
Python's standard library, except `hear`, and we'd like to keep it that way.

What you send in is taken under the repo's licence, Apache 2.0.
