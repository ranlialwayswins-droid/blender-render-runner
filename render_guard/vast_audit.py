"""GET-only snapshot for one known Vast contract in the authenticated account.

Example from the repo root with a dedicated VAST_AUDIT_KEY supplied by a secret store
    python3 -B render_guard/vast_audit.py --instance-id 12345678 --start 2026-12-01 --end 2026-12-20

    python3 -B render_guard/vast_audit.py --inventory-only

Inventory-only mode uses list permission alone, prints counts without IDs, and
returns 0 if the snapshot is empty or 1 if any instance remains.
For a contract check use instance-list and charges read permissions only. Both dates are inclusive UTC.
Re-run after posting and check the account and dates against the original receipt.
This cannot certify the account owner, final settlement, other rentals, separate
volumes or serverless bills. Never use this as authorization to launch or delete.

Exit 0 means absent at lookup and an amount was observed for this contract.
Exit 1 means listed or no matching charge yet. Exit 2 means invalid configuration.
Exit 3 means incomplete API data or a failed read. No raw HTTP output is logged.

https://docs.vast.ai/api-reference/instances/show-instances
https://docs.vast.ai/api-reference/billing/show-charges
"""
import argparse
from datetime import date, datetime, timezone
from decimal import Decimal
import http.client
import json
import os
import re
import sys
from urllib.parse import urlencode

HOST = "console.vast.ai"
INVENTORY = "/api/v1/instances/"
CHARGES = "/api/v0/charges"
MAX_BYTES = 8 * 1024 * 1024
MAX_PAGES = 1000
STATES = {"running", "loading", "created", "exited", "offline", "stopped",
          "unknown", "unloaded", "starting", "paused", "suspended"}


class Incomplete(Exception):
    """Do not expose request data or provider error messages."""


READ_ERRORS = (Incomplete, OSError, http.client.HTTPException, ValueError,
               ArithmeticError, RecursionError)


def check(condition):
    if not condition:
        raise Incomplete()


def unique_object(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs))
    return obj


def get_json(key, path, params):
    # Fixed origin and routes. HTTPSConnection follows no redirects or proxy env vars.
    check(path in (INVENTORY, CHARGES))
    conn = http.client.HTTPSConnection(HOST, timeout=15)
    try:
        conn.request("GET", path + "?" + urlencode(params), headers={
            "Authorization": "Bearer " + key, "Accept": "application/json"})
        response = conn.getresponse()
        check(response.status == 200)
        raw = response.read(MAX_BYTES + 1)
        check(len(raw) <= MAX_BYTES)
        if response.getheader("Content-Length") is not None:
            check(int(response.getheader("Content-Length")) == len(raw))
        return json.loads(raw, parse_float=Decimal, object_pairs_hook=unique_object)
    finally:
        conn.close()


def pages(fetch, path, query):
    if path == INVENTORY:
        field, count, total, limit = "instances", "instances_found", "total_instances", 25
    else:
        field, count, total, limit = "results", "count", "total", 500
    query = dict(query, limit=limit)
    expected, seen, cursors = None, 0, set()
    for _ in range(MAX_PAGES):
        data = fetch(path, query.copy())
        check(isinstance(data, dict) and data.get("success") is True)
        rows = data.get(field)
        check(isinstance(rows, list) and len(rows) <= limit)
        check(type(data.get(count)) is int and data[count] == len(rows))
        check(type(data.get(total)) is int and data[total] >= 0)
        if expected is None:
            expected = data[total]
        seen += len(rows)
        check(expected == data[total] and seen <= expected and "next_token" in data)
        for row in rows:
            check(isinstance(row, dict))
            yield row
        cursor = data["next_token"]
        if cursor is None:
            check(seen == expected)
            return
        check(rows and seen < expected and isinstance(cursor, str)
              and 0 < len(cursor) <= 4096 and cursor not in cursors)
        cursors.add(cursor)
        query["after_token"] = cursor
    raise Incomplete()


def safe_status(row):
    value = row.get("actual_status")
    return value if isinstance(value, str) and value in STATES else "other"


