#!/usr/bin/env python3
"""
Fetch PostHog repo data: commits from local git clone + PRs/reviews from GitHub API.
"""

import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

import requests

REPO_DIR = Path(__file__).parent / "posthog"
DATA_DIR = Path(__file__).parent / "data" / "derived"
DATE_SINCE = "2026-01-14"
DATE_UNTIL = "2026-04-14"

DATA_DIR.mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# Part 1: commits from local git clone
# ---------------------------------------------------------------------------

def parse_git_log() -> list[dict]:
    cmd = [
        "git", "log",
        f"--since={DATE_SINCE}",
        f"--until={DATE_UNTIL}",
        "--no-merges",
        "--format=COMMIT|%H|%ae|%an|%ad",
        "--date=iso-strict",
        "--numstat",
    ]
    result = subprocess.run(cmd, cwd=REPO_DIR, capture_output=True, text=True, check=True)

    commits = []
    current = None

    for line in result.stdout.splitlines():
        if line.startswith("COMMIT|"):
            if current is not None:
                commits.append(current)
            _, hash_, email, name, date = line.split("|", 4)
            current = {
                "hash": hash_,
                "author_email": email,
                "author_name": name,
                "date": date,
                "files": [],
            }
        elif line.strip() == "":
            continue
        elif current is not None:
            # numstat lines: insertions<tab>deletions<tab>path
            parts = line.split("\t", 2)
            if len(parts) == 3:
                ins, dels, path = parts
                current["files"].append({
                    "insertions": int(ins) if ins != "-" else 0,
                    "deletions": int(dels) if dels != "-" else 0,
                    "path": path,
                })

    if current is not None:
        commits.append(current)

    return commits


def run_commits():
    print("Extracting commits from local git clone...")
    commits = parse_git_log()
    out = DATA_DIR / "commits.json"
    out.write_text(json.dumps(commits, indent=2))
    print(f"  -> {len(commits)} commits written to {out}")
    return commits


# ---------------------------------------------------------------------------
# Part 2: GitHub API — PRs, reviews, review comments
# ---------------------------------------------------------------------------

