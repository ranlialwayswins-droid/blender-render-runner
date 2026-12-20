"""Manually invoked, no-spend Vast API authentication check."""
from __future__ import annotations

import http.client
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

URL = "https://console.vast.ai/api/v1/instances/?" + urllib.parse.urlencode(
    {"limit": 1, "select_cols": '["id"]'}
)
LIMIT = 65_536


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main() -> int:
    key = os.environ.get("VAST_API_KEY", "")
    if not key:
        print("Missing GitHub Actions secret VAST_API_KEY.")
        return 2
    if not re.fullmatch(r"[!-~]{1,4096}", key):
        print("Malformed key. Save the bare key without spaces or line breaks.")
        return 2
    request = urllib.request.Request(
        URL, method="GET", headers={"Authorization": f"Bearer {key}", "Accept": "application/json"}
    )
    # No proxy is needed on the GitHub-hosted runner. Do not honor proxy variables.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=15) as response:
            if response.status != 200:
                print("Unexpected HTTP status from Vast.")
                return 3
            raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("success") is not True:
            raise ValueError
        rows = data.get("instances")
        if not isinstance(rows, list) or len(rows) > 1 or any(
            not isinstance(row, dict) or type(row.get("id")) is not int for row in rows
        ):
            raise ValueError
    except urllib.error.HTTPError as error:
        # Never show provider-supplied body, headers, or exception strings.
        if error.code in {401, 403}:
            print("Vast denied authentication or instance-list permission.")
        elif 300 <= error.code < 400:
            print("Vast or an intermediary redirected this request. Not followed.")
        elif error.code == 429:
            print("Vast rate-limited the check. Run it again later.")
        else:
            print("Vast did not return a successful instance list.")
        return 3
    except (OSError, ValueError, http.client.HTTPException):
        print("Failed to receive or validate a Vast instance-list response.")
        return 3
    print("Vast instance-list access verified. No rental, upload, or account change performed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
