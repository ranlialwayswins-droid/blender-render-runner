"""Supervision tests use byte fixtures only. No Blender, cloud or network calls."""
import hashlib
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import pilot

class Control(unittest.TestCase):
    def simulate(self, seconds=6, ok=True, tamper=False):
        steps=[]
        def run(cmd, timeout):
            self.assertGreater(timeout,0)
            path=Path(cmd[cmd.index("--output")+1])
            mode=cmd[cmd.index("--mode")+1]
            steps.append(mode)
            result=[("APOLLO_DEVICE",{"type":"OPTIX"})]
            if mode=="clip":
                self.assertIn("--resume",cmd)
                result.append(("APOLLO_RESUMED",{"frame":60}))
            for k in ([60] if mode=="proof" else [i for i in range(1,121) if i!=60]):
                data=f"synthetic{k}".encode()
                (path/("fuel-%04d.png"%k)).write_bytes(data)
                result.append(("APOLLO_FRAME",{"frame":k,"seconds":seconds,
                                "sha256":hashlib.sha256(data).hexdigest()}))
            if mode=="clip":
                if tamper:
                    (path/"fuel-0050.png").write_bytes(b"broken")
                result.append(("APOLLO_COMPLETE",{"verified":120,"rendered":119}))
            return result
        def ack(p,t):
            self.assertLessEqual(t,20)
            steps.append("return")
            return pilot.sha(p) if ok else ""
        with tempfile.TemporaryDirectory() as work,patch.object(pilot,"check_source",return_value=[]),patch.object(pilot,"start",run):
            hashes=pilot.run("fixture",Path(work)/"output",int(time.time())+1500,ack)
            self.assertEqual(len(hashes),120)
            self.assertEqual(steps,["proof","return","clip"])
    def test_reuse(self):
        self.simulate()
    def test_proof_too_slow(self):
        with self.assertRaisesRegex(RuntimeError,"insufficient time"):
            self.simulate(seconds=16)
    def test_wrong_ack(self):
        with self.assertRaisesRegex(RuntimeError,"unverified proof"):
            self.simulate(ok=False)
    def test_wrong_frame(self):
        with self.assertRaisesRegex(RuntimeError,"integrity"):
            self.simulate(tamper=True)
    def test_expired_and_extended(self):
        for s in (-1,1900):
            with self.assertRaisesRegex(RuntimeError,"remaining time"):
                pilot.run("a","b",int(time.time())+s,lambda p,t:None)
    def test_process_timeout(self):
        with self.assertRaises(pilot.subprocess.TimeoutExpired):
            pilot.start(["/bin/sleep","5"],.08)

