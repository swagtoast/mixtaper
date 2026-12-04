import asyncio
import hashlib
import json
import re

import pytest

from mixtaper import ffmpeg
from mixtaper.export import SESSION_FILE
from mixtaper.media import probe
from mixtaper.model import Album, Session, Track
from mixtaper.tracklist import youtube_text
from mixtaper.video import DESCRIPTION, frame_size, make_video


@pytest.mark.parametrize("size, expected", [
    ((400, 400), (1080, 1080)),        # small covers are enlarged to HD
    ((3000, 3000), (2160, 2160)),      # big ones reduced to 4K
    ((1920, 1080), (1920, 1080)),      # already fine: untouched
    ((5000, 2000), (3840, 1536)),      # very wide: the long side decides
    ((601, 799), (1080, 1436)),        # odd sizes become even, proportions kept
])
def test_frame_size(size, expected):
    assert frame_size(*size) == expected


def _session(src: str, cover: str) -> Session:
    tracks = [Track(start=0.0, artist="A", title="One"), Track(start=1.5, artist="B", title="Two")]
    return Session(source=src, duration=3.0, album=Album(artist="DJ", title="Mix", cover=cover), tracks=tracks)


def test_youtube_text_chapters():
    text = youtube_text(_session("mix.wav", ""))
    assert text.splitlines() == ["DJ — Mix", "", "0:00 A - One", "0:02 B - Two"]


def _pcm_md5(path) -> str:
    out = ffmpeg.run(["-v", "error", "-i", str(path), "-map", "0:a:0", "-f", "s24le", "-"]).stdout
    return hashlib.md5(out).hexdigest()


def test_make_video(tmp_path):
    src, cover = tmp_path / "mix.wav", tmp_path / "cover.png"
    ffmpeg.run(["-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=440:d=3:r=48000", "-ac", "2",
                "-c:a", "pcm_s24le", str(src)])
    ffmpeg.run(["-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=500x300", "-frames:v", "1", str(cover)])
    out = tmp_path / "out"
    out.mkdir()
    (out / SESSION_FILE).write_text(json.dumps({"files": ["01 A - One.flac"]}), "utf-8")

    path = asyncio.run(make_video(_session(str(src), str(cover)), probe(str(src)), out))

    assert path.name == "DJ - Mix.mov"
    err = ffmpeg.run(["-i", str(path)], check=False).stderr.decode("utf-8", "replace")
    assert re.search(r"Video: h264.*1800x1080", err)               # 5:3 kept, short side 1080
    assert re.search(r"Audio: pcm_s24le.*48000 Hz", err)
    assert _pcm_md5(path) == _pcm_md5(src)                         # audio untouched
    assert (out / DESCRIPTION).read_text("utf-8").startswith("DJ — Mix")
    files = json.loads((out / SESSION_FILE).read_text("utf-8"))["files"]
    assert files == ["01 A - One.flac", "DJ - Mix.mov", DESCRIPTION]
    assert not list(out.glob("*.part"))
