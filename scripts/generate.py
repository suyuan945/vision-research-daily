#!/usr/bin/env python3
"""Generate a source-grounded research digest from arXiv records."""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__:
    from .topics import ARXIV_QUERIES, classify
else:
    from topics import ARXIV_QUERIES, classify

CONTENT = Path(__file__).resolve().parents[1] / "content"
SHANGHAI = timezone(timedelta(hours=8))
ATOM = {"a": "http://www.w3.org/2005/Atom"}
ARXIV_LINK = re.compile(r"https://arxiv\.org/abs/\d{4}\.\d{4,5}(?!\d)")
MODEL_LINK = re.compile(r"https?://|www\.|arxiv\.org", re.IGNORECASE)
MARKDOWN_PUNCTUATION = re.compile(r"([\\`*_{}\[\]<>()#+\-.!|~])")
JSON_EXAMPLE = {
    "title": "日报标题",
    "summary": "研究摘要",
    "tags": ["4DGS"],
    "highlights": ["一句话说明重点"],
    "selections": [{"id": "从候选记录复制的 arXiv ID", "text": "论文解读正文"}],
}


def request_data(request, timeout):
    for attempt in range(1, 4):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise
        print(f"Temporary network error for {request.host}; retry {attempt}/2")
        time.sleep(attempt * 2)


def collect_papers(now):
    cutoff = now - timedelta(days=8)
    papers = {}
    for index, (family, query) in enumerate(ARXIV_QUERIES.items()):
        if index:
            time.sleep(3.1)
        params = urllib.parse.urlencode({
            "search_query": "(cat:cs.CV OR cat:cs.AI OR cat:cs.RO OR cat:cs.LG) AND (" + query + ")",
            "start": 0, "max_results": 40,
            "sortBy": "submittedDate", "sortOrder": "descending",
        })
        request = urllib.request.Request(
            "https://export.arxiv.org/api/query?" + params,
            headers={"User-Agent": "VisionResearchDaily/4.0"},
        )
        root = ET.fromstring(request_data(request, timeout=55))
        count = 0
        for entry in root.findall("a:entry", ATOM):
            url = entry.findtext("a:id", "", ATOM).replace("http://", "https://")
            if "/api/errors" in url:
                raise RuntimeError("arXiv returned an error feed for " + family)
            url = re.sub(r"v\d+$", "", url)
            if not ARXIV_LINK.fullmatch(url):
                continue
            published = entry.findtext("a:published", "", ATOM)
            date = datetime.fromisoformat(published.replace("Z", "+00:00"))
            if not cutoff <= date <= now:
                continue
            title = " ".join(entry.findtext("a:title", "", ATOM).split())
            summary = " ".join(entry.findtext("a:summary", "", ATOM).split())[:1200]
            topics = classify(title + " " + summary)
            if not topics:
                continue
            papers[url] = {
                "id": url.rsplit("/", 1)[-1], "title": title, "summary": summary,
                "url": url, "published": published, "topics": topics,
            }
            count += 1
        print(f"arXiv {family}: {count} recent matching records")
    return papers


def archived_links():
    links = set()
    for path in CONTENT.glob("*.json"):
        issue = json.loads(path.read_text(encoding="utf-8"))
        links.update(ARXIV_LINK.findall(issue.get("markdown", "")))
        links.update(paper["url"] for paper in issue.get("papers", []) if "url" in paper)
    return links


def markdown_text(value):
    # Keep metadata and editorial prose literal inside the Markdown we generate.
    return MARKDOWN_PUNCTUATION.sub(r"\\\1", value)


def parse_digest(response, papers):
    choice = response["choices"][0]
    finish_reason = choice.get("finish_reason")
    print(f"DeepSeek finish_reason={finish_reason}")
    if finish_reason != "stop":
        raise ValueError(f"DeepSeek did not complete generation ({finish_reason})")
    content = choice["message"].get("content") or ""
    if not content.strip():
        raise ValueError("DeepSeek returned an empty response")
    digest = json.loads(content)
    if not isinstance(digest, dict):
        raise ValueError("Expected a JSON object for the digest")
    for field in ("title", "summary"):
        value = digest.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Expected non-empty text in {field}")
    for field in ("tags", "highlights"):
        value = digest.get(field)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"Expected a list of strings in {field}")

    selections = digest.get("selections")
    if not isinstance(selections, list):
        raise ValueError("Expected a list of paper selections")
    if not 1 <= len(selections) <= 6:
        raise ValueError("Expected one to six paper selections")
    papers_by_id = {paper["id"]: paper for paper in papers.values()}
    selected, sections, seen = [], [], set()
    for position, section in enumerate(selections, start=1):
        if not isinstance(section, dict):
            raise ValueError(f"Expected an object for selection {position}")
        paper_id = section.get("id")
        if not isinstance(paper_id, str) or paper_id not in papers_by_id:
            raise ValueError(f"Unknown arXiv ID in selection {position}")
        if paper_id in seen:
            raise ValueError(f"Duplicate arXiv ID in selection {position}")
        body = section.get("text")
        if not isinstance(body, str) or not body.strip():
            raise ValueError(f"Expected non-empty paper text in selection {position}")
        if MODEL_LINK.search(body):
            raise ValueError(f"Model-authored link in selection {position}")
        seen.add(paper_id)
        paper = papers_by_id[paper_id]
        selected.append(paper)
        title = markdown_text(" ".join(paper["title"].split()))
        # Normalize indentation so model prose cannot swallow the next link as code.
        prose = markdown_text("\n".join(line.strip() for line in body.strip().splitlines()))
        sections.append(f"## {title}\n\n[arXiv]({paper['url']})\n\n{prose}")

    return {field: digest[field] for field in ("title", "summary", "tags", "highlights")} | {
        "markdown": "\n\n".join(sections),
        "papers": selected,
    }


