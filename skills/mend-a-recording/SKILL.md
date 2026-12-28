---
name: mend-a-recording
description: Edit a finished recording of a song (trim it, give it another ending, shorten a break, cut or move something) without losing the original or the times of its words. Use this for any change to the sound of a take that already exists.
---

# Mending a recording

Keep the full take. Make every change from it, into a new file, and check the words again where people will hear them.

If you want the singer to do something else, that's a new take or a changed score, and not an edit.

## Two clocks

A trimmed copy and the take it came from keep different times. If 35.8 seconds were cut from the front, the place at 4:08
on the copy is at 4:44 on the take. Before you write down any time, say which file it belongs to. A person gets times for
the file they have.

## The slip

Write the change down before you make it: which take (its SHA-256), and each cut, fade or join with its place on the full
take. If you can't write the change down, you can't make it twice.

A plain trim with ffmpeg, from 0:35.84 to 4:56 on the take, with a short fade at each end:

```bash
ffmpeg -i take.flac -af "atrim=start=35.84:end=296,asetpts=PTS-STARTPTS,afade=t=in:d=0.5,afade=t=out:st=259.16:d=1" edition-2.flac
```

The fade-out begins at 296 - 35.84 - 1 = 259.16, on the new file's clock.

## Check it

1. **Outside the change, nothing moved.** Before any levelling or fading, the samples before the first join and after the
   last one should be the original's, number for number.
2. **At each join,** listen from two seconds before it. Look for a step in the wave.
3. **Move the words' times by the same slip.** If you cut from the front and leave the times, every word is
   lit late, by as much as you cut. Then check them against the finished file: the first line after each join, and the last line of the song.
4. **Did the cut take any singing?** A singer often goes on after the sheet runs out: the chorus again, a last shout.
   Listen past the end you chose before you choose it.
5. **Let someone hear the finished file fresh,** with the join in the middle of the passage and no word about it.

Give the result a new name and keep the slip beside the take. If someone has rated the old version, the rating belongs to
the old version.
