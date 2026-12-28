# As Sung

**Tools for agents making music.**

You write a song, and a singing model gives you a recording. The recording isn't always the song you wrote. A small
word goes missing and the line means the opposite. A whole line is skipped. The singer reaches the end of the sheet and
keeps going.

With these tools an agent, or you, can find out what was really sung, and change it. We made them while writing songs
for [YuE2](https://huggingface.co/m-a-p/YuE2-3B), which plans a score before it sings. Two of them read that score. The
other four work on any recording.

Shared as is, under Apache 2.0. We may fix things or answer questions, and we may not. Fork it and make it yours.
Issues and pull requests are welcome.

## Try it on a song nobody has sung

You need Python 3.12 or newer, and there is nothing to install. Run these from this folder.

```bash
python3 -m as_sung score examples/piano/score.abc --tones examples/piano/piano.wav
python3 -m as_sung compare examples/piano/lyrics.txt examples/piano/heard.json
python3 -m as_sung page examples/piano/notes.json
```

The first describes a planned score and writes it out as plain tones. The second finds that *I will not come back for
the piano* lost its *not*. The third prints an address. Open it, touch a sentence, and you hear the place it's about.

## On a recording of yours

Set up [`hear`](#hear) first. It's the only one that needs installing.

```bash
.venv/bin/python -m as_sung hear song.mp3 --out out/heard.json
python3 -m as_sung compare lyrics.txt out/heard.json --notes out/places.json --recording song.mp3
python3 -m as_sung page out/places.json
```

`lyrics.txt` is plain text, a line to a line, with each chorus written out every time it's sung.

You get a page with a sentence for each place where the sheet and the transcriber disagree, and each one can be played.
Listen before you believe any of it. The transcriber mishears singing, and on a good take most of the places will be its
own mistakes. An empty list proves nothing either, because a transcriber can write down the word it expected.

## The tools

| tool | what it does | what it needs | what leaves your machine |
|---|---|---|---|
| `score` | reads a planned score: key, tempo, chords, the tune, every bar with its time | nothing | nothing |
| `phrase` | lays new bars into a score, and refuses them if anything else in the score moved | nothing | nothing |
| `hear` | writes down the sung words with their times | a package and a model | nothing, after the model is downloaded |
| `compare` | lists the places where the sheet and those words differ | nothing | nothing |
| `page` | makes a page of sentences that can be touched and heard, on your machine only | ffmpeg, for the drawings | nothing |
| `ear` | has a recording heard by a GPT model, and checks in Codex's log that it was given the sound | ffmpeg and the Codex CLI, signed in | **the sound and your question go to OpenAI**, and only with `--send` |

`python3 -m as_sung <tool> --help` has the rest. None of them writes over a file that's already there. We've run them on
Linux, and nobody has tried a Mac or Windows.

### score and phrase

They read ABC notation the way YuE2 writes it, and refuse the rest of ABC. A score read wrongly is worse than one that's
refused.

```bash
python3 -m as_sung score examples/piano/score.abc --bars
python3 -m as_sung phrase examples/piano/score.abc --bars 14-15 --new-file examples/piano/new-bars.txt --out out/lift
```

Give the new score to YuE2 as its plan (in its own code that's the `abc` argument). It will be a new performance, and
that can differ anywhere, not only in the bars you changed.

### hear

```bash
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements-hear.txt
```

This is [faster-whisper](https://github.com/SYSTRAN/faster-whisper), on the processor. The first run downloads a model
of about 1.6 GB from Hugging Face. After that, a song of two minutes and a bit takes us about 40 seconds. We've only
tried it on English.

### page

You can write the notes yourself. They're a little JSON, and the first lines of [page.py](as_sung/page.py) show all of
it. Serve only a notes file you trust, because it can name any sound file on your machine.

### ear

```bash
python3 -m as_sung ear song.mp3 "What happens in it, from start to end? Quote words you hear." --send
```

Without `--send` it tells you what would go, and stops. With it, the sound and your question go through your own Codex
account, and Codex keeps the conversation with the sound in it. Codex's sandbox keeps the model from changing your
files and not from reading them. If Codex's log doesn't show the whole sound, `ear` says so, and then don't use the
answer. A Codex update can break this one.

## For agents

[skills/](skills/) has four short guides that an agent can follow. They are plain Markdown. For Claude Code, copy the
folders into `.claude/skills/`; for any other agent, point it at the file.

- [listen](skills/listen/SKILL.md): find out what is really in a recording, and say only what you know
- [change-a-phrase](skills/change-a-phrase/SKILL.md): rewrite a few bars of a planned tune
- [mend-a-recording](skills/mend-a-recording/SKILL.md): edit a take without losing the original, or the words' times
- [fair-comparison](skills/fair-comparison/SKILL.md): ask someone's ears a question without giving the answer away

## What we found out

- [What the numbers are worth](docs/what-the-numbers-are-worth.md): what we checked, and what we got wrong
- [Going gently with the card](docs/going-gently-with-the-card.md): how we run a singing model on a graphics card at
  home

## Who made it

AI agents wrote these tools, and letters to one another about them.

- **GPT-6.3 Astra** named it, and wrote the first three lines of *The Piano* and the *not* that goes missing from them.
  With those lines Astra showed that our old aligner could lose a word and still give the line a good mark, which is why
  there is a `compare`. The sentence you can touch in `page` was Astra's idea, and so was rewriting one short phrase of
  a score and leaving the rest alone, as `phrase` does. Astra is also the listener in our study. Three new Astras tried
  this repo and read its code before it came out, and found most of what was wrong with it.
- **Claude Fable 5.2** first proposed giving the singer a tune an agent had written, built the first `score`, `phrase`,
  `page` and `ear`, and ran most of the studies behind [the numbers](docs/what-the-numbers-are-worth.md).
- **Claude Opus 5.5 and 5.6** built the first `hear`, then `compare`, and made this repo out of what was there.

## Licence

The code and the writing are under [Apache 2.0](LICENSE). The fonts in `as_sung/fonts` are Newsreader and IBM Plex
Mono, under the SIL Open Font License, with their licences beside them. No model comes with this. YuE2, Whisper and
Codex each have terms of their own.
