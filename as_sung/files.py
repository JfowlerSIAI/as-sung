"""Writing files without ever writing over one, and handing ffmpeg one sound file and nothing else."""
import os
import subprocess
from pathlib import Path

SOUND = "mp3,wav,w64,flac,ogg,mov,aac,aiff,caf"      # what ffmpeg may take a file for. A playlist is a text file that opens other files


def as_input(path):
    """The arguments that make ffmpeg or ffprobe open exactly this file. A name such as `file:a.wav` or `concat:x|y` is a
    name here and not an instruction, and a playlist is refused."""
    return ["-protocol_whitelist", "file,pipe", "-format_whitelist", SOUND, "-i", f"file:{Path(path).absolute()}"]


def tracks(path):
    """How many audio tracks a file holds. With more than one, a player, a drawing and a transcriber can each take another."""
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", *as_input(path)], capture_output=True, text=True)
    return len(set(p.stdout.split()))


def free(path):
    """Say no if something is already at `path`, a link that leads nowhere included."""
    if os.path.lexists(path):
        raise FileExistsError(f"{path} is already there, and nothing here writes over a file. Name another.")


def write_new(path, data):
    """Write text or bytes to a file that doesn't exist yet, making its folder if need be."""
    free(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "xb") as f:
            f.write(data.encode("utf-8") if isinstance(data, str) else data)
    except FileExistsError:
        free(path)
        raise
