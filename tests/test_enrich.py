import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scripts import enrich

PID = "2612.12345"
SUMMARY = "针对稀疏视角动态场景重建中存在的几何错位和跨帧外观不一致问题，该方法通过共享时空高斯表示与跨帧特征传播约束动态场景，改善多视角渲染的一致性，同时保留输入图像可观测区域的细节。"


class EnrichmentTests(unittest.TestCase):
    def test_resource_links_from_author_metadata(self):
        links = enrich.links_from("Project page: https://example.org/method. Code: https://github.com/lab/method. Demo: https://huggingface.co/spaces/lab/method. Model https://huggingface.co/lab/weights.", "")
        self.assertEqual(links, {
            "project_url": "https://example.org/method",
            "github_url": "https://github.com/lab/method",
            "demo_url": "https://huggingface.co/spaces/lab/method",
            "huggingface_url": "https://huggingface.co/lab/weights",
        })
        self.assertIsNone(enrich.safe_url("javascript:alert(1)"))
        self.assertIsNone(enrich.safe_url("https://user:password@example.org/"))

    def test_metadata_and_project_links(self):
        parser = enrich.AuthorMetadata()
        parser.feed('<meta name="citation_title" content="Paper"><blockquote class="abstract">Abstract: A method.</blockquote><td class="comments">Code: <a href="https://github.com/lab/method">link</a></td><p>References https://github.com/unrelated/repo</p>')
        self.assertEqual(parser.title, "Paper")
        self.assertIn("A method", parser.abstract)
        self.assertIn("https://github.com/lab/method", parser.comments)
        self.assertNotIn("unrelated", parser.comments)
        page = enrich.ProjectLinks()
        page.feed('<a href="https://github.com/lab/method">Code</a><a href="https://github.com/other/repo">Related work</a>')
        self.assertEqual(page.links, {"github_url": "https://github.com/lab/method"})

    def test_verify_public_code_and_gated_weights(self):
        paper = {"id": PID, "title": "Paper", "abstract": "", "comments": ""}
        with patch.object(enrich, "read_arxiv", return_value=("Paper", "A method.", "Code: https://github.com/lab/method Model: https://huggingface.co/lab/weights")), patch.object(enrich, "fetch", side_effect=[
            json.dumps({"default_branch": "main", "license": {"spdx_id": "MIT"}}),
            json.dumps({"tree": [{"type": "blob", "size": 42, "path": "train.py"}]}),
            json.dumps({"gated": "auto", "siblings": [{"rfilename": "model.safetensors"}]}),
        ]):
            result = enrich.verify_resources(paper, {})
        self.assertEqual(result["code_status"], "已公开代码 · MIT")
        self.assertEqual(result["weights_status"], "权重受限或需申请")

    def test_placeholder_repo_is_not_open_code(self):
        paper = {"id": PID, "title": "Paper", "abstract": "", "comments": ""}
        with patch.object(enrich, "read_arxiv", return_value=("Paper", "A method.", "https://github.com/lab/method")), patch.object(enrich, "fetch", side_effect=[
            json.dumps({"default_branch": "main"}),
            json.dumps({"tree": [{"type": "blob", "size": 42, "path": "README.md"}]}),
        ]):
            result = enrich.verify_resources(paper, {})
        self.assertEqual(result["code_status"], "仓库存在 · 代码未确认")

    def test_summary_validation_and_cache(self):
        self.assertTrue(enrich.valid_summary(SUMMARY))
        self.assertFalse(enrich.valid_summary("太短"))
        self.assertFalse(enrich.valid_summary("x" * 100))
        with tempfile.TemporaryDirectory() as directory:
            content = Path(directory)
            issue = {"papers": [{"id": PID, "title": "Paper", "summary": "A method."}]}
            (content / "2026-12-24.json").write_text(json.dumps(issue))
            cache = content / "paper-metadata" / "enrichment.json"
            with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "fake"}), patch.object(enrich, "read_arxiv", return_value=("Paper", "A method.", "")), patch.object(enrich, "summarize", return_value={PID: SUMMARY}) as model, patch.object(enrich.time, "sleep"):
                enrich.run(content=content, cache_path=cache)
                enrich.run(content=content, cache_path=cache)
            self.assertEqual(model.call_count, 1)
            self.assertEqual(enrich.read_cache(cache)[PID]["summary_zh"], SUMMARY)
            self.assertEqual(json.loads((content / "2026-12-24.json").read_text()), issue)

    def test_no_key_and_network_failure_preserve_original(self):
        with tempfile.TemporaryDirectory() as directory:
            content = Path(directory)
            (content / "2026-12-24.json").write_text(json.dumps({"markdown": "https://arxiv.org/abs/" + PID}))
            cache = content / "paper-metadata" / "enrichment.json"
            with patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}), patch.object(enrich, "read_arxiv", side_effect=TimeoutError), patch.object(enrich, "summarize") as model, patch.object(enrich.time, "sleep"):
                enrich.run(content=content, cache_path=cache)
            self.assertFalse(model.called)
            self.assertNotIn("summary_zh", enrich.read_cache(cache)[PID])
            self.assertIn("失败", enrich.read_cache(cache)[PID]["resource_status"])

    def test_invalid_batch_output_not_saved(self):
        payload = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({PID: "太短", "2612.99999": SUMMARY})}}]}
        with patch.object(enrich, "fetch", return_value=json.dumps(payload)):
            self.assertEqual(enrich.summarize([{"id": PID, "title": "Paper", "abstract": "Abstract"}], "fake"), {})

    def test_summary_json_shapes(self):
        papers = [{"id": PID}]
        for result in (
            {PID: SUMMARY},
            {"summaries": {PID: SUMMARY}},
            {"papers": [{"id": PID, "summary_zh": SUMMARY}]},
            {"results": {PID: {"summary": SUMMARY}, "2612.99999": SUMMARY}},
        ):
            with self.subTest(result=result):
                self.assertEqual(enrich.parse_summaries(result, papers), {PID: SUMMARY})

    def test_invalid_json_is_retryable(self):
        payload = {"choices": [{"finish_reason": "stop", "message": {"content": "{invalid"}}]}
        with patch.object(enrich, "fetch", return_value=json.dumps(payload)):
            self.assertEqual(enrich.summarize([{"id": PID, "title": "Paper", "abstract": "Abstract"}], "fake"), {})

    def test_backfill_independent_of_resource_budget_and_retries_only_missing(self):
        second = "2612.12346"
        with tempfile.TemporaryDirectory() as directory:
            content = Path(directory)
            issue = {"papers": [{"id": pid, "title": "Paper", "summary": "A method."}
                                for pid in (PID, second)]}
            (content / "2026-12-24.json").write_text(json.dumps(issue))
            cache_path = content / "paper-metadata" / "enrichment.json"
            with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "fake"}), \
                    patch.object(enrich, "verify_resources") as resource, \
                    patch.object(enrich, "summarize", side_effect=[{PID: SUMMARY}, {second: SUMMARY}]) as model:
                enrich.run(limit=0, summary_limit=2, content=content, cache_path=cache_path)
                enrich.run(limit=0, summary_limit=2, content=content, cache_path=cache_path)
            self.assertFalse(resource.called)
            self.assertEqual(model.call_count, 2)
            self.assertEqual([p["id"] for p in model.call_args_list[1].args[0]], [second])
            self.assertEqual({pid: row["summary_zh"] for pid, row in enrich.read_cache(cache_path).items()},
                             {PID: SUMMARY, second: SUMMARY})

    def test_failed_retry_retains_valid_first_pass_and_records_failure(self):
        second = "2612.12346"
        with tempfile.TemporaryDirectory() as directory:
            content = Path(directory)
            (content / "2026-12-24.json").write_text(json.dumps({"papers": [
                {"id": pid, "title": "Paper", "summary": "A method."} for pid in (PID, second)
            ]}))
            cache_path = content / "paper-metadata" / "enrichment.json"
            with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "fake"}), \
                    patch.object(enrich, "summarize", side_effect=[{PID: SUMMARY}, TimeoutError]):
                enrich.run(limit=0, summary_limit=2, content=content, cache_path=cache_path)
            rows = enrich.read_cache(cache_path)
            self.assertEqual(rows[PID]["summary_zh"], SUMMARY)
            self.assertNotIn("summary_zh", rows[second])
            self.assertIn("待重试", rows[second]["summary_status"])

    def test_catalog_recovers_earlier_metadata_for_repeated_link(self):
        with tempfile.TemporaryDirectory() as directory:
            content = Path(directory)
            (content / "2026-12-25.json").write_text(json.dumps({"markdown": "https://arxiv.org/abs/" + PID}))
            (content / "2026-12-24.json").write_text(json.dumps({"papers": [
                {"id": PID, "title": "Paper", "summary": "A method."}
            ]}))
            self.assertEqual(enrich.catalog(content)[PID]["abstract"], "A method.")
            self.assertEqual(enrich.catalog(content)[PID]["date"], "2026-12-25")

    def test_latest_issue_priority_and_hourly_cooldown(self):
        old_id = "2612.12346"
        now = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
        records = {
            old_id: {"id": old_id, "date": "2026-12-24"},
            PID: {"id": PID, "date": "2026-12-25"},
        }
        cache = {PID: {"summary_attempted_at": (now - timedelta(hours=2)).isoformat()}}
        self.assertEqual([p["id"] for p in enrich.summary_candidates(records, cache, now)], [PID, old_id])
        self.assertEqual([p["id"] for p in enrich.summary_candidates(records, cache, now, "latest")], [PID])
        cache[PID]["summary_attempted_at"] = (now - timedelta(minutes=30)).isoformat()
        self.assertEqual([p["id"] for p in enrich.summary_candidates(records, cache, now)], [old_id])
        self.assertEqual(enrich.summary_candidates(records, cache, now, "latest"), [])
        cache[PID]["summary_zh"] = SUMMARY
        cache[old_id] = {"summary_zh": SUMMARY}
        self.assertEqual(enrich.summary_candidates(records, cache, now), [])

    def test_latest_only_then_history_and_no_model_when_complete(self):
        old_id = "2612.12346"
        with tempfile.TemporaryDirectory() as directory:
            content = Path(directory)
            for date, pid in (("2026-12-25", PID), ("2026-12-24", old_id)):
                (content / (date + ".json")).write_text(json.dumps({"papers": [
                    {"id": pid, "title": "Paper", "summary": "A method."}
                ]}))
            cache_path = content / "paper-metadata" / "enrichment.json"
            with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "fake"}), \
                    patch.object(enrich, "summarize", side_effect=[{PID: SUMMARY}, {old_id: SUMMARY}]) as model, \
                    patch.object(enrich, "verify_resources") as resources:
                enrich.run(limit=0, content=content, cache_path=cache_path, summary_scope="latest")
                self.assertEqual(set(enrich.read_cache(cache_path)), {PID})
                enrich.run(limit=0, content=content, cache_path=cache_path)
                enrich.run(limit=0, content=content, cache_path=cache_path)
            self.assertEqual(model.call_count, 2)
            self.assertFalse(resources.called)
            self.assertEqual(set(enrich.read_cache(cache_path)), {PID, old_id})

    def test_two_retries_finish_with_single_paper_and_keep_prior_success(self):
        second = "2612.12346"
        with tempfile.TemporaryDirectory() as directory:
            content = Path(directory)
            (content / "2026-12-25.json").write_text(json.dumps({"papers": [
                {"id": pid, "title": "Paper", "summary": "A method."} for pid in (PID, second)
            ]}))
            cache_path = content / "paper-metadata" / "enrichment.json"
            with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "fake"}), \
                    patch.object(enrich, "summarize", side_effect=[{PID: SUMMARY}, {}, {second: SUMMARY}]) as model:
                enrich.run(limit=0, content=content, cache_path=cache_path)
            self.assertEqual(model.call_count, 3)
            for index in (1, 2):
                self.assertEqual([p["id"] for p in model.call_args_list[index].args[0]], [second])
                self.assertEqual(model.call_args_list[index].kwargs["attempt"], index)
            self.assertEqual({pid: row["summary_zh"] for pid, row in enrich.read_cache(cache_path).items()},
                             {PID: SUMMARY, second: SUMMARY})
