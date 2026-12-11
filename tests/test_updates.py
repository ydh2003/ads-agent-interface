import io
import json
from pathlib import Path
from threading import Event
import unittest
from unittest import mock
from urllib.error import HTTPError, URLError

from ads_bridge_lite import updates

from temp_support import temporary_directory


class UpdateTests(unittest.TestCase):
    def setUp(self):
        directory = temporary_directory()
        self.addCleanup(directory.cleanup)
        patcher = mock.patch.object(updates, "_cache_path", return_value=Path(directory.name) / "update.json")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_selects_highest_version_across_pages(self):
        first_page = [{"name": "experiment"}] * 98 + [{"name": "v1.0.0a2"}, {"name": "v1.0.0a12"}]
        second_page = [{"name": "v1.0.0rc1"}, {"name": "v1.0.0"}, {"name": "v0.9.999"}]
        responses = [io.BytesIO(json.dumps(page).encode("utf-8")) for page in (first_page, second_page)]
        with mock.patch.object(updates, "urlopen", side_effect=responses) as fetch:
            self.assertEqual("v1.0.0", updates._latest_remote_tag())
        self.assertEqual(2, fetch.call_count)
        self.assertIn("page=2", fetch.call_args[0][0].full_url)

    def test_uses_public_tag_feed_when_api_is_rate_limited(self):
        limited = HTTPError(updates.TAGS_API, 403, "rate limit exceeded", {}, None)
        feed = io.BytesIO(
            b'<feed xmlns="http://www.w3.org/2005/Atom">'
            b'<title>Tags from ads-agent-interface</title>'
            b'<entry><title>v1.0.0a2</title></entry>'
            b'<entry><title>v1.0.0a12</title></entry>'
            b'</feed>'
        )
        with mock.patch.object(updates, "urlopen", side_effect=[limited, feed]) as fetch:
            self.assertEqual("v1.0.0a12", updates._latest_remote_tag())
        self.assertEqual(updates.PROJECT_URL + "/tags.atom", fetch.call_args[0][0].full_url)

    def test_uses_fresh_cache_and_refreshes_when_requested(self):
        with mock.patch.object(updates, "__version__", "1.0.0a2"):
            with mock.patch.object(updates, "_fetch_tag", side_effect=[(True, "v1.0.0a10"), (True, "v1.0.0")]) as fetch:
                first = updates.check_update()
                self.assertEqual("update-available", first["status"])
                self.assertEqual("v1.0.0a10", first["latest_tag"])
                self.assertEqual(first, updates.check_update())
                self.assertEqual("v1.0.0", updates.check_update(refresh=True)["latest_tag"])
        self.assertEqual(2, fetch.call_count)

    def test_network_failure_is_cached_and_can_be_retried_explicitly(self):
        with mock.patch.object(updates, "_latest_remote_tag", side_effect=[URLError("offline"), None]) as fetch:
            self.assertEqual("unavailable", updates.check_update()["status"])
            self.assertEqual("unavailable", updates.check_update()["status"])
            self.assertEqual("no-version-tags", updates.check_update(refresh=True)["status"])
        self.assertEqual(2, fetch.call_count)

    def test_lookup_wait_is_bounded_when_network_does_not_return(self):
        release = Event()
        try:
            with mock.patch.object(updates, "_latest_remote_tag", side_effect=release.wait):
                self.assertEqual("unavailable", updates.check_update(timeout=0)["status"])
        finally:
            release.set()
