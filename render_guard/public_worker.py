# Run only in the pinned Blender runtime. Secrets are scoped object URLs in
# the process environment, never command-line args or printed. Frame proof
# verification is external and returns a digest for the bytes it retrieved.
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from zipfile import ZipFile

HEX=re.compile(r"[0-9a-f]{64}")
INPUT={"scene.blend":"2b260448a46edc192c59064adb697424bdfaa8c7b19ea4554d29e7a9f60a012e",
       "apollo_worker.py":"530a6485814d5cde0d333714dc3bf6bdca72e0e94713571d262139c278d1a864",
       "pilot.py":"c0dbb4ca6e940b9c88ecbe2b9a77a79ddde4f1f01563b2e96f37b98b4c500bb5"}
def require(ok):
    if not ok:
        raise RuntimeError("validation failed")
def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
def net(method,url,body,headers,timeout):
    p=urlsplit(url)
    require(p.scheme=="https" and p.hostname and not p.username and not p.password and not p.fragment and p.port in (None,443))
    conn=http.client.HTTPSConnection(p.hostname,443,timeout=timeout)
    try:
        conn.request(method,p.path+("?"+p.query if p.query else ""),body=body,headers=headers)
        resp=conn.getresponse()
        return resp.status,resp.read(1_300_001)
    finally:
        conn.close()
def upload(url,path,kind,timeout,maxbytes):
    require(0<path.stat().st_size<=maxbytes)
    with path.open("rb") as body:
        status,_=net("PUT",url,body,{"Content-Length":str(path.stat().st_size),
          "Content-Type":kind,"x-ms-blob-type":"BlockBlob","x-ms-version":"2021-12-02","If-None-Match":"*"},timeout)
    require(status==201)
def run():
    deadline=int(os.environ["APOLLO_RELEASE_EPOCH"])
    require(140<deadline-time.time()<=1800)
    limit=lambda seconds: max(0.1,min(seconds,deadline-time.time()-2))
    stage="input"
    started=time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="apollo-private-") as x:
            root=Path(x)
            code=Path("/usr/bin/python3")
            require(code.is_file())
            status,data=net("GET",os.environ["APOLLO_INPUT"],None,{},limit(15))
            require(status==200 and 1<=len(data)<=1_300_000)
            kit=root/"kit.zip";kit.write_bytes(data)
            with ZipFile(kit) as z:
                require(len(z.namelist())==len(INPUT) and set(z.namelist())==set(INPUT))
                for name,check in INPUT.items():
                    i=z.getinfo(name)
                    require(0<i.file_size<=1_000_000)
                    f=root/name;f.write_bytes(z.read(i))
                    require(digest(f)==check)
            stage="proof-and-render"
            import importlib.util
            spec=importlib.util.spec_from_file_location("pilot",root/"pilot.py")
            pilot=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(pilot)
            def proof_receiver(path,timeout):
                t=time.monotonic()
                upload(os.environ["APOLLO_PROOF"],path,"image/png",min(timeout,limit(12)),28_000_000)
                timeout-=time.monotonic()-t
                require(timeout>0)
                # The receiver is pre-bound to its read capability. It does
                # not receive the PNG or digest in the request.
                receipt=os.environ["APOLLO_PROOF_RECEIPT"]
                status,data=net("GET",os.environ["APOLLO_PROOF_VERIFY"],None,{"Authorization":"Bearer "+receipt},min(timeout,limit(10)))
                require(status==200 and len(data)<2048)
                got=json.loads(data).get("sha256","")
                require(type(got) is str and HEX.fullmatch(got))
                return got
            frames=root/"frames"
            render_start=time.monotonic()
            hashes=pilot.run(root/"scene.blend",frames,deadline,proof_receiver,worker=root/"apollo_worker.py")
            render_seconds=round(time.monotonic()-render_start,3)
            require(set(hashes)==set(range(1,121)))
            stage="encode"
            video=root/"Apollo13-Fuel-Cell-R5.mp4"
            subprocess.run(["ffmpeg","-nostdin","-v","error","-framerate","24","-start_number","1","-i",str(frames/"fuel-%04d.png"),
                            "-frames:v","120","-c:v","libx264","-crf","17","-pix_fmt","yuv420p","-movflags","+faststart",str(video)],
                           capture_output=True,check=True,timeout=limit(50))
            probe=subprocess.check_output(["ffprobe","-v","error","-count_frames","-show_streams","-show_format","-of","json",str(video)],timeout=limit(15))
            meta=json.loads(probe)
            require(len(meta["streams"])==1)
            s=meta["streams"][0]
            require((s["width"],s["height"],s["nb_read_frames"],s["avg_frame_rate"])==(1920,1080,"120","24/1") and float(meta["format"]["duration"])==5.0)
            sha=digest(video)
            stage="upload"
            upload(os.environ["APOLLO_MOVIE"],video,"video/mp4",limit(25),80_000_000)
            stage="report"
            receipt=os.environ["APOLLO_REPORT_RECEIPT"]
            result={"state":"uploaded","sha256":sha,"bytes":video.stat().st_size,"frames":120,"fps":24,"render_seconds":render_seconds,"worker_seconds":round(time.monotonic()-started,3)}
            status,_=net("POST",os.environ["APOLLO_REPORT"],json.dumps(result).encode(),{"Authorization":"Bearer "+receipt,"Content-Type":"application/json"},limit(5))
            require(status in (200,201))
            print("APOLLO_PRIVATE_UPLOAD_COMPLETE",flush=True)
    except Exception:
        print("APOLLO_STOP",stage,flush=True)
        raise SystemExit(1)
if __name__=="__main__":
    run()
