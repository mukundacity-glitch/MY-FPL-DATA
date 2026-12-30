from datetime import datetime, timezone
from email.utils import format_datetime
from urllib.error import HTTPError, URLError
import unittest
from unittest.mock import MagicMock, patch

from fpl_vortex_core.ingestion import official_team_feed as feed


class OfficialReadRetry(unittest.TestCase):
    def response(self, age="0"):
        result = MagicMock()
        r = result.__enter__.return_value
        r.geturl.return_value = feed.BASE + feed.ROUTES[0]
        r.read.return_value = b"{}"
        r.headers = {"Date":format_datetime(datetime.now(timezone.utc)), "Age":age}
        return result

    def test_timeout_is_retried_without_reusing_a_response(self):
        with patch.object(feed,"urlopen",side_effect=[URLError(TimeoutError()), self.response()]) as call, \
             patch.object(feed,"sleep") as sleep:
            got, observed, effective = feed.fetch(feed.ROUTES[0])
            self.assertEqual(got,b"{}")
            self.assertLessEqual(effective,observed)
            self.assertEqual(call.call_count,2)
            sleep.assert_called_once_with(1)

    def test_retry_is_bounded_and_stale_payload_is_never_retried(self):
        with patch.object(feed,"urlopen",side_effect=URLError(TimeoutError())) as call, patch.object(feed,"sleep"):
            with self.assertRaises(URLError):
                feed.fetch(feed.ROUTES[0])
            self.assertEqual(call.call_count,3)
        with patch.object(feed,"urlopen",return_value=self.response("1801")) as call:
            with self.assertRaisesRegex(ValueError,"stale"):
                feed.fetch(feed.ROUTES[0])
            call.assert_called_once()

    def test_permission_and_rate_limit_are_not_retried(self):
        for code in (403,429,503):
            error = HTTPError(feed.BASE+feed.ROUTES[0],code,"stop",{"Retry-After":"60"},None)
            with patch.object(feed,"urlopen",side_effect=error) as call:
                with self.assertRaises(HTTPError):
                    feed.fetch(feed.ROUTES[0])
                call.assert_called_once()
