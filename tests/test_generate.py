import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import generate


PAPER_URL = "https://arxiv.org/abs/2611.12345"
PAPER = {"id": "2611.12345", "title": "Test paper", "url": PAPER_URL}
PAPER_2 = {"id": "2611.12346", "title": "Second [literal] # title",
           "url": "https://arxiv.org/abs/2611.12346"}
PAPERS = {paper["url"]: paper for paper in (PAPER, PAPER_2)}


def selection(paper=PAPER, text="测试正文"):
    return {"id": paper["id"], "text": text}


def draft(selections):
    return {
        "title": "研究日报", "summary": "测试摘要",
        "tags": ["4DGS"], "highlights": ["测试论文"],
        "selections": selections,
    }


def response(content, reason="stop"):
    return json.dumps({
        "choices": [{"finish_reason": reason, "message": {"content": content}}],
    }).encode()


class GenerateDigestTests(unittest.TestCase):
    def test_daily_status_distinguishes_no_new_from_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            with (
                patch.object(generate, "CONTENT", output),
                patch.object(generate, "collect_papers", side_effect=[{}, TimeoutError("arXiv timed out")]),
                patch.dict(generate.os.environ, {"DEEPSEEK_API_KEY": "test-key"}),
            ):
                generate.main()
                check = next((output / "checks").glob("*.json"))
                self.assertEqual(json.loads(check.read_text(encoding="utf-8"))["status"], "no_new")
                with self.assertRaises(TimeoutError):
                    generate.main()
                self.assertEqual(json.loads(check.read_text(encoding="utf-8"))["status"], "failed")
            self.assertEqual(list(output.glob("*.json")), [])

    def test_archived_links_include_older_issues(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            for day in range(1, 10):
                (output / f"2026-11-{day:02d}.json").write_text("{}", encoding="utf-8")
            (output / "2026-10-01.json").write_text(json.dumps({"markdown": PAPER_URL}), encoding="utf-8")
            with patch.object(generate, "CONTENT", output):
                self.assertEqual(generate.archived_links(), {PAPER_URL})

    def test_truncated_json_is_retried_then_archived(self):
        digest = draft([selection()])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            with (
                patch.object(generate, "CONTENT", output),
                patch.object(generate, "collect_papers", return_value={PAPER_URL: PAPER}),
                patch.dict(generate.os.environ, {"DEEPSEEK_API_KEY": "test-key"}),
                patch.object(generate, "request_data", side_effect=[
                    response('{"selections":[', "length"),
                    response(json.dumps(digest)),
                ]) as send,
            ):
                generate.main()
                generate.main()
            files = list(output.glob("*.json"))
            self.assertEqual(len(files), 1)
            self.assertEqual(send.call_count, 2)
            issue = json.loads(files[0].read_text(encoding="utf-8"))
            self.assertEqual(issue["papers"], [PAPER])
            self.assertEqual(issue["title"], digest["title"])

    def test_generated_links_and_titles_use_metadata_and_selection_order(self):
        model = draft([selection(PAPER_2, "4DGS (+1.19 dB)"), selection()])
        model["markdown"] = "https://arxiv.org/abs/0000.00000"
        actual = generate.parse_digest(json.loads(response(json.dumps(model))), PAPERS)
        self.assertEqual(set(actual), {"title", "summary", "tags", "highlights", "markdown", "papers"})
        self.assertEqual(actual["papers"], [PAPER_2, PAPER])
        self.assertEqual(generate.ARXIV_LINK.findall(actual["markdown"]), [PAPER_2["url"], PAPER_URL])
        self.assertIn(r"## Second \[literal\] \# title", actual["markdown"])
        self.assertIn("[arXiv](" + PAPER_URL + ")", actual["markdown"])
        self.assertNotIn("0000.00000", actual["markdown"])

    def test_rejects_bad_selections_with_specific_reasons(self):
        for selections, reason in (
            (None, "Expected a list"),
            ([], "one to six"),
            ([selection()] * 7, "one to six"),
            ([selection(), selection()], "Duplicate arXiv ID"),
            ([{"id": "2611.99999", "text": "正文"}], "Unknown arXiv ID"),
            ([{"id": PAPER["id"] + "v2", "text": "正文"}], "Unknown arXiv ID"),
            ([{"id": [PAPER["id"]], "text": "正文"}], "Unknown arXiv ID"),
            ([selection(text="  ")], "non-empty paper text"),
            ([selection(text="[arXiv](https://arxiv.org/abs/0000.00000)")], "Model-authored link"),
        ):
            with self.subTest(selections=selections):
                with self.assertRaisesRegex(ValueError, reason):
                    generate.parse_digest(json.loads(response(json.dumps(draft(selections)))), PAPERS)

    def test_unclosed_json_and_unknown_source_are_rejected(self):
        invalid_source = draft([{"id": "2611.99999", "text": "测试正文"}])
        with patch.object(generate, "request_data", side_effect=[
            response('{"selections":['),
            response(json.dumps(invalid_source)),
        ]) as send:
            with self.assertRaisesRegex(RuntimeError, "No valid DeepSeek digest"):
                generate.generate_digest("test-key", {PAPER_URL: PAPER})
        self.assertEqual(send.call_count, 2)
        first, second = (json.loads(call.args[0].data)["messages"][-1]["content"]
                         for call in send.call_args_list)
        self.assertIn(PAPER["id"], first)
        self.assertNotIn(PAPER_URL, first)
        self.assertIn("请修正上一次的格式问题", second)
