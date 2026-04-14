# Why These Two Signals

## Our metric choices

**1. Authorship Quality — surviving net additions (churn-adjusted)**
**2. Review Influence — substantive review comments on others' merged PRs**

---

## The reasoning

- **Starting intuition**: lines written don't mean anything if removed. A high-output, low-churn author is doing something right. Low-churn code has *survived peer scrutiny and time* — a proxy for Lindy: the longer it stands, the more likely it was a good call.

- **Research pressure-tested this**: Nagappan & Ball (2005, IEEE) showed code churn is one of the strongest predictors of defects. Every major tool — LinearB (21-day window), Pluralsight Flow (30-day window) — uses churn as a core quality signal. This is not an arbitrary choice; it has the deepest empirical backing of any Git-derivable metric.

- **But churn measures quality, not impact.** Research pressure changed our framing. Pluralsight's own "Impact" score is closer to effort/difficulty than delivered value. We needed a second signal that captures *influence on the codebase beyond your own lines*.

- **Review influence fills that gap.** Senior engineers at healthy companies spend more time reviewing than writing. The SPACE framework (Microsoft Research + GitHub, ACM Queue 2021) names "collaboration" as one of five validated dimensions of productivity — review comments are the only GitHub-derivable proxy for it.

- **We explicitly rejected**: raw LOC (language-dependent, no quality signal, actively gamed), commit count (gameable, doesn't reflect difficulty), active days alone (measures presence, not contribution). These are what LinearB, Swarmia, and the SPACE authors explicitly flag as misleading individual metrics.

- **The 90-day window limits Lindy.** True Lindy requires years. Within 90 days, churn mostly measures "did this survive the immediate review cycle" — which is still useful, but we name it as a constraint, not a flaw.

- **What we can't see from GitHub alone**: infra engineers whose 10-line config change unblocks 50 people; mentorship; design decisions; architecture that never touches a file. Fixing this requires Linear/Notion/Slack integrations. We flag it as a limitation with a concrete fix path, not just a caveat.

- **Competition validation**: Jellyfish benchmarks 78k engineers across 11k teams; LinearB tracks 847k branches. Both converge on composite scores, not single metrics. No serious tool uses one number — and neither do we.
