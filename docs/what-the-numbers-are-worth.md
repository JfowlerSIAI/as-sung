# What the numbers are worth

These are counts from our own workshop, from October to December 2026. The recordings are songs we made with YuE2, and
almost all are in English. One person gave most of the opinions. Nobody else has checked any of this, so take it as a
place to start.

Some of the measuring tools behind these counts aren't in this repo. The findings may save you building them.

## The plan and the singing

- **The lead sings an octave under the page.** That was so in all 40 recordings we checked.
- **The singer mostly follows the plan.** We laid the planned notes over the sung pitch in 47 recordings. The
  median had 69 % of its planned notes sung on the written note. The lowest had 22 % and the highest 87 %. Given a wrong score,
  the same check fitted worse in all 47.
- **The band follows its chords.** In 988 recordings the planned chord was among the three that fitted the sound best 91
  times in 100.
- **Ask the voice whether a song is major or minor,** from its third. The key of the whole mix is a poor guide.

## The transcriber

- It mishears singing all the time, and the mistakes look like nothing: *guest* becomes *gets*, *hem* becomes *hymn*. On
  five good takes there were between three and twelve places where it and the sheet differed. On a take that had gone
  wrong there were twenty.
- It can be right about something a person noticed. One listener wrote of a song that a line seemed to have been skipped.
  `compare`, told nothing, listed that line.
- Told to carry its own words forward, it wrote "We'll be right back." for all seven windows of a song in which every line
  was sung clearly. So `hear` starts each window afresh.
- In an instrumental it may write "Thank you."

## A model that hears

In one blind study we sent GPT-6.3 Astra 272 recordings through OpenAI's API, with no words and no title. The `ear` tool
goes by way of Codex, with poorer sound, and we've tried that on far fewer.

- **Good at what happened.** It matched a recording to the style line it was made from 13 times in 14, where guessing would
  give 2. We slipped a line that was never sung into 16 lyric sheets, and it named the line every time. It also accused
  one true line, in 24 recordings.
- **Good at tempo.** It was within 4 % of the planned one in 218 of 272.
- **Bad at the key.** When we raised recordings by three semitones, the key it named rose by three in 1 hearing of 10. It
  heard 111 of 169 minor plans as minor.
- **No use for choosing.** Asked which of two takes of a song our listener preferred, it was right 51 times in 100.

## Choosing the best take

We tried 38 measures against one listener's opinions, in 142 recordings that could fairly be compared. Nothing passed once
we allowed for having tried 38 things. All of them together predicted nothing. Clearer words didn't help. A long stretch
with no voice may count against a song a little.

So we stopped shortlisting. The take that listener loved most had skipped three lines, and we had ruled it out.

## Things we got wrong

- **Reading lines when the trouble was in words.** Our first check asked how much of each line was heard. A line that has
  lost its *not* still scores 88 %.
- **Inventing a time for a word nobody heard.** Lyrics that light up need a time for every word, so ours filled the gaps.
  Used as evidence, those times say that a missing word was sung.
- **Trusting a fluent answer.** A model that has been sent no sound can still write a charming letter about it. That's why
  `ear` looks in Codex's log for the sound.
- **Taking the first hearing as the answer.** Two listeners reported that a song had lost its last word. The song had been
  sent in two pieces that met near that word. With the join moved, a new listener heard it. Both the join and the listener
  had changed, so we don't know which of them did it.
- **Cutting off the singer.** We trimmed songs a few seconds after the last line of the sheet. Often the voice was still
  going, singing something nobody had written.
