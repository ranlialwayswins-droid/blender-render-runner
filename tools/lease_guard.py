"""Offline eligibility gate. This module never submits a rental or reads secrets."""
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
import hashlib
import re
import sqlite3

class Denied(RuntimeError):
    pass

@dataclass(frozen=True)
class Quote:
    offer: str
    provider: str
    currency: str
    billing_mode: str
    gpu_model: str
    gpu_count: int
    hourly: Decimal
    disk_gb: int
    storage_hourly: Decimal
    ingress_per_gb: Decimal
    egress_per_gb: Decimal
    observed_at: datetime

@dataclass(frozen=True)
class Approval:
    pilot: str
    handoff_sha256: str
    quote: Quote
    max_hourly: Decimal
    deadline: datetime
    approval_expires: datetime

@dataclass(frozen=True)
class Cleanup:
    pilot: str
    provider: str
    handoff_sha256: str
    deadline: datetime
    heartbeat: datetime
    armed: bool
    independent: bool
    run_id: str

def _utc(t):
    if not isinstance(t, datetime) or t.tzinfo is None or t.utcoffset() != timezone.utc.utcoffset(t):
        raise Denied("UTC datetime required")
    return t

def _text(v):
    return isinstance(v, str) and bool(v.strip())

class SQLiteLedger:
    """A dedicated pilot ledger on persistent local disk; no auto-creation on use.

    Provision once offline with create_new(); do not restore/rotate it while a
    pilot could be leased. A shared deployment must use a reliable persistent
    filesystem with SQLite locking or a transactional central ledger instead.
    Commit precedes any return; never release a slot after an ambiguous submit.
    """
    def __init__(self, path):
        self.path = Path(path)
        if not self.path.is_absolute():
            raise Denied("absolute persistent ledger path required")

    @classmethod
    def create_new(cls, path):
        ledger = cls(path)
        with ledger.path.open("xb"):
            pass
        with closing(ledger._connect()) as conn:
            conn.execute("CREATE TABLE singleton (slot INTEGER PRIMARY KEY CHECK(slot=1), pilot TEXT NOT NULL, handoff TEXT NOT NULL, admitted TEXT NOT NULL)")
        return ledger

    def _connect(self):
        c = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=3, isolation_level=None)
        c.execute("PRAGMA synchronous=FULL")
        return c

    def claim(self, pilot, handoff, now):
        with closing(self._connect()) as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute("INSERT INTO singleton VALUES (1, ?, ?, ?)", (pilot, handoff, now.isoformat()))
                conn.commit()
                return True
            except sqlite3.IntegrityError:
                conn.rollback()
                return False

def claim_single_pilot(approval: Approval, live: Quote, handoff: bytes,
                       verify_cleanup: Callable[[str], Cleanup],
                       clock: Callable[[], datetime], ledger: SQLiteLedger) -> None:
    """Return None only after a durable, exclusive claim; Denied otherwise.

    The approval/quote must originate from trusted adapters. verify_cleanup must
    independently read the already-armed external cleanup state (no caller-
    supplied boolean or unverified blob transported as a production receipt).
    This offline gate takes no network action itself. A claimed slot is never
    reusable, including on crash, timeout, or a missing provider receipt.
    """
    try:
        now = _utc(clock())
        if not isinstance(handoff, bytes):
            raise Denied("handoff must be exact bytes")
        digest = hashlib.sha256(handoff).hexdigest()
        if not _text(approval.pilot) or not re.fullmatch("[0-9a-f]{64}", approval.handoff_sha256) or digest != approval.handoff_sha256:
            raise Denied("handoff identity/hash mismatch")
        expiry, deadline = _utc(approval.approval_expires), _utc(approval.deadline)
        if now >= expiry or not 0 < (deadline - now).total_seconds() <= 3600:
            raise Denied("approval or bounded deadline invalid")
        if live.provider != "vast.ai" or live.billing_mode != "ondemand" or live.currency != "USD" or type(live.gpu_count) is not int or live.gpu_count != 1:
            raise Denied("incorrect provider/billing/currency/GPU count")
        if not _text(live.offer) or not _text(live.gpu_model) or type(live.disk_gb) is not int or live.disk_gb <= 0:
            raise Denied("invalid offer, GPU model or disk")
        def priced(q):
            return (q.offer,q.provider,q.currency,q.billing_mode,q.gpu_model,q.gpu_count,
                    q.hourly,q.disk_gb,q.storage_hourly,q.ingress_per_gb,q.egress_per_gb)
        quoted = _utc(live.observed_at)
        approved_quote_time = _utc(approval.quote.observed_at)
        if not 0 <= (now - quoted).total_seconds() <= 60 or approved_quote_time > now or priced(live) != priced(approval.quote):
            raise Denied("stale or changed quote")
        amounts = (live.hourly,live.storage_hourly,live.ingress_per_gb,live.egress_per_gb,approval.max_hourly)
        if not all(isinstance(v, Decimal) and v.is_finite() and v >= 0 for v in amounts):
            raise Denied("invalid quote/rate cap amount")
        if live.hourly <= 0 or live.hourly + live.storage_hourly > approval.max_hourly:
            raise Denied("hourly cap exceeded")
        receipt = verify_cleanup(approval.pilot)
        check = _utc(clock())
        if check < now or check >= expiry or check >= deadline or not 0 <= (check - quoted).total_seconds() <= 60:
            raise Denied("eligibility expired during independent verification")
        if (not isinstance(receipt, Cleanup) or receipt.armed is not True or receipt.independent is not True
            or not _text(receipt.run_id) or receipt.pilot != approval.pilot or receipt.provider != live.provider
            or receipt.handoff_sha256 != digest or _utc(receipt.deadline) != deadline
            or not 0 <= (check - _utc(receipt.heartbeat)).total_seconds() <= 60):
            raise Denied("independent cleanup evidence missing, stale or mismatched")
        if not ledger.claim(approval.pilot, digest, check):
            raise Denied("single-pilot slot already spent")
        committed = _utc(clock())
        if (committed < check or committed >= expiry or committed >= deadline
            or (committed - quoted).total_seconds() > 60
            or (committed - _utc(receipt.heartbeat)).total_seconds() > 60):
            raise Denied("eligibility expired during durable claim; slot spent")
    except Denied:
        raise
    except Exception as exc:
        raise Denied("lease gate unavailable or invalid") from exc

