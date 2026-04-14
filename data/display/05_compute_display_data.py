#!/usr/bin/env python3
"""
Compute the three display-ready JSON files from raw data:
  - direct_impact.json
  - indirect_impact.json
  - leaderboard.json

Scoring:
  Direct  = surviving_lines * (1 - churn_rate), percentile ranked
  Indirect = review_comments_on_others + (formal_reviews * 2), percentile ranked
  Combined = average of both percentiles
"""

import json
from collections import defaultdict
from pathlib import Path

RAW_DIR = Path(__file__).parent.parent / "raw"
DISPLAY_DIR = Path(__file__).parent


def load(filename: str) -> list:
    return json.loads((RAW_DIR / filename).read_text())


def percentile_rank(value: float, all_values: list[float]) -> float:
    below = sum(1 for v in all_values if v < value)
    return round(below / len(all_values) * 100, 1)


def build_display_name_map(identity_map: list[dict]) -> dict[str, str]:
    """login -> best display name we have"""
    m = {}
    for entry in identity_map:
        if entry["login"]:
            login = entry["login"].lower()
            if login not in m:
                m[login] = entry["display_name"]
    return m


if __name__ == "__main__":
    commits = load("commits.json")
    prs = load("prs.json")
    reviews = load("reviews_human.json")
    comments = load("review_comments_human.json")
    identity_map = load("identity_map.json")

    display_names = build_display_name_map(identity_map)

    # PR number -> author login (for self-review filtering)
    pr_author = {p["number"]: p["author_login"].lower() for p in prs}

    # -------------------------------------------------------------------------
    # Direct impact: per login, sum insertions/deletions from commits
    # -------------------------------------------------------------------------
    email_to_login = {
        e["email"].lower(): e["login"].lower()
        for e in identity_map if e["login"]
    }
    name_to_login = {
        e["display_name"].lower(): e["login"].lower()
        for e in identity_map if e["login"]
    }

    direct: dict[str, dict] = defaultdict(lambda: {"insertions": 0, "deletions": 0, "commits": 0})

    for c in commits:
        login = email_to_login.get(c["author_email"].lower()) or name_to_login.get(c["author_name"].lower())
        if not login:
            continue
        for f in c["files"]:
            direct[login]["insertions"] += f["insertions"]
            direct[login]["deletions"] += f["deletions"]
        direct[login]["commits"] += 1

    direct_impact = []
    for login, d in direct.items():
        ins = d["insertions"]
        dels = d["deletions"]
        surviving = max(ins - dels, 0)
        churn_rate = round(dels / ins, 4) if ins > 0 else 0.0
        direct_impact.append({
            "username": login,
            "display_name": display_names.get(login, login),
            "total_insertions": ins,
            "churned_lines": dels,
            "surviving_lines": surviving,
            "churn_rate": churn_rate,
            "commits": d["commits"],
        })

    # -------------------------------------------------------------------------
    # Indirect impact: reviews and comments on *others'* PRs
    # -------------------------------------------------------------------------
    indirect: dict[str, dict] = defaultdict(lambda: {
        "review_comments_on_others": 0,
        "formal_reviews": 0,
        "changes_requested": 0,
        "prs_reviewed": set(),
    })

    for r in reviews:
        reviewer = r["reviewer_login"].lower()
        pr_num = r["pr_number"]
        # Skip self-reviews
        if pr_author.get(pr_num) == reviewer:
            continue
        indirect[reviewer]["formal_reviews"] += 1
        if r["state"] == "CHANGES_REQUESTED":
            indirect[reviewer]["changes_requested"] += 1
        indirect[reviewer]["prs_reviewed"].add(pr_num)

    for c in comments:
        commenter = c["commenter_login"].lower()
        pr_num = c["pr_number"]
        # Skip self-comments
        if pr_author.get(pr_num) == commenter:
            continue
        indirect[commenter]["review_comments_on_others"] += 1

    # Also seed anyone who authored PRs so they appear in indirect even with 0 reviews
    for p in prs:
        login = p["author_login"].lower()
        _ = indirect[login]  # ensure key exists

    indirect_impact = []
    for login, d in indirect.items():
        indirect_impact.append({
            "username": login,
            "display_name": display_names.get(login, login),
            "review_comments_on_others": d["review_comments_on_others"],
            "formal_reviews": d["formal_reviews"],
            "changes_requested": d["changes_requested"],
            "prs_reviewed": len(d["prs_reviewed"]),
        })

    # -------------------------------------------------------------------------
    # Leaderboard: percentile rank, top 5
    # -------------------------------------------------------------------------
    direct_by_login = {d["username"]: d for d in direct_impact}
    indirect_by_login = {d["username"]: d for d in indirect_impact}
    all_logins = set(direct_by_login) | set(indirect_by_login)

    def direct_score(login: str) -> float:
        d = direct_by_login.get(login)
        if not d:
            return 0.0
        return d["surviving_lines"] * (1 - d["churn_rate"])

    def indirect_score(login: str) -> float:
        d = indirect_by_login.get(login)
        if not d:
            return 0.0
        return d["review_comments_on_others"] + (d["formal_reviews"] * 2)

    all_direct_scores = [direct_score(l) for l in all_logins]
    all_indirect_scores = [indirect_score(l) for l in all_logins]

    leaderboard = []
    for login in all_logins:
        dp = percentile_rank(direct_score(login), all_direct_scores)
        ip = percentile_rank(indirect_score(login), all_indirect_scores)
        combined = round((dp + ip) / 2, 1)
        d = direct_by_login.get(login, {})
        i = indirect_by_login.get(login, {})
        leaderboard.append({
            "username": login,
            "display_name": display_names.get(login, login),
            "rank": 0,
            "combined_score": combined,
            "direct_percentile": dp,
            "indirect_percentile": ip,
            "surviving_lines": d.get("surviving_lines", 0),
            "churn_rate": d.get("churn_rate", 0.0),
            "commits": d.get("commits", 0),
            "review_comments_on_others": i.get("review_comments_on_others", 0),
            "formal_reviews": i.get("formal_reviews", 0),
            "changes_requested": i.get("changes_requested", 0),
            "prs_reviewed": i.get("prs_reviewed", 0),
        })

    leaderboard.sort(key=lambda x: x["combined_score"], reverse=True)

    # Compute overall rank and per-dimension ranks across all contributors
    direct_ranked = sorted(all_logins, key=lambda l: direct_score(l), reverse=True)
    indirect_ranked = sorted(all_logins, key=lambda l: indirect_score(l), reverse=True)
    direct_rank_map = {login: i+1 for i, login in enumerate(direct_ranked)}
    indirect_rank_map = {login: i+1 for i, login in enumerate(indirect_ranked)}

    for i, entry in enumerate(leaderboard, 1):
        entry["rank"] = i
        entry["direct_rank"] = direct_rank_map.get(entry["username"], None)
        entry["indirect_rank"] = indirect_rank_map.get(entry["username"], None)

    top5 = leaderboard[:5]

    # -------------------------------------------------------------------------
    # Write output
    # -------------------------------------------------------------------------
    (DISPLAY_DIR / "direct_impact.json").write_text(json.dumps(direct_impact, indent=2))
    (DISPLAY_DIR / "indirect_impact.json").write_text(json.dumps(indirect_impact, indent=2))
    (DISPLAY_DIR / "leaderboard.json").write_text(json.dumps(top5, indent=2))

    print(f"direct_impact.json:   {len(direct_impact)} contributors")
    print(f"indirect_impact.json: {len(indirect_impact)} contributors")
    print(f"\nTop 5:")
    print(f"{'rank':<5} {'login':<25} {'combined':>8} {'direct%':>8} {'indirect%':>10} {'surviving':>10} {'churn':>7} {'reviews':>8}")
    print("-" * 90)
    for e in top5:
        print(f"#{e['rank']:<4} {e['username']:<25} {e['combined_score']:>8} {e['direct_percentile']:>8} {e['indirect_percentile']:>10} {e['surviving_lines']:>10} {e['churn_rate']:>7.2%} {e['formal_reviews']:>8}")
