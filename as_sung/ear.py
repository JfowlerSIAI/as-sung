"""Have a recording heard by a model that can hear, and check that the sound was handed to it.

An agent given the path of a sound file can measure the wave, and may then write as if it had listened. This sends the
sound itself to a GPT model through the Codex CLI, on your own ChatGPT account. Then it reads Codex's own log and
compares what the model was given with what was sent, byte for byte.

**This sends sound to OpenAI.** Nothing goes until you add --send. No title, tag or file name goes with it; your question
goes as you wrote it. The conversation stays in ~/.codex/sessions on your machine with the sound in it, and on your
account under OpenAI's terms. Don't send a recording that isn't yours to send.

What to know about it:

- The model is *asked* to use nothing but the sound. It runs in Codex's read-only sandbox, which keeps it from changing
  your files and not from reading them. Whatever else Codex reports that it did is listed after its answer.
- The sound goes as 24 kHz mono at 64 kb/s, in pieces of up to 85 seconds with a second in common. Stereo and fine tone
  are lost, and a word near a join can be.
- The receipt says that every piece is in Codex's log, given to the model as sound. It doesn't say that a word was heard,
  or that the pieces were taken in order.
- It leans on a helper inside Codex (`audio()` in its `functions.exec`) that isn't a documented interface, and it reads
  a log whose form may change. A Codex update can break it. It then says that the sound isn't in the log.
"""
import argparse
import base64
import collections
import glob
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .files import as_input, free, tracks, write_new
from .score import clock

MODEL = "gpt-6.3-astra"                      # the one that heard, through Codex, when we last ran this (2026-12-28)
MAX_S = 20 * 60                              # we have not tried more in one letter
MIN_S = 1
PIECE_S = 85                                 # a longer piece may not come back whole through the tool
RATE = 24000
SESSIONS = Path.home() / ".codex" / "sessions"
QUIET = {"agent_message", "reasoning", "todo_list"}      # what a listener does that is not an action


class NotHeard(Exception):
    """The model answered, but the whole sound was not given to it. What it wrote is not a hearing. `answer` has it."""

    def __init__(self, why, answer="", receipt=None):
        super().__init__(why)
        self.answer, self.receipt = answer, receipt


def cut(path, start=0.0, seconds=None):
    """The stretch that would be sent, as 24 kHz mono samples (bytes). Its length is counted and not believed."""
    path = Path(path)
    if not math.isfinite(start) or start < 0:
        raise ValueError(f"it can't begin at {start:g} s")
    if seconds is not None and not (math.isfinite(seconds) and seconds > 0):
        raise ValueError(f"{seconds:g} s is not a length")
    n = tracks(path)
    if n != 1:
        raise ValueError(f"{path.name} holds {'more than one audio track. Make a file with the one you mean' if n else 'no sound that ffmpeg can read'}")
    # Played from its beginning and counted, because a jump into some files lands in another place and doesn't say so.
    skip, want = round(start * RATE) * 2, round(min(seconds or MAX_S + 1, MAX_S + 1) * RATE) * 2
    with tempfile.TemporaryFile() as err, subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", *as_input(path), "-map", "0:a:0", "-ac", "1", "-ar", str(RATE),
                                                            "-f", "s16le", "pipe:1"], stdout=subprocess.PIPE, stderr=err) as p:
        before = 0
        while before < skip and (got := p.stdout.read(min(1 << 20, skip - before))):
            before += len(got)
        samples = p.stdout.read(want) if before == skip else b""
        if len(samples) == want:
            p.kill()                                             # there is more, and nobody asked for it
        elif p.wait():
            err.seek(0)
            raise RuntimeError(f"ffmpeg could not read {path.name}: {err.read().decode(errors='replace')[-300:].strip()}")
    length = len(samples) / (2 * RATE)
    if length < MIN_S:
        raise ValueError(f"{path.name} has {length:.1f} s of sound from {start:g} s, and this wants a second at least. The recording ends at {clock((before + len(samples)) / (2 * RATE))}"
                         if len(samples) < want else f"{length:g} s is too short; this wants a second at least")
    if length > MAX_S + .01:
        raise ValueError(f"{path.name} runs for more than {MAX_S // 60} minutes from {start:g} s. Choose a stretch with --from and --for")
    return samples


