---
name: listen
description: Find out what is really in a recording of a song. Use this before you say how a recording sounds, and to check whether a word, a line or an ending was sung, to compare a take with its lyric sheet, or to explain why a take feels wrong.
---

# Listening

A path to a recording is not a hearing. You can measure a sound file and describe the wave, and it will read as if you
had listened. Say how you know each thing you say.

## May this recording leave the machine?

Settle it before you run anything that sends sound. If you aren't sure, ask, and meanwhile use only what runs here.
`score`, `hear`, `compare` and `page` send nothing. `ear` sends the sound to OpenAI. Never add `--send` for a recording
whose owner hasn't said yes.

## What would settle it?

| the question | who can answer |
|---|---|
| What tune, chords, key or length were planned? | the score: `as_sung score`. It says nothing about the singing |
| Which words might have gone wrong? | `as_sung hear`, then `as_sung compare` |
| Was the line sung? Who comes in? How does it end? | someone who hears |
| Is it good? Which take is better? | the person whose song it is |

## The order that works

1. **Compare the sheet with a transcript,** and look at every place, the small ones first. *Can* heard as *can't* is one
   letter, and it's the whole line.

   ```bash
   .venv/bin/python -m as_sung hear song.mp3 --out out/heard.json
   python3 -m as_sung compare lyrics.txt out/heard.json --notes out/places.json --recording song.mp3
   ```

   If no place differs, there's no notes file, and that proves nothing yet.
2. **Get the places heard.** For a person, `python3 -m as_sung page out/places.json` lets them touch each one. If the
   recording may be sent, `ear` can take a short passage with the doubtful word in the middle:

   ```bash
   python3 -m as_sung ear song.mp3 "What is sung here? Write down the words." --from 60 --for 20 --send
   ```
3. **Ask cold.** The first question carries no title, no lyric and no hope of yours. Keep the answer. Then `--reply` with
   the sheet and ask which lines were sung. A listener who has read the words hears the words.

## When they disagree

- **A line isn't in the transcript.** The singer may have skipped it, or the transcriber may have missed it. Ask someone
  who hears, with the line in the middle of the passage. Only then say it wasn't sung, and say who listened.
- **A word was missed near a join.** `ear` sends a long recording in pieces and says where they meet. Ask a new listener,
  with the word far from a join.
- **`ear` says that Codex's log doesn't show the sound.** Use nothing it wrote, however good it is.
- **You can't settle it.** Say so, give the time on the file they have, and let them listen.

## What you may say

"The transcriber heard nothing where line 3 should be" is a finding. "Line 3 is missing" is a claim, and someone has to
have listened. Don't ask a model for the key: ours got that wrong often. Don't choose the best take for someone. The take
our numbers liked least was once the one its listener loved most.
