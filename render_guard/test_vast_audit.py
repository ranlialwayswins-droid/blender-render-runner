"""All provider responses are offline fixtures. No network or credentials required."""
from contextlib import redirect_stdout, redirect_stderr
from datetime import date
from decimal import Decimal
from io import StringIO
import json
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

if __package__:
    from . import vast_audit as va
else:
    import vast_audit as va


DAY = date(2026, 1, 1)
ARGS = ["--instance-id", "123", "--start", str(DAY), "--end", str(DAY)]


def inventory(*rows, total=None, token=None):
    return dict(success=True, instances=list(rows), instances_found=len(rows),
                total_instances=len(rows) if total is None else total, next_token=token)


def bill(*rows, total=None, token=None):
    return dict(success=True, results=list(rows), count=len(rows),
                total=len(rows) if total is None else total, next_token=token)


def entry(number, amount="0.0034567"):
    return dict(source=f"instance-{number}", start=1767225600, end=1767311999,
                type="instance", amount=Decimal(amount), items=[dict(amount=10)])


class AuditTests(unittest.TestCase):
    def run_audit(self, *pages):
        self.fetch = Mock(side_effect=pages)
        return va.audit(self.fetch, 123, DAY, DAY)

    def test_exact_id_utc_pagination_and_no_double_count(self):
        report, code = self.run_audit(inventory(), bill(entry(1234), total=2, token="+token="),
                                      bill(entry(123), total=2))
        self.assertEqual(code, 0)
        self.assertEqual(report["charges"]["observed_usd"], "0.0034567")
        self.assertEqual(report["settlement"], "unverified")
        calls = [call.args for call in self.fetch.call_args_list]
        self.assertEqual([a for a, b in calls], [va.INVENTORY, va.CHARGES, va.CHARGES])
        self.assertEqual(json.loads(calls[0][1]["select_filters"]), {"id": {"eq": 123}})
        self.assertEqual(json.loads(calls[1][1]["select_filters"]),
                         {"day": {"gte": 1767225600, "lte": 1767311999},
                          "type": {"in": ["instance"]}})
        self.assertEqual(calls[2][1]["after_token"], "+token=")
        self.assertEqual(calls[2][1]["format"], "table")

    def test_no_matching_row_is_not_zero(self):
        report, code = self.run_audit(inventory(), bill(entry(1234)))
        self.assertEqual(code, 1)
        self.assertIsNone(report["charges"]["observed_usd"])

    def test_stopped_instance_still_listed(self):
        report, code = self.run_audit(inventory(dict(id=123, actual_status="stopped")),
                                      bill(entry(123)))
        self.assertEqual(code, 1)
        self.assertEqual(report["inventory"]["state"], "listed")

    def test_partial_or_malformed_charges_never_print_amount(self):
        first = bill(entry(123), total=3, token="cursor")
        for pages in [
            [first, TimeoutError("sensitive")],
            [first, bill(entry(1), total=3, token="cursor")],
            [first, bill(entry(1), total=2)],
            [first, bill(entry(1), total=3)],
            [bill(entry(123), entry(123))],
            [dict(bill(entry(123)), count=2)],
            [dict(bill(), success=False)],
            [bill(dict(entry(123), source=None))],
            [bill(dict(entry(123), amount=True))],
            [bill(dict(entry(123), start=0))],
            [bill(entry(123, "NaN"))],
            [bill(dict(entry(123), type="volume"))],
        ]:
            with self.subTest(pages=pages):
                report, code = self.run_audit(inventory(), *pages)
                self.assertEqual(code, 3)
                self.assertEqual(report["charges"], {"state": "incomplete"})

    def test_unexpected_or_incomplete_inventory(self):
        bad = inventory()
        del bad["next_token"]
        for response in [inventory(dict(id=99)), inventory(total=2), bad, OSError("secret")]:
            report, code = self.run_audit(response, bill(entry(123)))
            self.assertEqual(code, 3)
            self.assertEqual(report["inventory"]["state"], "incomplete")

    def test_listed_survives_billing_failure(self):
        report, code = self.run_audit(inventory(dict(id=123)), OSError("secret"))
        self.assertEqual(code, 3)
        self.assertEqual(report["inventory"]["state"], "listed")
        self.assertNotIn("secret", str(report))

    def test_inventory_only_paginates_without_ids_labels_or_raw_status(self):
        one = inventory(dict(id=123456, actual_status="running"), total=2, token="next")
        two = inventory(dict(id=765432, label="secret", actual_status="secret"), total=2)
        report, code = va.inventory_counts(Mock(side_effect=[one, two]))
        self.assertEqual(code, 1)
        self.assertEqual(report["by_status"], {"running": 1, "other": 1})
        self.assertNotIn("123456", str(report))
        self.assertNotIn("secret", str(report))
        self.assertEqual(va.inventory_counts(Mock(return_value=inventory()))[1], 0)
        two["instances"][0]["id"] = 123456
        report, code = va.inventory_counts(Mock(side_effect=[one, two]))
        self.assertEqual(code, 3)
        self.assertNotIn("count", report)

    @patch.dict(va.os.environ, {"VAST_AUDIT_KEY": "test-key"})
    @patch.object(va.http.client, "HTTPSConnection")
    def test_fixed_host_get_only_no_redirect_no_raw_body(self, https):
        conn = https.return_value
        conn.getresponse.side_effect = [
            Mock(status=302),
            Mock(status=200, read=Mock(return_value=b"private-provider-error"),
                 getheader=Mock(return_value=None)),
        ]
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            self.assertEqual(va.main(ARGS), 3)
        self.assertNotIn("test-key", output.getvalue())
        self.assertNotIn("private-provider-error", output.getvalue())
        self.assertEqual(conn.request.call_count, 2)
        for call in https.call_args_list:
            self.assertEqual(call.args, ("console.vast.ai",))
        for call in conn.request.call_args_list:
            method, target = call.args
            self.assertEqual(method, "GET")
            self.assertIn(urlsplit(target).path, (va.INVENTORY, va.CHARGES))
            self.assertIn("select_filters", parse_qs(urlsplit(target).query))
            self.assertNotIn("test-key", target)

    @patch.dict(va.os.environ, {"VAST_AUDIT_KEY": "invalid key"})
    @patch.object(va.http.client, "HTTPSConnection")
    def test_invalid_configuration_never_connects(self, https):
        output = StringIO()
        with redirect_stderr(output):
            self.assertEqual(va.main(["--inventory-only"]), 2)
            with self.assertRaises(SystemExit):
                va.main(ARGS + ["--key", "private-data"])
        https.assert_not_called()
        self.assertNotIn("private-data", output.getvalue())


if __name__ == "__main__":
    unittest.main()