def pieces(samples, start=0.0):
    """The sound as Codex can take it: [(second it begins at, base64)], in order, a second in common at each join."""
    length = len(samples) / (2 * RATE)
    n = max(1, math.ceil((length - 1) / (PIECE_S - 1)))
    step, out = (length - 1) / n if n > 1 else length, []
    for i in range(n):
        a = round(i * step * RATE) * 2
        b = round((i * step + step + 1) * RATE) * 2 if i + 1 < n else len(samples)
        c = subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "pipe:0", "-map_metadata", "-1", "-c:a", "libmp3lame",
                            "-b:a", "64k", "-id3v2_version", "0", "-write_id3v1", "0", "-write_xing", "0", "-f", "mp3", "pipe:1"], input=samples[a:b], capture_output=True)
        if c.returncode or not c.stdout:
            raise RuntimeError(f"ffmpeg could not make the MP3: {c.stderr.decode(errors='replace')[-300:].strip()}")
        out.append((start + i * step, base64.b64encode(c.stdout).decode("ascii")))
    return out


def letter(question, room, parts):
    """The question, and the one snippet that plays the sound. The pieces are files named 1, 2, 3 in an empty folder, so
    nothing the listener is given says what the recording is."""
    begins = {str(n): round(at - parts[0][0], 1) for n, (at, _) in enumerate(parts, 1)}
    return f"""{question.strip()}

The sound is here in {len(parts)} piece{"s" if len(parts) > 1 else ""}, in order{", with a second in common at each join" if len(parts) > 1 else ""}. To hear it, use functions.exec with its audio() helper, which is a real audio input. Run exactly this, in one call, and use no other tool or file. Never print the data. If you cannot hear any sound, say so and stop.

for (const [n, s] of Object.entries({json.dumps(begins)})) {{
  const r = await tools.exec_command({{cmd: "cat " + n, workdir: {json.dumps(str(room))}, max_output_tokens: 1100000}});
  if (r.exit_code !== 0 || r.output.length < 2000) {{ text("piece " + n + " did not come"); break; }}
  text("This piece begins at second " + s);
  audio("data:audio/mpeg;base64," + r.output.trim());
}}"""


def logs(thread, sessions=None):
    return sorted(Path(sessions or SESSIONS).glob(f"*/*/*/rollout-*-{thread}.jsonl"))


def arrived(thread, sessions=None, after=None):
    """The fingerprint of every sound that Codex's own log shows being given to the model as a tool's output, and how many
    times. `after` is how long each log was before this letter ({path: bytes}): what lies before that is an older letter's."""
    got = collections.Counter()
    for log in logs(thread, sessions):
        with log.open("rb") as f:
            f.seek((after or {}).get(log, 0))
            for line in f:
                if b'"input_audio"' not in line:
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                load = ev.get("payload") if isinstance(ev, dict) and ev.get("type") == "response_item" else None
                if not isinstance(load, dict) or load.get("type") != "custom_tool_call_output" or not isinstance(load.get("output"), list):
                    continue                                   # a sound that is only quoted or printed somewhere is not a hearing
                for x in load["output"]:
                    if isinstance(x, dict) and x.get("type") == "input_audio" and isinstance(x.get("audio_url"), str):
                        got[hashlib.sha256(x["audio_url"].partition(",")[2].encode()).hexdigest()] += 1
    return got


def fetched(command, n):
    """Whether a command does nothing but read one of the n pieces, as the letter asked."""
    m = re.fullmatch(r"""(?:\S*/)?(?:ba|z|da)?sh -l?c (['"]?)cat (\d+)\1|cat (\d+)""", command.strip())
    return bool(m) and 1 <= int(m[2] or m[3]) <= n