def github_session() -> requests.Session:
    token = os.environ.get("GITHUB_TOKEN", "")
    s = requests.Session()
    s.headers.update({
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    if token:
        s.headers["Authorization"] = f"Bearer {token}"
    else:
        print("  WARNING: GITHUB_TOKEN not set — unauthenticated (60 req/hr limit)")
    return s


def gh_get(session: requests.Session, url: str, params: dict = None) -> dict | list:
    while True:
        r = session.get(url, params=params, timeout=30)
        if r.status_code in (403, 429):
            print("  Rate limited — sleeping 60s...")
            time.sleep(60)
            continue
        r.raise_for_status()
        return r.json()


def paginate(session: requests.Session, url: str, params: dict = None) -> list:
    params = dict(params or {})
    results = []
    page = 1
    while True:
        params["page"] = page
        data = gh_get(session, url, params)
        if not data:
            break
        results.extend(data)
        if len(data) < params.get("per_page", 100):
            break
        page += 1
        time.sleep(0.05)
    return results


def in_window(dt_str: str | None) -> bool:
    if not dt_str:
        return False
    dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    since = datetime(2026, 1, 14, tzinfo=timezone.utc)
    until = datetime(2026, 4, 15, tzinfo=timezone.utc)  # inclusive of April 14
    return since <= dt < until


def fetch_prs(session: requests.Session) -> list[dict]:
    print("Fetching merged PRs from GitHub API...")
    base = "https://api.github.com/repos/PostHog/posthog/pulls"
    prs = []
    page = 1
    exhausted = False

    while not exhausted:
        data = gh_get(session, base, {"state": "closed", "per_page": 100, "page": page, "sort": "updated", "direction": "desc"})
        if not data:
            break
        for pr in data:
            merged_at = pr.get("merged_at")
            if not merged_at:
                continue
            if in_window(merged_at):
                prs.append({
                    "number": pr["number"],
                    "title": pr["title"],
                    "author_login": pr["user"]["login"],
                    "created_at": pr["created_at"],
                    "merged_at": merged_at,
                    "additions": pr.get("additions", 0),
                    "deletions": pr.get("deletions", 0),
                })
            else:
                # PRs are sorted by updated desc; merged_at can differ — keep going
                # until merged_at is well before window
                merged_dt = datetime.fromisoformat(merged_at.replace("Z", "+00:00"))
                if merged_dt.year < 2026 or (merged_dt.year == 2026 and merged_dt.month < 1):
                    exhausted = True
                    break
        page += 1
        time.sleep(0.05)
        print(f"  page {page-1}: {len(prs)} PRs in window so far")
        if len(data) < 100:
            break

    print(f"  -> {len(prs)} merged PRs in window")
    return prs


def fetch_pr_data(session: requests.Session, pr: dict) -> tuple[list, list]:
    """Fetch reviews + review comments for a single PR. Returns (reviews, comments)."""
    num = pr["number"]

    pr_reviews = gh_get(session, f"https://api.github.com/repos/PostHog/posthog/pulls/{num}/reviews")
    reviews = [
        {
            "pr_number": num,
            "reviewer_login": rv["user"]["login"] if rv.get("user") else None,
            "state": rv["state"],
            "submitted_at": rv.get("submitted_at"),
        }
        for rv in pr_reviews
    ]

    pr_comments = paginate(session, f"https://api.github.com/repos/PostHog/posthog/pulls/{num}/comments", {"per_page": 100})
    comments = [
        {
            "pr_number": num,
            "commenter_login": c["user"]["login"] if c.get("user") else None,
            "created_at": c["created_at"],
            "body_length": len(c.get("body", "")),
        }
        for c in pr_comments
    ]

    return reviews, comments


def fetch_reviews_and_comments(session: requests.Session, prs: list[dict], workers: int = 10):
    print(f"Fetching reviews and review comments for {len(prs)} PRs (workers={workers})...")
    all_reviews = []
    all_comments = []
    lock = Lock()
    completed = 0

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fetch_pr_data, session, pr): pr for pr in prs}
        for future in as_completed(futures):
            reviews, comments = future.result()
            with lock:
                all_reviews.extend(reviews)
                all_comments.extend(comments)
                completed += 1
                if completed % 50 == 0:
                    print(f"  progress: {completed}/{len(prs)} PRs processed")

    print(f"  progress: {len(prs)}/{len(prs)} PRs processed")
    return all_reviews, all_comments


def run_api(commits: list[dict]):
    session = github_session()

    prs = fetch_prs(session)
    (DATA_DIR / "prs.json").write_text(json.dumps(prs, indent=2))
    print(f"  -> prs.json written ({len(prs)} PRs)")

    reviews, review_comments = fetch_reviews_and_comments(session, prs)
    (DATA_DIR / "reviews.json").write_text(json.dumps(reviews, indent=2))
    (DATA_DIR / "review_comments.json").write_text(json.dumps(review_comments, indent=2))
    print(f"  -> reviews.json ({len(reviews)}), review_comments.json ({len(review_comments)})")

    meta = {
        "fetch_timestamp": datetime.now(timezone.utc).isoformat(),
        "pr_count": len(prs),
        "commit_count": len(commits),
        "date_range": {"since": DATE_SINCE, "until": DATE_UNTIL},
    }
    (DATA_DIR / "meta.json").write_text(json.dumps(meta, indent=2))
    print(f"  -> meta.json written")


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys

    mode = sys.argv[1] if len(sys.argv) > 1 else "all"

    commits = []
    if mode in ("all", "commits"):
        commits = run_commits()

    if mode in ("all", "api"):
        # Load commits count for meta if we skipped Part 1
        if not commits:
            try:
                commits = json.loads((DATA_DIR / "commits.json").read_text())
            except FileNotFoundError:
                pass
        run_api(commits)

    print("Done.")
