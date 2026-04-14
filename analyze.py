"""
analyze.py — compute direct_impact.json, indirect_impact.json, leaderboard.json
from data/ directory output by fetch_data.py

Signals:
  Direct impact   = code you wrote that shipped and survived (commits.json)
  Indirect impact = code review activity on others' merged PRs (reviews + review_comments)

Run: python analyze.py
"""

import json
import os
from collections import defaultdict
from datetime import datetime, timezone, timedelta

DATA_DIR = os.path.join(os.path.dirname(__file__), "data", "derived")

BOTS = {"Copilot", "github-actions", "github-actions[bot]"}

def is_bot(username):
    return "[bot]" in username or username in BOTS

def load(filename):
    path = os.path.join(DATA_DIR, filename)
    with open(path) as f:
        return json.load(f)

def load_identity_map():
    """Returns dict of email -> login (skips entries where login is null)."""
    entries = load("identity_map.json")
    return {e["email"]: e["login"] for e in entries if e.get("login")}

def save(filename, obj):
    path = os.path.join(DATA_DIR, filename)
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)
    print(f"  wrote {path} ({len(obj)} entries)")

def parse_dt(s):
    if not s:
        return None
    s = s.rstrip("Z")
    if "+" in s:
        s = s[:s.index("+")]
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)

CHURN_WINDOW_DAYS = 21

# ─────────────────────────────────────────────
# 1. DIRECT IMPACT  (from commits.json)
#    Code you wrote that shipped and survived.
#    Churn = same author touches same file again within 21 days.
# ─────────────────────────────────────────────
def compute_direct_impact(commits, email_to_login):
    author_file_timeline = defaultdict(lambda: defaultdict(list))
    author_meta = {}

    for c in commits:
        raw_email = c["author_email"]
        login = email_to_login.get(raw_email)
        if not login:
            continue  # skip authors we couldn't resolve to a GitHub login
        username = login
        display = c["author_name"]
        date = parse_dt(c["date"])
        if not date:
            continue

        if username not in author_meta:
            author_meta[username] = {
                "username": username,
                "display_name": display,
                "total_insertions": 0,
                "commits": 0,
            }

        author_meta[username]["commits"] += 1

        for f in c.get("files", []):
            ins = f.get("insertions", 0)
            if ins == 0:
                continue
            author_meta[username]["total_insertions"] += ins
            author_file_timeline[username][f["path"]].append((date, ins))

    results = []
    for username, file_map in author_file_timeline.items():
        churned = 0
        for path, events in file_map.items():
            events_sorted = sorted(events, key=lambda x: x[0])
            for i in range(len(events_sorted) - 1):
                date_a, ins_a = events_sorted[i]
                date_b, _    = events_sorted[i + 1]
                if (date_b - date_a) <= timedelta(days=CHURN_WINDOW_DAYS):
                    churned += ins_a

        meta = author_meta[username]
        total = meta["total_insertions"]
        surviving = max(0, total - churned)
        churn_rate = round(churned / total, 4) if total > 0 else 0.0

        results.append({
            "username": username,
            "display_name": meta["display_name"],
            "total_insertions": total,
            "churned_lines": churned,
            "surviving_lines": surviving,
            "churn_rate": churn_rate,
            "commits": meta["commits"],
        })

    return results

# ─────────────────────────────────────────────
# 2. INDIRECT IMPACT  (from prs + reviews + review_comments)
#    How much you improved others' code.
#    Only counts activity on PRs the reviewer didn't author.
# ─────────────────────────────────────────────
def compute_indirect_impact(prs, reviews, review_comments):
    pr_author = {p["number"]: p["author_login"] for p in prs}
    merged_prs = {p["number"] for p in prs if p.get("merged_at")}

    indirect = defaultdict(lambda: {
        "review_comments_on_others": 0,
        "formal_reviews": 0,
        "changes_requested": 0,
        "prs_reviewed": set(),
    })

    for r in reviews:
        pr_num = r["pr_number"]
        reviewer = r["reviewer_login"]
        if is_bot(reviewer):
            continue
        if pr_num not in merged_prs:
            continue
        if pr_author.get(pr_num) == reviewer:
            continue
        indirect[reviewer]["formal_reviews"] += 1
        if r["state"] == "CHANGES_REQUESTED":
            indirect[reviewer]["changes_requested"] += 1
        indirect[reviewer]["prs_reviewed"].add(pr_num)

    for c in review_comments:
        pr_num = c["pr_number"]
        commenter = c["commenter_login"]
        if is_bot(commenter):
            continue
        if pr_num not in merged_prs:
            continue
        if pr_author.get(pr_num) == commenter:
            continue
        indirect[commenter]["review_comments_on_others"] += 1
        indirect[commenter]["prs_reviewed"].add(pr_num)

    login_to_name = {p["author_login"]: p.get("author_name", p["author_login"]) for p in prs}

    results = []
    for username, d in indirect.items():
        results.append({
            "username": username,
            "display_name": login_to_name.get(username, username),
            "review_comments_on_others": d["review_comments_on_others"],
            "formal_reviews": d["formal_reviews"],
            "changes_requested": d["changes_requested"],
            "prs_reviewed": len(d["prs_reviewed"]),
        })

    return results