def find_codex():
    """(the Codex CLI, an environment it runs in). CODEX_BIN names it; then PATH; then a Node kept by nvm."""
    exe = os.environ.get("CODEX_BIN") or shutil.which("codex")
    if not exe:
        found = sorted(glob.glob(str(Path.home() / ".nvm" / "versions" / "node" / "*" / "bin" / "codex")),
                       key=lambda f: [int(x) for x in re.findall(r"\d+", Path(f).parts[-3])])
        exe = found[-1] if found else None
    if not exe:
        raise RuntimeError("the Codex CLI isn't here. Install it and sign in, or name it in CODEX_BIN.")
    env = dict(os.environ)
    env["PATH"] = str(Path(exe).parent) + os.pathsep + env.get("PATH", "")
    return exe, env


def ask(question, audio=None, start=0.0, seconds=None, effort="low", thread=None, model=MODEL, timeout=900, sessions=None):
    """One letter: with a recording, or in a conversation already begun (`thread`) without one. Returns (answer, receipt).
    Raises NotHeard when Codex's log doesn't show every piece of the sound being given to the model."""
    if audio is None and not thread:
        raise ValueError("a first letter brings a recording")
    if thread and not re.fullmatch(r"[0-9a-f-]{36}", thread):
        raise ValueError(f"not a Codex conversation: {thread}")
    samples = cut(audio, start, seconds) if audio is not None else b""
    parts = pieces(samples, start) if samples else []
    exe, env = find_codex()
    t0 = time.time()
    before = {f: f.stat().st_size for f in logs(thread, sessions)} if thread else {}
    # an empty room: a project's own notes would tell the listener where it is, and so would a folder with a telling name
    with tempfile.TemporaryDirectory(prefix="room-", dir="/tmp" if os.path.isdir("/tmp") else None) as room:
        for n, (_, data) in enumerate(parts, 1):
            (Path(room) / str(n)).write_text(data)
        text = letter(question, room, parts) if parts else question.strip()
        cmd = [exe, "exec", "--sandbox", "read-only", "--skip-git-repo-check", "--ignore-user-config", "--color", "never", "-m", model,
               "-c", f'model_reasoning_effort="{effort}"', "-c", 'web_search="disabled"', "--json"] + (["resume", thread] if thread else []) + ["-"]
        p = subprocess.run(cmd, input=text, capture_output=True, text=True, cwd=room, env=env, timeout=timeout)
    said, also, done, ids = "", [], False, []
    for line in p.stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        item = ev.get("item") or {}
        if ev.get("type") == "thread.started":
            ids.append(ev["thread_id"])
        elif ev.get("type") == "turn.completed":
            done = True
        elif ev.get("type") == "item.completed":
            kind = item.get("type")
            if kind == "agent_message":
                said = item.get("text") or said                     # the last message is the answer
            elif kind == "command_execution":
                if not fetched(item.get("command") or "", len(parts)):
                    also.append(item.get("command") or kind)
            elif kind not in QUIET:
                also.append(" ".join(str(item[k]) for k in ("type", "server", "tool", "query", "message") if item.get(k)) or "something without a name")
    if p.returncode or not done or not ids or not said.strip():
        raise RuntimeError(f"Codex gave no whole answer (exit {p.returncode}): {(p.stderr or p.stdout)[-400:].strip()}")
    if thread and ids != [thread]:
        raise RuntimeError(f"Codex answered in another conversation ({ids})")
    got, missing = arrived(ids[0], sessions, before) if parts else {}, []
    for n, (_, data) in enumerate(parts, 1):
        h = hashlib.sha256(data.encode()).hexdigest()
        if got[h] > 0:
            got[h] -= 1                                               # two pieces can be the same silence, and each has to come
        else:
            missing.append(n)
    receipt = {"thread": ids[0], "model": model, "effort": effort, "from_s": start if parts else None, "for_s": round(len(samples) / (2 * RATE), 2) if parts else None,
               "pieces": len(parts), "missing": missing, "joins_s": [round(at, 2) for at, _ in parts[1:]], "also": also, "took_s": round(time.time() - t0, 1)}
    if missing:
        raise NotHeard(f"Codex's log doesn't show {len(missing)} of {len(parts)} pieces of the sound being given to the model, so this is not a hearing", said.strip(), receipt)
    return said.strip(), receipt


