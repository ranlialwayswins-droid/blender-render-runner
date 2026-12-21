import hashlib, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from lease_guard import *

class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"pilot.sqlite"
        self.db=SQLiteLedger.create_new(self.path)
        self.now=datetime(2027,1,1,tzinfo=timezone.utc)
        self.bundle=b"approved handoff"
        self.digest=hashlib.sha256(self.bundle).hexdigest()
        self.q=Quote("123","vast.ai","USD","ondemand","RTX 4090",1,Decimal(".50"),
                    20,Decimal(".01"),Decimal(".01"),Decimal(".02"),self.now)
        self.a=Approval("one",self.digest,self.q,Decimal(".51"),self.now+timedelta(minutes=20),self.now+timedelta(minutes=2))
        self.r=Cleanup("one","vast.ai",self.digest,self.a.deadline,self.now,True,True,"external-123")

    def go(self, **kw):
        args=dict(approval=self.a, live=self.q, handoff=self.bundle,
                  verify_cleanup=lambda _: self.r, clock=lambda: self.now, ledger=SQLiteLedger(self.path))
        args.update(kw)
        return claim_single_pilot(**args)

    def test_success_and_new_process_connection_replay(self):
        self.assertIsNone(self.go())
        with self.assertRaises(Denied):
            self.go()
        with self.assertRaises(Denied):
            self.go(approval=replace(self.a,pilot="alternate"),
                    verify_cleanup=lambda _: replace(self.r,pilot="alternate"))

    def test_concurrent_exactly_one(self):
        def run(i):
            try:
                self.go()
                return 1
            except Denied:
                return 0
        with ThreadPoolExecutor(max_workers=6) as pool:
            self.assertEqual(sum(pool.map(run,range(6))),1)

    def test_bad_quote_and_cap(self):
        for q in [replace(self.q, offer="2"), replace(self.q, gpu_count=2),
                  replace(self.q, gpu_count=True), replace(self.q, hourly=Decimal("NaN")),
                  replace(self.q, egress_per_gb=Decimal(".50")),
                  replace(self.q, observed_at=self.now-timedelta(seconds=61))]:
            with self.assertRaises(Denied):
                self.go(live=q)
        with self.assertRaises(Denied):
            self.go(approval=replace(self.a,max_hourly=Decimal(".50")))
        self.assertIsNone(self.go())

    def test_bad_cleanup(self):
        for receipt in [None,replace(self.r,armed=False),replace(self.r,independent=False),
                        replace(self.r,heartbeat=self.now-timedelta(seconds=61)), replace(self.r,heartbeat=self.now+timedelta(seconds=1)),
                        replace(self.r,deadline=self.r.deadline+timedelta(seconds=1)),
                        replace(self.r,handoff_sha256="a"*64),replace(self.r,run_id="")]:
            with self.assertRaises(Denied):
                self.go(verify_cleanup=lambda _: receipt)
        with self.assertRaises(Denied):
            self.go(verify_cleanup=lambda _: (_ for _ in ()).throw(RuntimeError()))
        self.assertIsNone(self.go())

    def test_deadline_during_commit_burns_slot(self):
        times=iter([self.now,self.now,self.a.deadline])
        with self.assertRaisesRegex(Denied,"slot spent"):
            self.go(clock=lambda: next(times))
        with self.assertRaisesRegex(Denied,"already spent"):
            self.go()

    def test_handoff_and_time_and_missing_ledger(self):
        with self.assertRaises(Denied):
            self.go(handoff=b"changed")
        with self.assertRaises(Denied):
            self.go(clock=lambda: self.a.deadline)
        times=iter([self.now,self.now+timedelta(seconds=61)])
        with self.assertRaises(Denied):
            self.go(clock=lambda: next(times))
        with self.assertRaises(Denied):
            self.go(ledger=SQLiteLedger(self.path.with_name("absent.sqlite")))
        self.assertIsNone(self.go())

if __name__ == "__main__":
    unittest.main()

