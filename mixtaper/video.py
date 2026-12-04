"""A YouTube upload of the whole mix: the cover as a still picture, the mix's audio untouched.

The picture keeps the cover's proportions and is never cropped: YouTube's player adds its own
bars around any shape, so none are drawn in. The audio is stored uncompressed (PCM in a
QuickTime .mov, which YouTube accepts): YouTube always re-encodes it, so it should start from
the original signal rather than from another lossy copy.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Callable

from . import ffmpeg
from .export import SESSION_FILE, album_name
from .media import MediaInfo
from .model import Session
from .tracklist import youtube_text

DESCRIPTION = "youtube.txt"
MIN_SHORT, MAX_LONG, MAX_SHORT = 1080, 3840, 2160   # at least HD, at most 4K UHD


def frame_size(w: int, h: int) -> tuple[int, int]:
    """The cover's own proportions, enlarged to HD or reduced to 4K, both sides even (4:2:0 video).

    Small covers are enlarged because YouTube compresses low-resolution uploads much harder.
    """
    short, long = min(w, h), max(w, h)
    scale = min(max(1.0, MIN_SHORT / short), MAX_LONG / long, MAX_SHORT / short)
    return 2 * max(1, round(w * scale / 2)), 2 * max(1, round(h * scale / 2))


def image_size(path: str) -> tuple[int, int]:
    err = ffmpeg.run(["-i", path], check=False).stderr.decode("utf-8", "replace")
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    if not m:
        raise ValueError(f"not an image: {path}")
    return int(m.group(1)), int(m.group(2))


def _audio_args(info: MediaInfo) -> list[str]:
    # 16-bit masters stay 16-bit; deeper ones, and decoded lossy sources, get 24 bits (no extra rounding)
    args = ["-c:a", "pcm_s16le" if info.lossless and info.bits <= 16 else "pcm_s24le"]
    if info.sample_rate > 96000:
        args += ["-ar", "96000" if info.sample_rate % 48000 == 0 else "88200"]
    return args


async def make_video(s: Session, info: MediaInfo, folder: Path,
                     progress: Callable[[float, str], None] | None = None) -> Path:
    """Write '<artist> - <title>.mov' and its YouTube description (chapters) into folder."""
    cover = s.album.cover
    if not cover or not os.path.isfile(cover):
        raise FileNotFoundError(cover or "cover")
    w, h = frame_size(*image_size(cover))
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{album_name(s)}.mov"
    tmp = dest.with_name(dest.name + ".part")
    meta = {"title": s.album.title or Path(s.source).stem, "artist": s.album.artist}
    args = [
        "-y", "-loop", "1", "-framerate", "1", "-i", cover, "-i", s.source,
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", f"scale={w}:{h}:flags=lanczos:out_color_matrix=bt709:out_range=tv,setsar=1,format=yuv420p,"
               "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
        "-c:v", "libx264", "-preset", "slow", "-tune", "stillimage", "-crf", "16",
        *_audio_args(info),
        "-t", f"{info.duration:.6f}", "-map_metadata", "-1",
    ]
    for k, v in meta.items():
        if v:
            args += ["-metadata", f"{k}={v}"]
    args += ["-f", "mov", str(tmp)]
    report = progress or (lambda f, name: None)
    try:
        await ffmpeg.run_async(args, duration=info.duration, progress=lambda f: report(f, dest.name))
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            tmp.unlink()
    (folder / DESCRIPTION).write_text(youtube_text(s), "utf-8")
    _list_in_manifest(folder, [dest.name, DESCRIPTION])
    report(1.0, "")
    return dest


def _list_in_manifest(folder: Path, names: list[str]) -> None:
    """Record the files in the export manifest, so a later re-export replaces them too."""
    path = folder / SESSION_FILE
    try:
        manifest = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return
    manifest["files"] = list(dict.fromkeys((manifest.get("files") or []) + names))
    path.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), "utf-8")
