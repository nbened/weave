#!/usr/bin/env python3
"""
Build a unified identity map: commit author name/email -> GitHub login.

Strategy (in priority order):
  1. Extract login from GitHub noreply emails (username@users.noreply.github.com
     or ID+username@users.noreply.github.com)
  2. Match corporate emails (user@posthog.com) against PR author logins by
     checking if the local part appears as a substring of any known login
  3. Remaining unmapped authors are written to identity_map.json with login=null
     for manual review

Output: data/identity_map.json
  {
    "display_name": "Jane Smith",
    "email": "jane@posthog.com",
    "login": "janesmith"   // null if unresolved
  }
"""

import json
import re
from pathlib import Path

DATA_DIR = Path(__file__).parent

# Manual overrides for emails that can't be resolved automatically.
# Confirmed by cross-referencing commit names against PR/review activity.
MANUAL_MAP: dict[str, str] = {
    "thomas.obermueller@gmail.com": "thmsobrmlr",
    "robbie.coomber@gmail.com":     "robbie-c",
    "dev@twixes.com":               "Twixes",
    "juro.majerik@gmail.com":       "jurajmajerik",
    "kqmdjc8@gmail.com":            "ablaszkiewicz",  # Aleksander Błaszkiewicz
    "eli.r@posthog.com":            "eli-r-ph",
    "hugues@posthog.com":           "hpouillot",
    "matt@posthog.com":             "MattBro",
    "michael.k@posthog.com":        "MattPua",        # Michi / Matt Purcell
}


def extract_login_from_email(email: str) -> str | None:
    # Format: username@users.noreply.github.com
    m = re.match(r"^([A-Za-z0-9_.\-]+)@users\.noreply\.github\.com$", email)
    if m:
        return m.group(1)
    # Format: 12345+username@users.noreply.github.com
    m = re.match(r"^\d+\+([A-Za-z0-9_.\-]+)@users\.noreply\.github\.com$", email)
    if m:
        return m.group(1)
    return None


def build_map() -> list[dict]:
    commits = json.loads((DATA_DIR / "commits.json").read_text())
    prs = json.loads((DATA_DIR / "prs.json").read_text())

    known_logins = {p["author_login"].lower() for p in prs}

    # Collect unique (name, email) pairs from commits
    authors: dict[str, str] = {}  # email -> display_name (last seen)
    for c in commits:
        authors[c["author_email"]] = c["author_name"]

    identity_map = []

    for email, name in sorted(authors.items(), key=lambda x: x[1]):
        login = MANUAL_MAP.get(email) or extract_login_from_email(email)

        if not login:
            # Try matching local part of email against known logins
            local = email.split("@")[0].lower().replace(".", "").replace("-", "").replace("_", "")
            candidates = [l for l in known_logins if local in l or l in local]
            if len(candidates) == 1:
                login = candidates[0]

        identity_map.append({
            "display_name": name,
            "email": email,
            "login": login,
        })

    unresolved = sum(1 for r in identity_map if not r["login"])
    print(f"Mapped {len(identity_map) - unresolved}/{len(identity_map)} authors to a GitHub login")
    if unresolved:
        print(f"Unresolved ({unresolved}):")
        for r in identity_map:
            if not r["login"]:
                print(f"  {r['display_name']} <{r['email']}>")

    return identity_map


if __name__ == "__main__":
    identity_map = build_map()
    (DATA_DIR / "identity_map.json").write_text(json.dumps(identity_map, indent=2))
    print("Written: identity_map.json")
