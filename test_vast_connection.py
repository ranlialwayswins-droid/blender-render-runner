from contextlib import redirect_stdout
import io
import os
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request
import vast_connection as check

SENTINEL = "test-secret-sentinel"


class Reply(io.BytesIO):
    status = 200


class CheckTests(unittest.TestCase):
    def invoke(self, payload=None, *, error=None, key=SENTINEL):
        output = io.StringIO()
        with patch.dict(os.environ, {"VAST_API_KEY": key}, clear=True), \
                patch.object(urllib.request.OpenerDirector, "open") as request, redirect_stdout(output):
            if error:
                request.side_effect = error
            else:
                request.return_value = Reply(payload or b"")
            code = check.main()
        self.assertNotIn(SENTINEL, output.getvalue())
        return code, request

    def test_empty_instance_list_authenticates(self):
        code, request = self.invoke(b'{"success":true,"instances":[]}')
        self.assertEqual(code, 0)
        req, = request.call_args.args
        self.assertEqual(req.get_method(), "GET")
        self.assertEqual(req.full_url, check.URL)
        self.assertEqual(req.get_header("Authorization"), "Bearer " + SENTINEL)
        self.assertEqual(request.call_args.kwargs["timeout"], 15)

    def test_nonempty_instance_list_authenticates(self):
        code, _ = self.invoke(b'{"success":true,"instances":[{"id":123}]}')
        self.assertEqual(code, 0)

    def test_missing_key_is_local(self):
        code, request = self.invoke(key="")
        self.assertEqual(code, 2)
        request.assert_not_called()

    def test_reject_bad_response(self):
        for body in [b'<html>oops', b'{"success":false,"instances":[]}',
                     b'{"success":true,"instances":[{"id":"bad"}]}', b" " * 65537]:
            self.assertEqual(self.invoke(body)[0], 3)

    def test_redirect_not_followed(self):
        handler = check.NoRedirect()
        self.assertIsNone(handler.redirect_request(None, None, 302, "", {}, "https://example.com"))
        error = urllib.error.HTTPError(check.URL, 302, SENTINEL, {}, io.BytesIO())
        code, request = self.invoke(error=error)
        self.assertEqual(code, 3)
        request.assert_called_once()

    def test_auth_error_sanitized(self):
        for status in (401, 403, 429, 503):
            error = urllib.error.HTTPError(check.URL, status, SENTINEL, {}, io.BytesIO())
            self.assertEqual(self.invoke(error=error)[0], 3)


if __name__ == "__main__":
    unittest.main()
