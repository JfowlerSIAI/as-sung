---
name: fair-comparison
description: Ask someone's ears a question fairly, such as which take to keep or whether a new model, prompt or setting makes better songs. Use this before you plan any listening test, blind comparison or rating page.
---

# A fair comparison

Someone is about to give you their attention. Decide which of these you're asking for.

**Which of these takes goes on my record?** The takes are the point. Give them every one, whole, under plain names in a
shuffled order. Don't leave any out because your numbers dislike it, and don't put your opinion in a file name.

**Is the new singer better than the old one?** That's your question. Don't make them sit through pairs of nearly the same
song to answer it. One listener of ours turned down two such tests and, the same afternoon, began scoring a record
of twenty different songs. So put the question inside songs they'd want to hear anyway: different songs, half from
each arm, dealt by lot, balanced across the styles, with the key kept until they've finished.

Before anyone listens, write down what's hidden, until when, and what result would change your mind. Say how small a
difference the test could see. Ten songs against ten can only show a large one.

## What gives the answer away

- **Tags.** Recorders write the style, the model or the prompt into the file. `ffmpeg -i in.mp3 -map 0:a -map_metadata -1
  -c copy out.mp3` leaves them out, and the cover too.
- **Names and dates.** So does a folder's README.
- **The order.** If the numbers follow the order you made them in, that's a hint. Shuffle, and keep the key somewhere they
  won't meet it.
- **Loudness.** The louder one often wins. Bring both to the same level.
- **You.** "I think you'll like number 4" is a result.

`as_sung page` never shows a file's name, so it can hold a recording that has to stay unnamed. The file itself is served
as it is, with its tags, so take those out first. What you write in the sentence can still give it away.

## What a score means

A score belongs to the exact file that was heard. A new master or another ending starts with none. The order matters:
hearing one song six times running, a listener of ours tended to score the later ones lower. And one listener is one listener.
