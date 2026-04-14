# Deliverable

## What we're building
A single-page dashboard that answers: **who are the 5 most impactful engineers at PostHog over the last 90 days?**

Audience: busy engineering leader. Fits one laptop screen. No scrolling.

---

## Data model
Three JSON files, all linked by a common `username` key (GitHub login):

### `direct_impact.json`
Code you wrote that shipped and survived.
```json
{
  "username": "jordan-mryyan",
  "display_name": "Jordan Mryyan",
  "total_insertions": 5234,
  "churned_lines": 312,
  "surviving_lines": 4922,
  "churn_rate": 0.060,
  "commits": 42
}
```

### `indirect_impact.json`
How much you improved others' code via reviews.
```json
{
  "username": "michael-matloka",
  "display_name": "Michael Matloka",
  "review_comments_on_others": 87,
  "formal_reviews": 43,
  "changes_requested": 12,
  "prs_reviewed": 31
}
```

### `leaderboard.json`
Top 5 only. Combined score = average of direct and indirect percentile ranks.
```json
{
  "username": "jordan-mryyan",
  "display_name": "Jordan Mryyan",
  "rank": 1,
  "combined_score": 89.5,
  "direct_percentile": 99.0,
  "indirect_percentile": 80.0,
  "surviving_lines": 4922,
  "churn_rate": 0.060,
  "commits": 42,
  "review_comments_on_others": 87,
  "formal_reviews": 43,
  "prs_reviewed": 31
}
```

---

## Frontend layout (single page, no scroll)

```
┌─────────────────────────────────────────────────────────┐
│  PostHog Engineer Impact  · Last 90 days                │
│                                                         │
│  ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐         │
│  │  #1  │ │  #2  │ │  #3  │ │  #4  │ │  #5  │         │
│  │ Name │ │ Name │ │ Name │ │ Name │ │ Name │         │
│  │  89  │ │  85  │ │  79  │ │  74  │ │  68  │  ← combined score   │
│  │D: 99 │ │D: 90 │ │ ...  │ │ ...  │ │ ...  │  ← direct / indirect│
│  │I: 80 │ │I: 80 │ │      │ │      │ │      │         │
│  └──────┘ └──────┘ └──────┘ └──────┘ └──────┘         │
│  hover on card → shows raw numbers + one-line why       │
│                                                         │
│  ┌────────────────────────────┐  ┌────────────────────┐ │
│  │ Direct Impact              │  │ Indirect Impact    │ │
│  │ Stacked bar per engineer   │  │ Bar chart          │ │
│  │ green = surviving lines    │  │ review comments    │ │
│  │ red = churned lines        │  │ on others' merged  │ │
│  │                            │  │ PRs, ranked        │ │
│  └────────────────────────────┘  └────────────────────┘ │
└─────────────────────────────────────────────────────────┘
```

## Hover tooltip on leaderboard card
Shows raw signal breakdown so findings are traceable:
- Surviving lines: X (churn rate: Y%)
- PRs reviewed: Z | Review comments: W
- "Ranked Nth for direct, Nth for indirect among 169 contributors"

## Scoring logic (for the other agent to know)
- **Direct score** = surviving_lines × (1 - churn_rate), then percentile ranked
- **Indirect score** = review_comments_on_others + (formal_reviews × 2), then percentile ranked
- **Combined** = average of both percentiles (0–100)
- Bots filtered out
- Common key across all three files: GitHub login (`username`)

## Key constraints
- Must load in <10s → serve pre-computed JSON as static assets, no live API calls
- Every number must be explainable inline — no orphan scores
- Exactly top 5, no scrolling