def inventory_counts(fetch):
    result = {"mode": "inventory_only", "charges": "not_queried"}
    ids, counts = set(), {}
    try:
        for row in pages(fetch, INVENTORY, {"select_cols": '["id","actual_status"]'}):
            value = row.get("id")
            check(type(value) is int and value > 0 and value not in ids)
            ids.add(value)
            status = safe_status(row)
            counts[status] = counts.get(status, 0) + 1
    except READ_ERRORS:
        return dict(result, state="incomplete"), 3
    return dict(result, state="snapshot", count=len(ids), by_status=counts), int(bool(ids))


def inventory(fetch, instance_id):
    query = {
        "select_cols": '["id","actual_status"]',
        "select_filters": json.dumps({"id": {"eq": instance_id}}),
    }
    status = None
    for row in pages(fetch, INVENTORY, query):
        check(type(row.get("id")) is int and row["id"] == instance_id and status is None)
        status = safe_status(row)
    if status is None:
        return {"state": "absent_at_lookup"}
    return {"state": "listed", "actual_status": status}


def charges(fetch, instance_id, start, end):
    filters = {"day": {"gte": start, "lte": end}, "type": {"in": ["instance"]}}
    query = {"select_filters": json.dumps(filters), "format": "table"}
    target, amount, sources = f"instance-{instance_id}", None, set()
    for row in pages(fetch, CHARGES, query):
        source = row.get("source")
        check(row.get("type") == "instance" and isinstance(source, str)
              and re.fullmatch(r"instance-[1-9][0-9]*", source))
        # Vast describes one aggregate per contract. Repeats can indicate page drift.
        check(source not in sources)
        sources.add(source)
        check(type(row.get("start")) is int and type(row.get("end")) is int
              and start <= row["start"] <= row["end"] <= end + 1 and row["start"] <= end)
        check(type(row.get("amount")) in (int, Decimal))
        value = Decimal(row["amount"])
        check(value.is_finite() and abs(value.adjusted()) <= 100
              and len(value.as_tuple().digits) <= 100)
        if source == target:
            # Nested items are a breakdown of the parent, never additional spend.
            amount = format(value, "f")
    if amount is None:
        return {"state": "no_matching_charge", "observed_usd": None}
    return {"state": "observed_for_window", "observed_usd": amount}


def audit(fetch, instance_id, start, end):
    result = {"instance_id": instance_id, "start_utc": start.isoformat(),
              "end_utc": end.isoformat(), "settlement": "unverified"}
    first = (start - date(1970, 1, 1)).days * 86400
    last = (end - date(1970, 1, 1)).days * 86400 + 86399
    # Report a listed instance even when the token lacks billing access and vice versa.
    for kind, read, args in [("inventory", inventory, ()), ("charges", charges, (first, last))]:
        try:
            result[kind] = read(fetch, instance_id, *args)
        except READ_ERRORS:
            result[kind] = {"state": "incomplete"}
    inv, bill = result["inventory"]["state"], result["charges"]["state"]
    code = 3 if "incomplete" in (inv, bill) else int(
        inv != "absent_at_lookup" or bill != "observed_for_window")
    return result, code


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        # Avoid echoing invalid arguments, including credentials supplied by mistake.
        self.exit(2, "Invalid arguments. Use --help. Supply the key only via VAST_AUDIT_KEY.\n")


def main(argv=None):
    parser = SafeParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                        allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inventory-only", action="store_true")
    mode.add_argument("--instance-id", type=int)
    parser.add_argument("--start", type=date.fromisoformat, metavar="YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, metavar="YYYY-MM-DD")
    args = parser.parse_args(argv)
    if args.inventory_only:
        if args.start or args.end:
            parser.error("")
    elif (args.instance_id <= 0 or not args.start or not args.end
          or not date(1970, 1, 1) <= args.start <= args.end):
        parser.error("")
    key = os.environ.get("VAST_AUDIT_KEY", "")
    if not re.fullmatch(r"[!-~]{1,4096}", key):
        print("Missing or malformed VAST_AUDIT_KEY.", file=sys.stderr)
        return 2
    def fetch(path, params):
        return get_json(key, path, params)

    if args.inventory_only:
        result, code = inventory_counts(fetch)
    else:
        result, code = audit(fetch, args.instance_id, args.start, args.end)
    result["snapshot_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
