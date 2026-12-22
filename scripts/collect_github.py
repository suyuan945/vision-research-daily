"""Collect and archive public GitHub research updates with their source dates."""

import argparse
import json
import os
import re
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request

if __package__:
    from .generate import request_data
    from .topics import PROXY_TOPIC
else:
    from generate import request_data
    from topics import PROXY_TOPIC

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "site" / "github.json"
ASIA_SHANGHAI = timezone(timedelta(hours=8))
ARXIV_ID = re.compile(r"https?://arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})(?!\d)")
IMPORTANT_COMMIT = re.compile(
    r"\b(?:add|release|publish|support|enable|implement|introduce|upload|update|fix|improve|refactor)\b"
    r".{0,100}\b(?:weights?|checkpoints?|lora|inference|training|pipeline|render(?:ing)?|multi[- ]?view|diffusion|noise|proxy|geometry)\b",
    re.I,
)
WEIGHT_FILE = re.compile(r"\.(?:safetensors|ckpt|pth|pt|onnx|gguf)(?:\.zip)?$", re.I)


def github(path, *, raw=False):
    headers = {"User-Agent": "VisionResearchDaily/3.0",
               "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = request_data(Request("https://api.github.com" + path, headers=headers), timeout=15)
    return data.decode("utf-8", errors="replace") if raw else json.loads(data)


def within_window(value, since, now):
    if not value:
        return False
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return since <= timestamp <= now


def repository_record(repo, topics, previous, seen):
    license_data = repo.get("license") or {}
    full_name = repo["full_name"]
    return {
        "id": str(repo["id"]),
        "name": full_name,
        "url": "https://github.com/" + full_name,
        "description": (repo.get("description") or "")[:400],
        "created_at": repo["created_at"],
        "first_seen": previous.get("first_seen", seen),
        "license": license_data.get("spdx_id") or "",
        "license_name": license_data.get("name") or "",
        "topics": sorted(set(previous.get("topics", [])) | set(topics)),
        "paper_ids": previous.get("paper_ids", []),
        **({"priority": "P0"} if PROXY_TOPIC in topics or previous.get("priority") == "P0" else {}),
    }


def release_events(repo, releases, since, now, seen):
    for release in releases:
        published = release.get("published_at")
        if release.get("draft") or not within_window(published, since, now):
            continue
        assets = [asset["name"] for asset in release.get("assets", [])]
        yield {
            "id": f"release:{release['id']}",
            "repository_id": repo["id"],
            "kind": "release",
            "date": published,
            "first_seen": seen,
            "title": release.get("name") or release["tag_name"],
            "version": release["tag_name"],
            "prerelease": bool(release.get("prerelease")),
            "weights": [name for name in assets if WEIGHT_FILE.search(name)][:10],
            "url": repo["url"] + "/releases/tag/" + quote(release["tag_name"], safe=""),
        }


def commit_events(repo, commits, since, now, seen):
    """Report potentially substantive commits, not every push or README typo."""
    for item in commits:
        commit = item.get("commit", {})
        date = (commit.get("committer") or {}).get("date")
        sha = item.get("sha", "")
        title = (commit.get("message") or "").split("\n", 1)[0].strip()
        if not re.fullmatch(r"[0-9a-f]{40}", sha) or not within_window(date, since, now):
            continue
        if not IMPORTANT_COMMIT.search(title):
            continue
        yield {
            "id": f"commit:{repo['id']}:{sha}",
            "repository_id": repo["id"], "kind": "commit", "date": date,
            "first_seen": seen, "title": title[:300], "version": sha[:7],
            "url": repo["url"] + "/commit/" + sha,
        }


def collect(config, previous, now, days):
    since = now - timedelta(days=days)
    seen = now.date().isoformat()
    previous_repos = {repo["id"]: repo for repo in previous.get("repositories", [])}
    repositories = dict(previous_repos)
    events = {event["id"]: event for event in previous.get("events", [])}
    matches = defaultdict(set)
    candidates = {}
    errors = []

    def fetch(path, label, *, raw=False, missing_ok=False):
        try:
            return github(path, raw=raw)
        except (HTTPError, URLError, TimeoutError, ValueError) as error:
            if missing_ok and isinstance(error, HTTPError) and error.code == 404:
                return None
            errors.append(label)
            detail = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
            print(f"GitHub request failed ({label}): {detail}")
            return None

    def add(repo, topic):
        if repo.get("private") or repo.get("archived") or repo.get("fork") or not repo.get("size"):
            return False
        if "source is private" in (repo.get("description") or "").lower():
            return False
        repo_id = str(repo["id"])
        candidates[repo_id] = repo
        matches[repo_id].add(topic)
        return True

    # P0 is independent of paper IDs and includes older repositories pushed recently.
    search_count = 0
    families = [(topic, queries, True) for topic, queries in config.get("p0_topics", {}).items()]
    families += [(topic, queries, False) for topic, queries in config["topics"].items()]
    for topic, queries, p0 in families:
        for query in [queries] if isinstance(queries, str) else queries:
            label = f"{topic} / {query}"
            if search_count:
                time.sleep(2.2)  # GitHub authenticated search limit: 30/min; avoid bursts.
            search_count += 1
            timestamp_field = "pushed" if p0 else "created"
            fields = "name,description,readme" if p0 else "name,description"
            search = urlencode({
                "q": f"{query} in:{fields} fork:false archived:false is:public {timestamp_field}:>={since.date()}",
                **({"sort": "updated"} if p0 else {}),
                "order": "desc",
                "per_page": 15,
            })
            result = fetch("/search/repositories?" + search, label)
            if result is None:
                continue
            if result.get("incomplete_results"):
                errors.append(label)
            items = [repo for repo in result["items"] if within_window(repo.get(timestamp_field + "_at"), since, now)]
            accepted = 0
            for repo in items:
                if not p0 and not (repo.get("description") or "").strip():
                    continue
                if accepted == 4:
                    break
                if add(repo, topic):
                    accepted += 1

    watched_ids = set()
    for name, topics in config["watch"].items():
        repo = fetch("/repos/" + name, name)
        if repo:
            for topic in [topics] if isinstance(topics, str) else topics:
                if add(repo, topic):
                    watched_ids.add(str(repo["id"]))

    for repo_id, repo in candidates.items():
        old = previous_repos.get(repo_id, {})
        record = repository_record(repo, matches[repo_id], old, seen)
        fresh = within_window(record["created_at"], since, now)
        if not old.get("paper_ids"):
            readme = fetch(f"/repos/{record['name']}/readme", record["name"] + " README", raw=True, missing_ok=True)
            if readme:
                record["paper_ids"] = sorted(set(ARXIV_ID.findall(readme)))[:25]
        repositories[repo_id] = record
        if not old:
            event_id = f"repo:{repo_id}"
            events[event_id] = {
                "id": event_id,
                "repository_id": repo_id,
                "kind": "new" if fresh else "discovered",
                "date": record["created_at"] if fresh else now.isoformat(timespec="seconds"),
                "first_seen": seen,
                "title": record["name"],
                "url": record["url"],
            }
        if repo_id in watched_ids or fresh or not old or record.get("priority") == "P0":
            releases = fetch(f"/repos/{record['name']}/releases?per_page=15", record["name"] + " Releases")
            for event in release_events(record, releases or [], since, now, seen):
                if event["id"] in events:
                    event["first_seen"] = events[event["id"]]["first_seen"]
                events[event["id"]] = event

        if record.get("priority") == "P0":
            params = urlencode({"since": since.isoformat(), "until": now.isoformat(), "per_page": 30})
            commits = fetch(f"/repos/{record['name']}/commits?" + params, record["name"] + " Commits")
            for event in commit_events(record, commits or [], since, now, seen):
                if event["id"] in events:
                    event["first_seen"] = events[event["id"]]["first_seen"]
                events[event["id"]] = event

    status = ("partial" if candidates else "failed") if errors else "ok"
    print(f"GitHub {status}: {len(candidates)} repositories checked; {len(events)} archived events")
    return {
        "status": status,
        "checked_at": now.isoformat(timespec="seconds"),
        "failed_sources": sorted(set(errors)),
        "repositories": sorted(repositories.values(), key=lambda item: item["name"].lower()),
        "events": sorted(events.values(), key=lambda item: item["date"], reverse=True),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=7, choices=range(1, 31), metavar="1–30")
    parser.add_argument("--output", type=Path, default=INDEX, help="Write to a separate index for a test run")
    args = parser.parse_args()
    config = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))["github"]
    previous = json.loads(args.output.read_text(encoding="utf-8")) if args.output.exists() else {}
    archive = collect(config, previous, datetime.now(ASIA_SHANGHAI), args.days)
    temp = args.output.with_suffix(".tmp")
    temp.write_text(json.dumps(archive, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(args.output)
    if archive["failed_sources"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

