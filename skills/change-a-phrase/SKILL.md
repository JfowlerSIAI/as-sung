---
name: change-a-phrase
description: Rewrite a few bars of a song's planned tune (an ABC score from YuE2) and check that nothing else in the score moved, so the changed plan can be sung again. Use this when a melody, a hook or a last line should go somewhere else.
---

# Changing a phrase

YuE2 writes its plan as a score and will sing a score you give it. So a tune can be changed on paper first.

1. **Find the place.** `python3 -m as_sung score song.abc --bars` lists every bar of the voice with its number, its time
   and its section. Pick whole bars on one line of the file. If the voice has words there, count its syllables: there are
   no words in the score, and a singer with fewer notes than syllables will do something about it.
2. **Write the new bars** in the same notation, each ending with its bar line. Keep every bar the same length. Keep the
   chord names unless you mean the band to change too. Write the phrase you'd want to sing, and change as little as makes
   the difference.
3. **Lay them in.**

   ```bash
   python3 -m as_sung phrase song.abc --bars 14-15 --new '"C"G2c2z2e2|"Dm"d2A2D4|' --out out/lift
   ```

   If it's refused, it says why and writes nothing. The common reasons are a bar that grew, and a note tied out of the
   place or a chord that would now last past it. A tie joins only a note to the same note. YuE2 also writes ties between
   different notes, and those join nothing.
4. **Hear both.** The folder has the old phrase and the new one as plain tones, with a bar either side. Play them to
   whoever asked for the change before anything is sung. They play the tune alone, so a changed chord can't be heard in
   them.
5. **Have it sung** by giving `out/lift/score.abc` to YuE2 as its plan. Use the same words and the same style. The rest
   of the score hasn't moved, and the performance still can: it's a new take from the first bar. Keep the old one.

Then find out what was sung (the `listen` guide). The new notes on the page are a wish until someone has heard them.
