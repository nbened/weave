#!/usr/bin/env python3
"""
Filter bot accounts out of reviews and review_comments.
Writes human-only versions to data/.
"""

import json
from pathlib import Path

DATA_DIR = Path(__file__).parent

# Accounts that are definitively bots regardless of [bot] suffix
KNOWN_BOTS = {
    "Copilot",
    "chatgpt-codex-connector[bot]",
    "posthog[bot]",
    "dependabot[bot]",
    "ghost",
}


def is_bot(login: str | None) -> bool:
    if not login:
        return True
    if login in KNOWN_BOTS:
        return True
    if login.endswith("[bot]"):
        return True
    return False


def filter_file(filename: str, login_field: str) -> tuple[list, int]:
    data = json.loads((DATA_DIR / filename).read_text())
    human = [r for r in data if not is_bot(r.get(login_field))]
    removed = len(data) - len(human)
    return human, removed


if __name__ == "__main__":
    reviews, r_removed = filter_file("reviews.json", "reviewer_login")
    comments, c_removed = filter_file("review_comments.json", "commenter_login")

    (DATA_DIR / "reviews_human.json").write_text(json.dumps(reviews, indent=2))
    (DATA_DIR / "review_comments_human.json").write_text(json.dumps(comments, indent=2))

    print(f"reviews:         {r_removed} bots removed -> {len(reviews)} human records")
    print(f"review_comments: {c_removed} bots removed -> {len(comments)} human records")
    print("Written: reviews_human.json, review_comments_human.json")
