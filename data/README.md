# Data Directory

## Folder structure

### `derived/`
Raw data extracted directly from the PostHog git clone and GitHub API. Nothing here has been shaped for display — it reflects the source of truth as faithfully as possible. Scripts that produce or refine this data live alongside the files.

### `display/`
Final, frontend-ready output. These files are the result of joining, filtering, and ranking the derived data. The frontend reads exclusively from this folder. Scripts that produce display data live here too.

---

## Analysis sequence

```
fetch_data.py                      (root)
  └─ git log + GitHub API
  └─ writes → data/derived/

data/derived/02_filter_bots.py
  └─ removes bot accounts from reviews and review comments
  └─ writes → data/derived/reviews_human.json
              data/derived/review_comments_human.json

data/derived/03_map_identities.py
  └─ maps commit author names/emails to GitHub logins
     so commits can be joined to PR/review activity
  └─ writes → data/derived/identity_map.json

data/display/04_build_rankings.py
  └─ joins commits + PRs + reviews + comments into one
     unified contributor leaderboard
  └─ writes → data/display/rankings.json
```

---

## Key files

| File | Location | Description |
|---|---|---|
| `commits.json` | derived | 6,850 non-merge commits Jan 14 – Apr 14 2026 |
| `prs.json` | derived | 1,061 merged PRs in window |
| `reviews.json` | derived | 3,616 PR reviews (includes bots) |
| `review_comments.json` | derived | 3,418 review comments (includes bots) |
| `reviews_human.json` | derived | Reviews with bots removed |
| `review_comments_human.json` | derived | Comments with bots removed |
| `identity_map.json` | derived | email/name → GitHub login mapping |
| `meta.json` | derived | Fetch timestamp and counts |
| `rankings.json` | display | Final contributor leaderboard |
