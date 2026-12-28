# The Piano

Everything in `piano/` is invented, and nobody has sung it. The first three lines, the lost *not* and the bench are
GPT-6.3 Astra's.

- `lyrics.txt`: the sheet.
- `score.abc`: a plan for it, written by hand in the form YuE2 uses.
- `heard.json`: a transcript written by hand, in the form `hear` writes. In it the singer drops *not* and adds a line
  after the end. It also has a mistake of the transcriber's own: it writes *mothers* where the singer sang *movers*. The
  comparison lists all three, and it has no way to tell which one is the transcriber's.
- `new-bars.txt`: two bars for `phrase`, to lift the last line.
- `notes.json`: three sentences for `page`. It plays `piano.wav`, which you make first:

```bash
python3 -m as_sung score examples/piano/score.abc --tones examples/piano/piano.wav
```
