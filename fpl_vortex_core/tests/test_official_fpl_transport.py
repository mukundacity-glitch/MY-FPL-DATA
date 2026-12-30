"""Regression coverage for public official-FPL transport."""
from datetime import datetime, timezone
from email.message import Message
from email.utils import format_datetime
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from fpl_vortex_core.ingestion.official_team_feed import BASE, fetch


class Response:
    def __init__(self, url, *, age="0", payload=b"{}"):
        self.url, self.payload = url, payload
        self.headers = {"Date": format_datetime(datetime.now(timezone.utc)), "Age": age}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def geturl(self):
        return self.url

    def read(self, limit):
        return self.payload[:limit]


class OfficialTransportTests(unittest.TestCase):
    @patch("fpl_vortex_core.ingestion.official_team_feed.urlopen")
    def test_headers_and_cache_bust(self, open_url):
        def response(request, **kwargs):
            self.assertTrue(request.full_url.startswith(BASE+"bootstrap-static/?_vortex="))
            self.assertIn("Mozilla/", request.get_header("User-agent"))
            self.assertIn("application/json", request.get_header("Accept"))
            return Response(request.full_url)
        open_url.side_effect = response
        raw, observed, effective = fetch("bootstrap-static/", cache_bust=True)
        self.assertEqual(raw, b"{}")
        self.assertLessEqual(effective, observed)

    @patch("fpl_vortex_core.ingestion.official_team_feed.sleep")
    @patch("fpl_vortex_core.ingestion.official_team_feed.urlopen")
    def test_bounded_retry_429(self, open_url, sleep):
        headers = Message()
        headers["Retry-After"] = "2"
        url = BASE+"fixtures/"
        open_url.side_effect = [HTTPError(url,429,"rate limited",headers,None),Response(url)]
        self.assertEqual(fetch("fixtures/")[0], b"{}")
        sleep.assert_called_once_with(2.0)

    @patch("fpl_vortex_core.ingestion.official_team_feed.sleep")
    @patch("fpl_vortex_core.ingestion.official_team_feed.urlopen")
    def test_403_reports_status_without_retry(self, open_url, sleep):
        open_url.side_effect = HTTPError(BASE+"fixtures/",403,"forbidden",Message(),None)
        with self.assertRaises(HTTPError) as failure:
            fetch("fixtures/")
        self.assertEqual(failure.exception.code,403)
        self.assertIn("fixtures/: HTTP 403", "\n".join(failure.exception.__notes__))
        sleep.assert_not_called()
        self.assertEqual(open_url.call_count,1)

    @patch("fpl_vortex_core.ingestion.official_team_feed.urlopen")
    def test_reject_stale_and_redirect(self, open_url):
        open_url.return_value = Response(BASE+"fixtures/",age="1801")
        with self.assertRaisesRegex(ValueError,"stale"):
            fetch("fixtures/")
        open_url.return_value = Response("https://example.invalid/")
        with self.assertRaisesRegex(ValueError,"redirect"):
            fetch("fixtures/")

    @patch("fpl_vortex_core.ingestion.official_team_feed.urlopen")
    def test_unapproved_route_no_network(self, open_url):
        with self.assertRaisesRegex(ValueError,"Unsupported"):
            fetch("../")
        open_url.assert_not_called()


if __name__ == "__main__":
    unittest.main()
