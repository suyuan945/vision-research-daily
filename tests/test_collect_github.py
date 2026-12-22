import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from urllib.error import URLError

from scripts import collect_github as gh
from scripts.topics import PROXY_TOPIC


class GithubProxyTests(unittest.TestCase):
    now = datetime(2026, 12, 22, tzinfo=timezone.utc)
    repo = {"id": 7, "full_name": "example/proxy-video", "description": "Proxy video",
            "created_at": "2026-01-01T00:00:00Z", "pushed_at": "2026-12-21T12:00:00Z",
            "size": 10, "license": {"spdx_id": "MIT"}}
    config = {"topics": {"视频生成": '"video generation"'}, "watch": {},
              "p0_topics": {PROXY_TOPIC: ['"4D proxy" video', '"shared 4D noise"']}}

    def fake_api(self, path, **kwargs):
        if path.startswith("/search"):
            query = parse_qs(urlsplit(path).query)["q"][0]
            return {"items": [self.repo] if "pushed:" in query else [], "incomplete_results": False}
        if path.endswith("/readme"):
            return "No paper required"
        if "/releases?" in path:
            return [{"id": 3, "tag_name": "v1", "published_at": "2026-12-21T00:00:00Z",
                     "assets": [{"name": "model.safetensors"}]}]
        if "/commits?" in path:
            return [
                {"sha": "a"*40, "commit": {"message": "Add inference pipeline", "committer": {"date": "2026-12-21T00:00:00Z"}}},
                {"sha": "b"*40, "commit": {"message": "Fix typo", "committer": {"date": "2026-12-21T00:00:00Z"}}},
                {"sha": "c"*40, "commit": {"message": "Add weights", "committer": {"date": "2026-01-01T00:00:00Z"}}},
            ]
        raise AssertionError(path)

    def test_old_pushed_repository_discovery_and_dedup(self):
        with patch.object(gh, "github", side_effect=self.fake_api) as api, patch.object(gh.time, "sleep"):
            first = gh.collect(self.config, {}, self.now, 7)
            second = gh.collect(self.config, first, self.now, 7)
        self.assertEqual(first, second)
        self.assertEqual(first["status"], "ok")
        self.assertEqual(len(first["repositories"]), 1)
        self.assertEqual(first["repositories"][0]["priority"], "P0")
        self.assertEqual(first["repositories"][0]["paper_ids"], [])
        self.assertEqual({event["kind"] for event in first["events"]}, {"discovered", "release", "commit"})
        self.assertEqual(len(first["events"]), 3)
        self.assertEqual(sum("/commits?" in c.args[0] for c in api.call_args_list), 2)

    def test_source_error_preserves_previous_archive(self):
        with patch.object(gh, "github", side_effect=self.fake_api), patch.object(gh.time, "sleep"):
            first = gh.collect(self.config, {}, self.now, 7)
        with patch.object(gh, "github", side_effect=URLError("test")), patch.object(gh.time, "sleep"):
            second = gh.collect(self.config, first, self.now, 7)
        self.assertEqual(second["status"], "failed")
        self.assertEqual(second["repositories"], first["repositories"])
        self.assertEqual(second["events"], first["events"])
        self.assertTrue(second["failed_sources"])