def main(argv=None):
    ap = argparse.ArgumentParser(prog="as_sung ear", allow_abbrev=False, description="Have a recording heard by a GPT model through your own Codex CLI. "
                                 "This sends the sound to OpenAI, and only when you add --send.",
                                 epilog="Codex keeps the conversation with the sound in it. The model is asked to use nothing but the sound. Its "
                                 "sandbox keeps it from changing your files and not from reading them, and whatever else Codex reports that it did "
                                 "is listed under its answer. When Codex's log doesn't show the whole sound, this says so, and what the model wrote "
                                 "is not to be used.")
    ap.add_argument("audio", type=Path, nargs="?", help="the recording (leave it out with --reply)")
    ap.add_argument("question", help="what to ask, or - to read it from standard input")
    ap.add_argument("--reply", metavar="THREAD", help="write again to a listener who has already heard it")
    ap.add_argument("--from", dest="start", type=float, default=0.0, metavar="S", help="the second to begin at")
    ap.add_argument("--for", dest="seconds", type=float, metavar="S", help="how many seconds to play")
    ap.add_argument("--effort", default="low")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--keep", type=Path, metavar="FOLDER", help="keep the question, the answer and the receipt in this new folder")
    ap.add_argument("--send", action="store_true", help="really send it")
    a = ap.parse_args(argv)
    if bool(a.audio) == bool(a.reply):
        ap.error("give a recording and a question, or --reply THREAD and a question")
    if a.reply and (a.start or a.seconds is not None):
        ap.error("--from and --for go with a recording")
    q = sys.stdin.read() if a.question == "-" else a.question
    if not q.strip():
        ap.error("there is no question")
    if a.audio and not a.audio.is_file():
        sys.exit(f"{a.audio}: no such file")
    try:
        if a.keep:
            free(a.keep)
        if not a.send:
            what = "your letter"
            if a.audio:
                long = len(cut(a.audio, a.start, a.seconds)) / (2 * RATE)
                what = f"{a.audio.name} from {clock(a.start)} to {clock(a.start + long)} ({long:.1f} s of sound), and your question"
            print(f"Nothing was sent. With --send, this goes to OpenAI through your Codex account: {what}. "
                  "The file's name, title and tags stay here. Codex keeps the conversation, sound and all, in ~/.codex/sessions.")
            return 0
        if a.keep:                                                   # before the sending, so that an answer always has a place to go
            a.keep.mkdir(parents=True)
    except (ValueError, RuntimeError, OSError) as e:
        sys.exit(str(e))
    answer, receipt, deaf = "", None, None
    try:
        answer, receipt = ask(q, a.audio, a.start, a.seconds, a.effort, a.reply, a.model)
    except NotHeard as e:
        answer, receipt, deaf = e.answer, e.receipt, str(e)
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        if a.keep:
            a.keep.rmdir()                                           # still the empty one made above
        sys.exit("Codex took longer than 15 minutes, so this was stopped." if isinstance(e, subprocess.TimeoutExpired) else str(e))
    kept = ""
    if a.keep:
        try:
            write_new(a.keep / "asked.md", q.strip() + "\n")
            write_new(a.keep / ("not-a-hearing.md" if deaf else "heard.md"), answer + "\n")
            write_new(a.keep / "receipt.json", json.dumps(receipt, indent=1) + "\n")
            kept = f" (it's in {a.keep})"
        except OSError as e:
            print(f"It couldn't all be kept: {e}", file=sys.stderr)
    if deaf:
        sys.exit(f"{deaf}. Don't use what it wrote{kept}.")
    print(answer)
    if receipt["pieces"]:
        joins = f", joined at {', '.join(clock(x) for x in receipt['joins_s'])}" if receipt["joins_s"] else ""
        print(f"\n[Codex's log shows {'the one piece' if receipt['pieces'] == 1 else 'all ' + str(receipt['pieces']) + ' pieces'} given to it as sound, "
              f"{receipt['for_s']:g} s{joins}]", file=sys.stderr)
    if receipt["also"]:
        print(f"[it also did this: {receipt['also']}]", file=sys.stderr)
    print(f"[to answer: python3 -m as_sung ear --reply {receipt['thread']} \"...\" --send]", file=sys.stderr)
    return 0
