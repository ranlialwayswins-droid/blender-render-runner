"""Build dry, private, per-shot Blender ZIPs. No network, rental or render."""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

BASE = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def hash_stream(stream):
    h = sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(block)
    return h.hexdigest()


def digest(path):
    with path.open("rb") as stream:
        return hash_stream(stream)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def check_plan(jobs):
    require(len(jobs) == len({j["id"] for j in jobs}) == 31, "Expected 31 unique shots")
    require(len({j["native"] for j in jobs}) == 26, "Expected 26 unique sources")
    totals = Counter()
    for j in jobs:
        require(j["fps"] == 24 and j["source_fps"] in {24, 30}, "Timing")
        require(j["camera_cuts"][0][0] == 1, "No starting camera")
        require(j["source_last"] + 1 - j["source_first"] ==
                j["frames"] * Fraction(j["source_fps"], 24), "Duration")
        require(Path(j["native"]).name == j["native"] and "/" not in j["id"] and
                "\\" not in j["id"] and j["id"].replace("-", "").isalnum(), "Invalid name")
        totals[j["episode"]] += j["frames"]
    require(totals == {"Apollo 13": 1824, "ISS": 1680, "Curiosity": 1992}, "Cut totals")
    return dict(totals)


def gather(root, work, selected):
    """Find pinned originals or exact Drive files. Never extract arbitrary members."""
    requirements = {}
    for job in selected:
        name = job.get("rebuild_from", job["native"])
        sha = job.get("input_sha256", job.get("sha256"))
        require(requirements.setdefault(name, sha) == sha, "Source collision")
    files, archives = {}, []
    for p in root.rglob("*"):
        if p.is_symlink() or not p.is_file():
            continue
        if p.name in requirements and p.name not in files and digest(p) == requirements[p.name]:
            files[p.name] = p
        if p.suffix.lower() == ".zip":
            archives.append(p)
    for archive in archives:
        if len(files) == len(requirements):
            break
        if not zipfile.is_zipfile(archive):
            continue
        with zipfile.ZipFile(archive) as z:
            for m in z.infolist():
                name = Path(m.filename).name
                if name in files or name not in requirements or not (0 < m.file_size < 500_000_000):
                    continue
                with z.open(m) as f:
                    if hash_stream(f) != requirements[name]:
                        continue
                dst = work / name
                with z.open(m) as src, dst.open("xb") as out:
                    shutil.copyfileobj(src, out, 1 << 20)
                require(digest(dst) == requirements[name], "Input changed " + name)
                files[name] = dst
    missing = sorted(set(requirements) - set(files))
    require(not missing, "Missing or wrong checksum: " + ", ".join(missing))
    return files


def inspect(blender, native, worker, job_file, temporary):
    cmd = [blender, "-b", "-t", "2", "--factory-startup", "--disable-autoexec",
           str(native), "--python-exit-code", "1", "--python", str(worker),
           "--", "--mode", "preflight", "--job", str(job_file)]
    result = subprocess.run(cmd, cwd=temporary, capture_output=True, text=True,
                            timeout=1800, errors="replace")
    rows = [s[12:] for s in result.stdout.splitlines() if s.startswith("SPACE_CHECK ")]
    if result.returncode or len(rows) != 1:
        raise RuntimeError("Preflight failed for " + native.name + "\n" +
                           result.stdout[-1800:] + result.stderr[-700:])
    return json.loads(rows[0])


def prepare_one(job, native, out, blender, temp):
    digest_native = digest(native)
    require(digest_native == job["sha256"], "Native identity changed")
    with tempfile.TemporaryDirectory(dir=temp) as name:
        stage = Path(name)
        copy = stage / native.name
        shutil.copyfile(native, copy)
        worker = stage / "worker.py"
        shutil.copyfile(BASE / "worker.py", worker)
        record = stage / "job.json"
        save(record, job)
        job["signature"] = inspect(blender, copy, worker, record, stage)
        save(record, job)
        require(inspect(blender, copy, worker, record, stage) == job["signature"],
                "Scene changed on clean reopen")
        sums = {p.name: digest(p) for p in [copy, worker, record]}
        require(sums[copy.name] == digest_native, "Source changed during inspection")
        receipt = stage / "SHA256SUMS.txt"
        receipt.write_text("".join(h + "  " + p + "\n" for p,h in sums.items()), encoding="ascii")
        dst = out / (job["id"] + ".zip")
        partial = dst.with_suffix(".zip.part")
        with zipfile.ZipFile(partial, "x", compression=zipfile.ZIP_STORED) as bundle:
            for p in [copy, worker, record, receipt]:
                bundle.write(p, p.name)
        with zipfile.ZipFile(partial) as bundle:
            for path, expected in sums.items():
                with bundle.open(path) as file:
                    require(hash_stream(file) == expected, "Packed source mismatch")
        partial.rename(dst)
        return dict(id=job["id"], file=dst.name, sha256=digest(dst), native=digest_native,
                    frames=job["frames"], fps=24, verified=True, rendered=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--shot", action="append")
    options = parser.parse_args()
    all_jobs = read(BASE / "shots.json")["jobs"]
    totals = check_plan(all_jobs)
    jobs = [j for j in all_jobs if not options.shot or j["id"] in options.shot]
    require(not options.shot or len(jobs) == len(set(options.shot)), "Unknown shot ID")
    if options.list:
        print(totals)
        for job in jobs:
            print(job["id"], job["frames"], job.get("rebuild_from", job["native"]))
        return
    require(options.inputs and options.inputs.is_dir() and options.out, "Provide --inputs and --out")
    root, out = options.inputs.resolve(), options.out.resolve()
    require(not out.exists() and root not in out.parents, "Choose a new output outside the input folder")
    blender = shutil.which(os.getenv("BLENDER", "blender"))
    require(blender, "Cannot locate Blender")
    version = subprocess.check_output([blender, "--version"], text=True).splitlines()[0]
    require(version.split()[:2] == ["Blender","4.3.2"], "Use the checked Blender 4.3.2 build")
    out.mkdir(parents=True)
    receipts = []
    with tempfile.TemporaryDirectory(dir=out.parent) as folder:
        work = Path(folder)
        inputs = gather(root, work, jobs)
        changing = [j for j in jobs if "rebuild_from" in j]
        if changing:
            originals = work / "originals"
            originals.mkdir()
            for job in changing:
                src = job["rebuild_from"]
                shutil.copyfile(inputs[src], originals / src)
            rebuilt = work / "rebuilt"
            subprocess.run([sys.executable, str(BASE / "first_three.py"), str(originals),
                            str(rebuilt), *[j["id"] for j in changing]], check=True)
            for job in changing:
                native = rebuilt / job["native"]
                report = read(native.with_suffix(".json"))
                require(report["reopened"] and report["source_sha256"] == job["input_sha256"]
                        and report["output_sha256"] == digest(native), "Rebuild not verified")
                job["sha256"] = report["output_sha256"]
                inputs[job["native"]] = native
        for job in jobs:
            receipts.append(prepare_one(job, inputs[job["native"]], out, blender, work))
            save(out / "progress.json", receipts)
    save(out / "complete.json", {"blender": version, "jobs": receipts, "visual_approval": False})
    print("Verified", len(receipts), "private job bundles. No render started.")


if __name__ == "__main__":
    main()
