# Going gently with the card

A singing model works a graphics card hard for minutes at a time, over and over. In October 2026 the computer we use for
this died twice, its log simply stopping. Power is our best guess. We never confirmed it.

This is how we've run it since. The numbers are for one 24 GB card in one house. They aren't advice about yours, and
nothing in this repo touches a card.

- **One job at a time.** Hold a lock while a job runs, so that two programs of yours never start together.
- **Cap the power.** Ours runs at 150 W, far under the 450 W it came with. `nvidia-smi -q -d POWER` shows the limits your
  card allows. Setting one (`sudo nvidia-smi -pl 150`) needs root. Write down what it was before, and put that back.
- **Start cool, and stop when it's hot.** A job of ours waits for 50 °C and is told to stop at 75 °C. If the card stays
  hot, tell it again.
- **Rest.** We wait two minutes between songs, and ten after every eight jobs. Keep the count in a file, or a script that
  starts afresh for each song never takes the long one.
- **Wait for room.** Look at how much memory is free, and don't start without what the job needs. A song needs about 12 GB
  here.
- **Mind the computer's own memory.** Loading two models together once pushed so many other programs into swap that
  our work stood still until some were closed.
- **Read the kernel log.** After an `Xid` or `NVRM` line we start nothing for twelve hours. If the log can't be read, we
  don't start.
- **Load each model once.** Paint all the covers, then sing all the songs.
- **Afterwards,** make sure the job is really gone before you give the card its power back.

If the machine dies anyway, look at the power supply before you blame the model.
