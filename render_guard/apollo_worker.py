"""Blender 4.3.2 Linux worker. Preflight is the default and never samples.

Run with --disable-autoexec and --python-exit-code 1. Explicit clip ranges
are one-based and inclusive. --deadline-utc is a Unix timestamp in seconds.
A separate supervisor must interrupt hung frames and destroy the rental.
Resume only from a trusted directory containing the original PNGs and sidecars.
"""
import argparse
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
import zlib

SOURCE = "2b260448a46edc192c59064adb697424bdfaa8c7b19ea4554d29e7a9f60a012e"
VERSION = (4, 3, 2)
COUNT = 120
WIDTH, HEIGHT = 1920, 1080
TIMES = tuple(Fraction(16) + i * Fraction(5, 4) for i in range(COUNT))
LIGHTS = {"LGT_Key": 132.132, "LGT_Rim": 54.45, "LGT_Bounce": 12.3904,
          "R5 / narrow lower-stack return": 3.7}


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def emit(kind, **fields):
    print("APOLLO_" + kind + " " + json.dumps(fields, sort_keys=True), flush=True)


def parse(args):
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("--mode", choices=("preflight", "proof", "clip"), default="preflight")
    p.add_argument("--output", type=Path)
    p.add_argument("--frame", type=int)
    p.add_argument("--first", type=int)
    p.add_argument("--last", type=int)
    p.add_argument("--deadline-utc", type=int)
    p.add_argument("--resume", action="store_true")
    a = p.parse_args(args)
    if a.mode == "preflight":
        require(a.frame is None and a.first is None and a.last is None and
                not a.resume and a.deadline_utc is None, "Preflight accepts only --output")
        a.frames = ()
    else:
        require(a.output and a.deadline_utc and a.deadline_utc < 10**10,
                "A render needs --output and --deadline-utc in Unix seconds")
        if a.mode == "proof":
            require(a.first is None and a.last is None, "Proof takes a single --frame")
            a.frames = [60 if a.frame is None else a.frame]
            require(1 <= a.frames[0] <= COUNT, "Proof frame outside output range")
        else:
            require(a.frame is None and a.first and a.last and 1 <= a.first <= a.last <= COUNT,
                    "Clip needs explicit --first N --last M inside 1..120")
            a.frames = range(a.first, a.last + 1)
    return a


def place(s, k):
    t = TIMES[k-1]
    s.frame_set(int(t), subframe=float(t - int(t)))
    require(s.camera and s.camera.name == "CAM_Hero", "Camera changed")
    require(abs(s.frame_current_final - float(t)) < 1e-5, "Frame remap changed")


def preflight(bpy):
    require(tuple(bpy.app.version) == VERSION, "Require tested Blender 4.3.2")
    require(digest(Path(bpy.data.filepath)) == SOURCE, "Wrong R5 source hash")
    s = bpy.data.scenes["AP-V8-DIAG-FUEL"]
    bpy.context.window.scene = s
    r = s.render
    require((s.frame_start, s.frame_end, r.fps, r.fps_base) == (1,180,30,1.0), "Source timing")
    require((r.resolution_x, r.resolution_y, r.resolution_percentage) == (WIDTH,HEIGHT,100)
            and not (r.use_border or r.use_multiview or r.film_transparent), "Picture settings")
    require(r.engine == "CYCLES" and s.cycles.samples == 1024 and s.cycles.use_adaptive_sampling
            and math.isclose(s.cycles.adaptive_threshold, .005, abs_tol=1e-8), "Cycles quality")
    require(not (s.use_nodes or s.timeline_markers or bpy.data.libraries or bpy.data.images),
            "Unexpected compositor, marker, linked library or source image")
    require(len(bpy.data.materials) == 13 and s.world.name == "V8 restrained studio environment",
            "Material or world mismatch")
    active = [o for o in s.objects if o.type == "LIGHT" and not o.hide_render]
    require(len(active) == len(LIGHTS) and all(o.data.type == "AREA" and o.name in LIGHTS
            and math.isclose(o.data.energy, LIGHTS[o.name], abs_tol=.0001) for o in active),
            "Authored light changed")
    v = s.view_settings
    require((v.view_transform, v.look, v.gamma) == ("AgX", "AgX - Medium High Contrast", 1.)
            and math.isclose(v.exposure, .15, abs_tol=1e-6), "Colour settings")
    require("CLEAN" in s.view_layers and s.view_layers["CLEAN"].samples == 0, "CLEAN layer")
    for layer in s.view_layers:
        layer.use = layer.name == "CLEAN"
    bpy.context.window.view_layer = s.view_layers["CLEAN"]
    require([l.name for l in s.view_layers if l.use] == ["CLEAN"], "Unexpected layer selection")
    r.use_sequencer = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = "16"
    r.use_file_extension = True
    for k in range(1, COUNT+1):
        place(s, k)
    return s