def generate_digest(key, papers):
    prompt = (
        "从给定 arXiv 记录筛选视觉研究重点论文，覆盖视频生成、世界模型、可控生成、图像生成、三维几何、高斯渲染、动态重建、4D 重建、4D 生成、几何基础模型、多模态与具身视觉。"
        "优先选有明确证据的同步稀疏多视角动态重建，以及具备相机条件或跨视角一致性证据、能用于补视角监督或几何优化的生成工作。"
        "遇到高相关候选时优先保留至少一篇，同时覆盖其他方向。4D 重建要写明单目或多机位、相机标定和同步条件，来源未说明时标注未核实。"
        "4D 生成要求输出随时间变化的三维表示、资产或具有跨视角一致性的动态内容。"
        "优先最近24小时，必要时扩展至7天。优先选3至6篇，相关论文不足时按实际数量写。"
        "优先覆盖不同方向，同一方向通常最多2篇；同一论文有多个标签时按主要贡献计入一个方向。候选不足时可放宽，严禁为凑方向编造论文。逐篇概括研究问题、方法、证据支持的差异、适用场景、限制和复现状态。不要把所有论文强行关联到4DGS。"
        "只使用输入给出的真实日期和指标；代码状态缺少资料时写未核实。"
        "title 只写主题，不加日期，归档日期由系统显示。"
        "summary 用两至三句概括，详细内容放在 selections。"
        "selections 按展示顺序排列，每项只用 id 和 text。id 必须原样复制候选记录的 id（不带版本号），不得重复。text 使用纯文本段落，不写标题、链接或 Markdown；标题和 arXiv 链接由脚本添加。"
        "严格按以下 JSON 结构输出，示例中的内容不能出现在日报中：\n"
        + json.dumps(JSON_EXAMPLE, ensure_ascii=False)
    )
    sources = json.dumps(
        [{key: value for key, value in paper.items() if key != "url"} for paper in papers.values()],
        ensure_ascii=False,
    )
    retry_hint = ""
    for attempt, max_tokens in enumerate((8192, 12288), start=1):
        limit = "控制正文在 1000 至 2200 字。" if attempt == 1 else "重新生成更简洁的完整正文，每篇最多两段，全文不超过 1300 字。"
        payload = {
            "model": os.getenv("DEEPSEEK_MODEL", "deepseek-flash"),
            "thinking": {"type": "disabled"},
            "response_format": {"type": "json_object"},
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": "你是科研日报编辑。仅返回一个完整 JSON 对象，保留来源证据。"},
                {"role": "user", "content": f"{prompt}\n{limit}{retry_hint}\n来源记录：\n{sources}"},
            ],
        }
        request = urllib.request.Request(
            "https://api.deepseek.com/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        )
        raw = request_data(request, timeout=120)
        try:
            return parse_digest(json.loads(raw), papers)
        except (ValueError, KeyError, IndexError, TypeError) as error:
            print(f"Digest validation failed on attempt {attempt}: {error}")
            if attempt == 2:
                raise RuntimeError("No valid DeepSeek digest after two attempts") from error
            # Include the validator result, not the rejected response body.
            retry_hint = f"\n请修正上一次的格式问题：{error}"


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(".tmp")
    temp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp_path.replace(path)


def generate_issue(now):
    day = now.date().isoformat()
    path = CONTENT / f"{day}.json"
    if path.exists():
        print(f"Issue already exists for {day}; skipping")
        return "published"
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("DEEPSEEK_API_KEY is required to generate a new issue")

    seen = archived_links()
    papers = {url: paper for url, paper in collect_papers(now).items() if url not in seen}
    print(f"Eligible arXiv records after deduplication: {len(papers)}")
    if not papers:
        print("No new arXiv records for this issue; keeping the archive")
        return "no_new"

    digest = generate_digest(key, papers)
    digest.update(date=day, kind="自动生成 · 网页日报")
    digest["markdown"] += "\n\n---\n\n*由模型根据 arXiv 元数据生成，复现状态及指标请以官方论文为准。*"
    write_json(path, digest)
    print(f"Published content: {day} ({len(digest['papers'])} papers)")
    return "published"


def main():
    started = datetime.now(SHANGHAI)
    day = started.date().isoformat()
    status = "failed"
    try:
        status = generate_issue(started)
    finally:
        write_json(CONTENT / "checks" / f"{day}.json", {
            "date": day, "status": status,
            "checked_at": datetime.now(SHANGHAI).isoformat(timespec="seconds"),
        })


if __name__ == "__main__":
    main()
