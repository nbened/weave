#!/usr/bin/env python3
"""
Build unified contributor rankings from all data sources.

Scores per contributor (by GitHub login):
  - commits:         number of commits authored
  - prs_opened:      number of PRs merged
  - reviews_given:   number of human reviews left
  - comments_given:  number of human review comments left

Outputs data/rankings.json — array sorted by total activity descending.
"""

import json
from collections import defaultdict
from pathlib import Path

DERIVED_DIR = Path(__file__).parent.parent / "derived"
DISPLAY_DIR = Path(__file__).parent


def load(filename: str) -> list:
    return json.loads((DERIVED_DIR / filename).read_text())


def build_login_lookup(identity_map: list[dict]) -> dict[str, str]:
    """email -> login, display_name -> login (best effort)"""
    lookup = {}
    for entry in identity_map:
        if entry["login"]:
            lookup[entry["email"].lower()] = entry["login"].lower()
            lookup[entry["display_name"].lower()] = entry["login"].lower()
    return lookup


if __name__ == "__main__":
    commits = load("commits.json")
    prs = load("prs.json")
    reviews = load("reviews_human.json")
    comments = load("review_comments_human.json")
    identity_map = load("identity_map.json")

    login_lookup = build_login_lookup(identity_map)

    scores: dict[str, dict] = defaultdict(lambda: {
        "login": "",
        "commits": 0,
        "prs_opened": 0,
        "reviews_given": 0,
        "comments_given": 0,
    })

    # Commits
    for c in commits:
        login = login_lookup.get(c["author_email"].lower()) or login_lookup.get(c["author_name"].lower())
        if not login:
            continue
        scores[login]["login"] = login
        scores[login]["commits"] += 1

    # PRs
    for p in prs:
        login = p["author_login"].lower()
        scores[login]["login"] = login
        scores[login]["prs_opened"] += 1

    # Reviews
    for r in reviews:
        login = r["reviewer_login"].lower()
        scores[login]["login"] = login
        scores[login]["reviews_given"] += 1

    # Comments
    for c in comments:
        login = c["commenter_login"].lower()
        scores[login]["login"] = login
        scores[login]["comments_given"] += 1

    ranked = sorted(
        scores.values(),
        key=lambda x: x["commits"] + x["prs_opened"] + x["reviews_given"] + x["comments_given"],
        reverse=True,
    )

    for entry in ranked:
        entry["total"] = entry["commits"] + entry["prs_opened"] + entry["reviews_given"] + entry["comments_given"]

    (DISPLAY_DIR / "rankings.json").write_text(json.dumps(ranked, indent=2))

    print(f"Rankings built for {len(ranked)} contributors")
    print(f"\nTop 10:")
    print(f"{'login':<25} {'commits':>7} {'prs':>5} {'reviews':>8} {'comments':>9} {'total':>6}")
    print("-" * 65)
    for e in ranked[:10]:
        print(f"{e['login']:<25} {e['commits']:>7} {e['prs_opened']:>5} {e['reviews_given']:>8} {e['comments_given']:>9} {e['total']:>6}")

    print("\nWritten: rankings.json")
