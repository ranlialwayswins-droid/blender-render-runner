"""Offline tests. No Blender render, GPU API or network access."""
import ast
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib


spec = importlib.util.spec_from_file_location("apollo_worker", Path(__file__).with_name("apollo_worker.py"))
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def fixture():
    header = struct.pack(">IIBBBBB", 1920, 1080, 16, 2, 0, 0, 0)
    zeros = zlib.compress(bytes((1920 * 6 + 1) * 1080), 1)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zeros) + chunk(b"IEND", b"")


class TestApollo(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.flags = ["--output", str(self.root), "--deadline-utc", str(int(time.time()) + 3600)]

    def test_defaults_and_explicit_ranges(self):
        self.assertEqual(worker.parse([]).frames, ())
        self.assertEqual(worker.parse(self.flags+["--mode", "proof"]).frames, [60])
        for flags in [[], ["--mode","clip"], ["--mode","clip","--first","0","--last","120"],
                      ["--mode","proof","--frame","121"], ["--mode","clip","--first","2","--last","1"]]:
            with self.assertRaises(RuntimeError):
                worker.parse(self.flags + flags)
        args = worker.parse(self.flags+["--mode","clip","--first","1","--last","120"])
        self.assertEqual(len(args.frames),120)
        self.assertEqual(list(worker.TIMES), [16 + i*1.25 for i in range(120)])

    def test_optimization_safe(self):
        code = Path(worker.__file__).read_text()
        self.assertFalse(any(isinstance(n,ast.Assert) for n in ast.walk(ast.parse(code))))
        compiled = compile(code, "apollo_worker.py", "exec", optimize=2)
        run = next(c for c in compiled.co_consts if getattr(c,"co_name",None)=="run")
        self.assertIn("ops",run.co_names)

    def test_expired_before_device(self):
        args = worker.parse(["--mode","proof","--output",str(self.root),"--deadline-utc","123"])
        with self.assertRaisesRegex(RuntimeError,"deadline"):
            worker.run(None, args)

    def test_rejects_unavailable_or_multiple_optix(self):
        for backends in [["CPU"],["CUDA","OPTIX","OPTIX"]]:
            prefs = SimpleNamespace(devices=[SimpleNamespace(type=d) for d in backends], refresh_devices=lambda:None)
            b = SimpleNamespace(context=SimpleNamespace(preferences=SimpleNamespace(
                addons={"cycles": SimpleNamespace(preferences=prefs)})))
            with self.assertRaisesRegex(RuntimeError,"OptiX"):
                worker.optix(b,None)

    def test_no_render_on_preflight(self):
        s = SimpleNamespace(camera=SimpleNamespace(name="CAM_Hero"),name="AP-V8-DIAG-FUEL")
        with patch.object(worker,"preflight",return_value=s), patch.object(worker,"emit"), patch.object(worker,"optix") as device:
            worker.run(None, worker.parse([]))
            device.assert_not_called()
            self.assertEqual(list(self.root.iterdir()),[])

    def test_resume_integrity(self):
        file, sidecar = self.root/"fuel-0060.png", self.root/"fuel-0060.json"
        self.assertFalse(worker.checkpoint(file,sidecar,60))
        file.write_bytes(fixture())
        with self.assertRaises(RuntimeError):
            worker.checkpoint(file,sidecar,60)
        sha = worker.verify_png(file)
        sidecar.write_text(json.dumps(worker.receipt(60,sha)))
        self.assertTrue(worker.checkpoint(file,sidecar,60))
        with self.assertRaises(RuntimeError):
            worker.checkpoint(file,sidecar,61)
        damaged = bytearray(file.read_bytes())
        damaged[47] ^= 1
        file.write_bytes(damaged)
        with self.assertRaises(RuntimeError):
            worker.checkpoint(file,sidecar,60)

    def test_mock_writer_and_resume(self):
        s = SimpleNamespace(camera=SimpleNamespace(name="CAM_Hero"),name="AP-V8-DIAG-FUEL",render=SimpleNamespace())
        events = []
        def synthetic(**kwargs):
            events.append(kwargs)
            Path(s.render.filepath).write_bytes(fixture())
            return {"FINISHED"}
        bpy = SimpleNamespace(ops=SimpleNamespace(render=SimpleNamespace(render=synthetic)))
        args = worker.parse(self.flags+["--mode","clip","--first","10","--last","11"])
        with patch.object(worker,"preflight",return_value=s), patch.object(worker,"emit"), \
                patch.object(worker,"place"), patch.object(worker,"optix") as device:
            worker.run(bpy,args)
            self.assertEqual(len(events),2)
            self.assertEqual(device.call_count,1)
            with self.assertRaises(RuntimeError):
                worker.run(bpy,args)
            args.resume = True
            worker.run(bpy,args)
            self.assertEqual(len(events),2)
            self.assertEqual(device.call_count,1)
            self.assertEqual(sorted(p.name for p in self.root.glob("*.png")),["fuel-0010.png","fuel-0011.png"])


if __name__ == "__main__":
    unittest.main()
