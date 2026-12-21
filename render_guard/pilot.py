"""Apollo R5 job step for the private prebuilt image. No provider access.

Call from the existing transfer wrapper once it has verified and staged the kit.
Use run(source, output, release_epoch, return_proof) inside the controller's
bounded worker process. return_proof must validate the remote copy and return
the SHA-256 of the image it actually received. No launch on import or CLI.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

SOURCE = "2b260448a46edc192c59064adb697424bdfaa8c7b19ea4554d29e7a9f60a012e"
WORKER = "530a6485814d5cde0d333714dc3bf6bdca72e0e94713571d262139c278d1a864"
MAX_SECONDS = 1800
FINALIZE = 90

def need(ok, why):
    if not ok:
        raise RuntimeError(why)

def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1024*1024), b""):
            h.update(b)
    return h.hexdigest()

def fits(seconds, remaining):
    # Conservative screening estimate. Absolute process timeout still applies.
    return math.isfinite(seconds) and seconds > 0 and seconds * 119 * 1.25 + 20 <= remaining

def start(args, timeout):
    need(timeout > 0, "time exhausted")
    with tempfile.TemporaryFile(mode="w+b") as log:
        env = {k:v for k,v in os.environ.items() if k in {
            "PATH","HOME","TMPDIR","LANG","LD_LIBRARY_PATH","CUDA_VISIBLE_DEVICES",
            "NVIDIA_VISIBLE_DEVICES","NVIDIA_DRIVER_CAPABILITIES","XDG_RUNTIME_DIR"}}
        p = subprocess.Popen(args, env=env, stdout=log, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            rc = p.wait(timeout=timeout)
        except BaseException:
            if p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            p.wait()
            raise
        log.seek(0)
        events = []
        for line in log:
            if line.startswith(b"APOLLO_"):
                name, _, raw = line.partition(b" ")
                event = (name.decode("ascii"), json.loads(raw))
                events.append(event)
        need(rc == 0, "Blender failed with exit code %s" % rc)
        return events

def check_source(source, blender, worker):
    source, worker = Path(source).resolve(strict=True), Path(worker).resolve(strict=True)
    need(sha(source) == SOURCE and sha(worker) == WORKER, "source or worker changed")
    args = [str(blender), "-b", "--factory-startup", "--disable-autoexec", str(source),
            "--python-exit-code", "1", "--python", str(worker), "--"]
    rows = start(args+["--mode","preflight"], 45)
    need(len(rows)==1 and rows[0][0]=="APOLLO_PREFLIGHT", "preflight missing")
    m = rows[0][1]
    need(m["source"]==SOURCE and m["delivery_frames"]==120 and m["delivery_fps"]==24
         and m["layer"]=="CLEAN" and m["resolution"]==[1920,1080], "preflight mismatch")
    return args

def run(source, output, release_epoch, return_proof, blender="/opt/blender/blender",
        worker="/opt/job/apollo_worker.py"):
    need(type(release_epoch) is int and callable(return_proof), "deadline and proof receiver required")
    left = release_epoch - time.time()
    need(FINALIZE+45 < left <= MAX_SECONDS, "invalid remaining time")
    end = time.monotonic() + left - FINALIZE
    def remaining():
        return min(end-time.monotonic(), release_epoch-time.time()-FINALIZE)
    out = Path(output)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    cmd = check_source(source, blender, worker) + [
        "--deadline-utc", str(release_epoch-FINALIZE), "--output", str(out)]
    proof = start(cmd+["--mode","proof","--frame","60"], min(180,remaining()))
    frames = [v for k,v in proof if k=="APOLLO_FRAME"]
    need(len(frames)==1 and frames[0]["frame"]==60 and
         any(k=="APOLLO_DEVICE" and v["type"]=="OPTIX" for k,v in proof), "missing OptiX proof")
    p = out/"fuel-0060.png"
    need(sha(p)==frames[0]["sha256"], "proof mismatch")
    need(remaining()>0 and return_proof(p,min(20,remaining()))==frames[0]["sha256"],
         "unverified proof return")
    need(fits(frames[0]["seconds"],remaining()), "stop after proof, insufficient time")
    clip = start(cmd+["--mode","clip","--first","1","--last","120","--resume"], remaining())
    need([v["frame"] for k,v in clip if k=="APOLLO_RESUMED"] == [60], "proof reuse failed")
    need(clip[-1][0]=="APOLLO_COMPLETE" and clip[-1][1]["verified"]==120 and
         clip[-1][1]["rendered"]==119, "incomplete clip")
    hashes = {v["frame"]:v["sha256"] for k,v in proof+clip if k=="APOLLO_FRAME"}
    need(set(hashes)==set(range(1,121)), "sequence incomplete")
    for i,h in hashes.items():
        need(sha(out/("fuel-%04d.png"%i))==h, "frame integrity check failed")
    need(remaining()>0, "time exhausted before handoff")
    return hashes