def verify_png(path):
    """Check CRC, RGB16 layout and bounded zlib decode without a third-party dependency."""
    row = WIDTH * 6 + 1
    limit = row * HEIGHT
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit * 2,
            "Missing, oversized or linked PNG")
    data = path.read_bytes()
    require(data.startswith(b"\x89PNG\r\n\x1a\n"), "Bad PNG header")
    i, chunks, ended = 8, [], False
    while i + 12 <= len(data):
        n, kind = struct.unpack_from(">I4s", data, i)
        end = i + 8 + n
        require(end + 4 <= len(data), "Truncated PNG")
        require(zlib.crc32(data[i+4:end]) == struct.unpack_from(">I", data, end)[0], "PNG CRC")
        block = data[i+8:end]
        if i == 8:
            require(kind == b"IHDR" and block == struct.pack(">IIBBBBB", WIDTH,HEIGHT,16,2,0,0,0),
                    "Expected 1920x1080 RGB16")
        elif kind == b"IDAT":
            chunks.append(block)
        elif kind == b"IEND":
            ended = n == 0 and end + 4 == len(data)
            break
        else:
            require(kind[0] & 32 and kind not in (b"acTL", b"fcTL", b"fdAT"), "Invalid PNG chunk")
        i = end + 4
    require(ended and chunks, "Missing PNG data or end")
    decoder = zlib.decompressobj()
    pixels = decoder.decompress(b"".join(chunks), limit + 1)
    require(decoder.eof and not decoder.unused_data and len(pixels) == limit
            and max(pixels[::row]) <= 4, "Corrupt PNG pixel stream")
    return hashlib.sha256(data).hexdigest()


def receipt(k, sha):
    return dict(source=SOURCE, worker=digest(Path(__file__)), frame=k,
                source_frame=str(TIMES[k-1]), fps=24, sha256=sha)


def checkpoint(path, sidecar, k):
    if not any(p.exists() or p.is_symlink() for p in (path, sidecar)):
        return False
    require(sidecar.is_file() and not sidecar.is_symlink() and sidecar.stat().st_size < 4096,
            "Missing or invalid frame receipt")
    require(json.loads(sidecar.read_text()) == receipt(k, verify_png(path)), "Unverified frame")
    return True


def optix(bpy, s):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.refresh_devices()
    gpu = [dev for dev in prefs.devices if dev.type == "OPTIX"]
    require(len(gpu) == 1, "One OptiX GPU required. CPU fallback forbidden.")
    require(gpu[0].name in {"NVIDIA GeForce RTX 4090", "GeForce RTX 4090", "RTX 4090"},
            "OptiX model differs from pilot approval")
    for dev in prefs.devices:
        dev.use = (dev == gpu[0])
    s.cycles.device = "GPU"
    require([dev.type for dev in prefs.devices if dev.use] == ["OPTIX"]
            and s.cycles.device == "GPU", "Device selection mismatch")
    emit("DEVICE", type="OPTIX", name=gpu[0].name)


def run(bpy, a):
    start = time.monotonic()
    stop_at = start + (a.deadline_utc or 0) - time.time()

    def check_clock():
        require(time.monotonic() < stop_at and time.time() < a.deadline_utc, "Worker deadline reached")

    if a.frames:
        check_clock()
    s = preflight(bpy)
    report = dict(source=SOURCE, scene=s.name, camera=s.camera.name, layer="CLEAN",
                  lights=4, materials=13, image_maps=0, cycles_samples=1024,
                  delivery_fps=24, delivery_frames=COUNT, duration_seconds=5,
                  source_time_of_samples=[str(t) for t in TIMES], resolution=[WIDTH, HEIGHT])
    emit("PREFLIGHT", **report)
    if not a.frames:
        if a.output:
            a.output.mkdir(parents=True, exist_ok=True)
            with (a.output/"preflight.json").open("x") as f:
                json.dump(report, f, indent=2)
        return
    import fcntl  # Single-writer lock on local Linux worker storage
    out = a.output.absolute()
    out.mkdir(parents=True, exist_ok=True)
    fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(a.resume or not any(out.iterdir()), "Use an empty output or --resume")
        meta = out / ".checks"
        require(not meta.is_symlink(), "Invalid metadata directory")
        meta.mkdir(exist_ok=True)
        pending = []
        for k in a.frames:
            dst = out / ("fuel-%04d.png" % k)
            stamp = meta / ("fuel-%04d.json" % k)
            if checkpoint(dst, stamp, k):
                emit("RESUMED", frame=k)
            else:
                pending.append((k, dst, stamp))
        if pending:
            check_clock()
            optix(bpy, s)
        for k, dst, stamp in pending:
            check_clock()
            place(s, k)
            with tempfile.TemporaryDirectory(prefix=".partial-", dir=out) as folder:
                temp = Path(folder) / dst.name
                s.render.filepath = str(temp)
                emit("START", frame=k, source_frame=str(TIMES[k-1]))
                check_clock()
                sampling = time.monotonic()
                status = bpy.ops.render.render(write_still=True, scene=s.name)
                require(status == {"FINISHED"}, "Render failed")
                record = receipt(k, verify_png(temp))
                tmp_stamp = Path(folder) / stamp.name
                tmp_stamp.write_text(json.dumps(record))
                os.link(temp, dst)
                os.link(tmp_stamp, stamp)
                emit("FRAME", **record, seconds=round(time.monotonic()-sampling, 3), bytes=dst.stat().st_size)
                check_clock()
        emit("COMPLETE", first=a.frames[0], last=a.frames[-1], rendered=len(pending),
             verified=len(a.frames), elapsed_seconds=round(time.monotonic()-start, 3))
    finally:
        os.close(fd)


if __name__ == "__main__":
    import bpy
    run(bpy, parse(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []))
