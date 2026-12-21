#!/usr/bin/env python3
"""Strict local output gate for the Apollo fuel-cell pilot."""
import argparse
import json
import re
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

from PIL import Image

WIDTH, HEIGHT = 1920, 1080
COUNT, FPS = 120, 24
DURATION = Fraction(COUNT, FPS)
EXPECTED = [f"fuel-{i:04d}.png" for i in range(1, COUNT + 1)]
PNG = re.compile(r"\.png$", re.I)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def verify_frames(directory: Path) -> None:
    names = {file.name for file in directory.iterdir() if PNG.search(file.name)}
    if names != set(EXPECTED):
        missing, unexpected = sorted(set(EXPECTED) - names), sorted(names - set(EXPECTED))
        raise ValueError(
            f"exactly {COUNT} sequential PNGs required; missing {missing!r}, unexpected {unexpected!r}"
        )
    for name in EXPECTED:
        file = directory / name
        if file.is_symlink() or not file.is_file():
            raise ValueError(f"{name}: expected a regular file, not a symlink")
        try:
            with file.open("rb") as raw:
                if raw.read(8) != PNG_SIGNATURE:
                    raise ValueError("not a PNG")
            with Image.open(file) as im:
                if im.format != "PNG" or im.size != (WIDTH, HEIGHT):
                    raise ValueError(f"expected PNG at {WIDTH}x{HEIGHT}, found {im.format} {im.size}")
                if getattr(im, "n_frames", 1) != 1:
                    raise ValueError("animated PNGs are not allowed")
                im.verify()  # check PNG structure/checksums
            with Image.open(file) as im:
                im.load()  # decompress and decode pixel data
        except (OSError, SyntaxError, ValueError) as exc:
            raise ValueError(f"{name}: {exc}") from exc


def verify_video(file: Path) -> dict:
    info = json.loads(
        subprocess.check_output([
            "ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format",
            "-of", "json", str(file),
        ], text=True)
    )
    streams = info.get("streams", [])
    if len(streams) != 1 or streams[0].get("codec_type") != "video":
        raise ValueError("expected exactly one video stream and no extra streams")
    video = streams[0]
    for field, expected in {
        "codec_name": "h264", "width": WIDTH, "height": HEIGHT, "pix_fmt": "yuv420p",
        "nb_read_frames": str(COUNT),
    }.items():
        if video.get(field) != expected:
            raise ValueError(f"expected {field}={expected}, got {video.get(field)}")
    for field in ("r_frame_rate", "avg_frame_rate"):
        if Fraction(video[field]) != FPS:
            raise ValueError(f"unexpected {field}: {video[field]}")
    stream_duration = int(video["duration_ts"]) * Fraction(video["time_base"])
    format_duration = Fraction(info["format"]["duration"])
    if stream_duration != DURATION or format_duration != DURATION:
        raise ValueError(f"duration is not exactly {DURATION}s: {stream_duration}, {format_duration}")
    return {
        "video_codec": video["codec_name"], "width": video["width"], "height": video["height"],
        "frame_count": int(video["nb_read_frames"]), "fps": FPS, "duration_seconds": float(DURATION),
    }


def main() -> None:
    cli = argparse.ArgumentParser(
        description="Validate 120 exact 1080p Apollo fuel-cell render frames and optionally encode an MP4."
    )
    cli.add_argument("frames", type=Path, help="directory containing fuel-0001.png to fuel-0120.png")
    cli.add_argument("--output", type=Path, help="optional destination .mp4, must not already exist")
    args = cli.parse_args()
    try:
        frames = args.frames.resolve(strict=True)
        output = args.output.absolute() if args.output else None
        if output and (
            output.suffix.lower() != ".mp4" or output.exists() or output.is_symlink()
        ):
            raise ValueError("--output must be a new .mp4 path")
        verify_frames(frames)
        result = {"verified_png_frames": COUNT, "width": WIDTH, "height": HEIGHT}
        if output:
            # Stage on the destination filesystem; only expose a fully checked video.
            with tempfile.TemporaryDirectory(prefix=".fuel-gate-", dir=output.parent) as tmp:
                draft = Path(tmp) / "video.mp4"
                subprocess.run([
                    "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-framerate", str(FPS),
                    "-start_number", "1", "-i", str(frames / "fuel-%04d.png"),
                    "-frames:v", str(COUNT), "-an", "-sn", "-dn", "-c:v", "libx264",
                    "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(draft),
                ], check=True)
                result.update(verify_video(draft))
                output.hardlink_to(draft)  # atomic no-clobber
                result["output"] = str(output)
        print(json.dumps(result))
    except (OSError, SyntaxError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        cli.exit(1, f"Verification failed: {exc}\n")


if __name__ == "__main__":
    main()
