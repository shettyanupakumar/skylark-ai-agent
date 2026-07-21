# Decision Log

## Key assumptions
- **"Masked" values are relative, not absolute.** Deal values and financial
  fields are labeled "Masked" in the source data, implying they're
  anonymized/scaled. The agent is instructed to treat them as comparable
  figures for trend/ranking purposes, not as literal revenue disclosures.
- **Sector is the primary lens for founder questions.** Both boards carry
  a `Sector`/`Sector-service` field with inconsistent naming; I normalized
  both onto one canonical sector list (`board_schema.CANONICAL_SECTORS`) so
  cross-board sector queries ("energy pipeline") are actually possible.
  "Energy" itself isn't a literal sector value in the data — I mapped
  founder-speak like this onto the closest canonical sectors (Renewables,
  Powerline) via the `list_sectors` tool + system prompt instruction, rather
  than assuming a 1:1 match.
- **Deal stages collapse into a small funnel.** Raw stage labels are
  inconsistent (e.g. "N. Not relevant at the moment" vs "O. Not Relevant at
  all" both mean "lost"). I bucketed them into 8 stages
  (`STAGE_BUCKETS`) for reporting, while preserving the raw label per row for
  drill-down.
- **Junk rows are real.** The Deal Funnel data has at least one row where a
  header row bled into the data area mid-sheet. `is_probably_junk_row()`
  detects and drops these rather than treating them as a deal named
  "Deal Status".
- **Missing ≠ zero.** Wherever a numeric field couldn't be parsed (blank,
  "NA", "#VALUE!", or a unit-glued string monday.com received as free text),
  I return `None`, not `0`, so aggregates don't silently understate figures
  and quality reports can count "missing" separately from "genuinely zero."

## Trade-offs and why
- **Cleaning happens at query time, not import time.** I import the CSVs
  into monday.com nearly raw, and clean on every read. This is slower
  (adds cleaning cost per query) but means the boards actually reflect
  "real-world messy data," which is closer to what a founder's live
  monday.com looks like, and it's explicitly what the assignment is testing.
  A production version would likely do both: clean on import *and* re-validate
  on read, to reduce repeated work.
- **Tool-use over raw RAG.** Rather than dumping full board contents into
  the prompt, I gave Claude discrete tools (`get_deals`, `summarize_pipeline`,
  etc.) so it fetches only what's relevant per question and so aggregation
  math (sums, counts) happens in Python, not by asking an LLM to add up
  numbers from a wall of text.
- **In-process cache (2 min TTL), not a database.** Given the 6-hour scope,
  I didn't stand up a persistent store; each backend process caches board
  reads briefly to avoid re-hitting monday.com's rate limits on every chat
  turn. This resets on redeploy/restart.
- **Streamlit over a custom frontend.** Fastest path to a hosted, testable
  chat UI within the time budget; sacrifices UI polish for reliability of
  delivery.
- **Read-only, as specified.** No write-back to monday.com from the agent,
  per the assignment's integration requirements.

## What I'd do differently with more time
- Add semantic/fuzzy sector matching (e.g. embeddings) instead of substring
  matching, so "energy" reliably maps to the right canonical sector(s)
  without relying on the system prompt to reason about it correctly.
- Persist cleaned data + quality reports to a small database (e.g. SQLite/
  Postgres) with a scheduled sync job, instead of cleaning on every read —
  faster responses, and lets a human review flagged rows.
- Cross-board joins by client code (Deal Funnel's `Client Code` vs Work
  Order Tracker's `Customer Code`) to answer questions like "which deals
  converted into active work orders" — I built the plumbing for this
  (both boards expose a normalized customer/client code) but didn't wire
  up a dedicated join tool given time constraints.
- Add automated tests for `data_cleaning.py` (it's the highest-risk, most
  testable part of the system) and a small eval set of founder questions
  with expected tool calls, to catch regressions in agent behavior.
- Handle monday.com API complexity limits more robustly for very large
  boards (current pagination is correct but not complexity-budget-aware).

## How I interpreted "leadership updates"
I treated this as: the agent should be able to produce a structured
briefing on demand (triggered by phrases like "leadership update" or
"board summary") — headline, pipeline snapshot, revenue/collections
snapshot, data-quality caveats, and suggested next actions — all grounded
in the same live tool calls as normal chat, not a separate static report
generator. This keeps "prepare data for leadership" inside the
conversational agent rather than building a second export/reporting
pipeline, which seemed like the right scope for a 6-hour prototype. A
natural next step would be exporting that briefing to PDF/Slack/email.
