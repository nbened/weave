# Schedule (1h 30m total) 2:35

## 0:00–0:15 — Plan the attack 2:50 end
- Define what "impact" means (not LOC, not commit count)
- Decide on 3–5 signal types we'll extract from the GitHub API
- Pick tech stack: data pipeline + dashboard
- Identify which GitHub API endpoints we need

## 0:15–0:30 — Spec out requirements & data collection 3:20 end
> big win: find out how long it takes to process this data. have the data onboard in the upload 
- Enumerate the exact API calls: PRs merged, review comments, PR reviews, issues closed, cross-team collaboration signals
- Clarify scope: last 90 days on PostHog/posthog
- Define the schema we'll store/compute on
- Write and test data fetching scripts; confirm data looks right

## 0:30–1:00 — Analysis (the meat) 3:50 end
Core idea: impact = **influence × quality × breadth**
- **Influence**: reviews left on others' PRs (with comments, not just approvals) → spreads knowledge
- **Quality**: PRs authored that got merged quickly, few revisions, and were large/complex
- **Breadth**: touched multiple areas of the codebase (diverse file paths), worked across different contributors
- **Collaboration multiplier**: authored PRs that received reviews from many people (high discussion signal)
- Normalize scores to avoid "most commits = most impact" trap
- Identify top 5 engineers with per-signal breakdown so findings are validatable

## 1:00–1:30 — UI + hosting 4:00 end
- Build single-page dashboard (React or plain HTML — whatever ships fastest)
- Show: ranked top 5 cards, per-signal bar breakdown, one-line "why" narrative per engineer
- Keep it readable at a glance for a busy engineering leader
- Deploy to Vercel / GitHub Pages / Netlify

## Polish 

---

## Key decisions

| Decision | Choice | Reason |
|---|---|---|
| Impact definition | Influence + Quality + Breadth (see above) | Avoids vanity metrics; captures what senior engineers actually do |
| Data window | Last 90 days (≥ Jan 14, 2026) | Per requirements |
| Data source | GitHub REST API (PRs, reviews, review comments, commits) | Complete, no scraping needed |
| Dashboard | Single-page, fast-loading | Fits laptop screen; <10s load requirement |