# ─────────────────────────────────────────────
# 3. LEADERBOARD  (percentile rank both signals, top 5)
# ─────────────────────────────────────────────
MIN_COMMITS = 5
MIN_PRS_REVIEWED = 3

def percentile_rank(value, all_values):
    """Percentage of peers this value beats. 0–100."""
    if not all_values:
        return 0
    below = sum(1 for v in all_values if v < value)
    return round(100 * below / len(all_values), 1)

def compute_leaderboard(direct_list, indirect_list):
    d_by_user = {r["username"]: r for r in direct_list}
    i_by_user = {r["username"]: r for r in indirect_list}

    all_users = set(d_by_user) | set(i_by_user)
    eligible = [
        u for u in all_users
        if d_by_user.get(u, {}).get("commits", 0) >= MIN_COMMITS
        and i_by_user.get(u, {}).get("prs_reviewed", 0) >= MIN_PRS_REVIEWED
    ]

    if not eligible:
        print("  WARNING: no users met minimum floors — lowering thresholds")
        eligible = list(all_users)

    # Direct score = surviving lines × (1 - churn_rate)
    direct_scores = [
        d_by_user.get(u, {}).get("surviving_lines", 0) * (1 - d_by_user.get(u, {}).get("churn_rate", 0))
        for u in eligible
    ]
    # Indirect score = comments + formal reviews weighted 2x
    indirect_scores = [
        i_by_user.get(u, {}).get("review_comments_on_others", 0) +
        i_by_user.get(u, {}).get("formal_reviews", 0) * 2
        for u in eligible
    ]

    leaderboard = []
    for idx, u in enumerate(eligible):
        d = d_by_user.get(u, {})
        i = i_by_user.get(u, {})
        direct_pct   = percentile_rank(direct_scores[idx],   direct_scores)
        indirect_pct = percentile_rank(indirect_scores[idx], indirect_scores)
        combined     = round((direct_pct + indirect_pct) / 2, 1)

        leaderboard.append({
            "username": u,
            "display_name": d.get("display_name") or i.get("display_name") or u,
            "direct_percentile": direct_pct,
            "indirect_percentile": indirect_pct,
            "combined_score": combined,
            # raw signals — shown on hover for traceability
            "surviving_lines": d.get("surviving_lines", 0),
            "churn_rate": d.get("churn_rate", 0),
            "commits": d.get("commits", 0),
            "review_comments_on_others": i.get("review_comments_on_others", 0),
            "formal_reviews": i.get("formal_reviews", 0),
            "prs_reviewed": i.get("prs_reviewed", 0),
        })

    leaderboard.sort(key=lambda x: x["combined_score"], reverse=True)
    for rank, entry in enumerate(leaderboard[:5], start=1):
        entry["rank"] = rank

    return leaderboard[:5]

# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────
if __name__ == "__main__":
    print("Loading data...")
    commits         = load("commits.json")
    prs             = load("prs.json")
    reviews         = load("reviews.json")
    review_comments = load("review_comments.json")

    print(f"  {len(commits)} commits, {len(prs)} PRs, {len(reviews)} reviews, {len(review_comments)} review comments")

    email_to_login = load_identity_map()
    print(f"  {len(email_to_login)} email→login mappings loaded")

    print("\nComputing direct impact...")
    direct = compute_direct_impact(commits, email_to_login)
    save("direct_impact.json", direct)

    print("\nComputing indirect impact...")
    indirect = compute_indirect_impact(prs, reviews, review_comments)
    save("indirect_impact.json", indirect)

    print("\nComputing leaderboard...")
    board = compute_leaderboard(direct, indirect)
    save("leaderboard.json", board)

    print("\nTop 5:")
    for e in board:
        print(f"  #{e['rank']} {e['display_name']} ({e['username']}) — "
              f"combined {e['combined_score']} "
              f"(direct {e['direct_percentile']}th / indirect {e['indirect_percentile']}th)")
