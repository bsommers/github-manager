# Phase 1: Filters and Search - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-02
**Phase:** 1-Filters and Search
**Areas discussed:** Has-open-PRs + age, Review/CI filter, Filter shape, TUI/GUI search UX

---

## Has-open-PRs

| Option | Description | Selected |
|--------|-------------|----------|
| Cross-reference PR list | Reuse list_pulls, match by repo name; no model change | ✓ |
| Add open_prs count to Repo | Extra per-repo call on GitHub | |
| You decide | | |

**User's choice:** Cross-reference PR list

## PR age

| Option | Description | Selected |
|--------|-------------|----------|
| Last activity (updated_at) | Already on every PR | ✓ |
| Creation date | Needs created_at in both providers | |
| Both | | |

**User's choice:** Last activity (updated_at)

## Review/CI filter

| Option | Description | Selected |
|--------|-------------|----------|
| Filter-then-enrich | Cheap filters first, then enrich up to 50 | ✓ |
| Enrich newest, then filter | | |

Over-cap: "Return matches + visible 'N unchecked' notice" selected (alternatives: error out, silent truncation).
Unknown state: "Never match, counted in the notice" selected (alternative: match everything unknown).

## Filter shape

| Option | Description | Selected |
|--------|-------------|----------|
| Single values, shared snake_case names | | ✓ |
| Multi-value (repeatable) flags | | |
| Single now, multi later | | |

Search fields: "Repos: full_name; PRs: title, repo, author" selected (alternatives: every displayed column, names/titles only).

## TUI/GUI search UX

TUI: "'/' opens a filter Input; live narrowing" selected (alternatives: key toggles, always-visible Input).
GUI: "Free-text client-side; structured filters via API query" selected (alternatives: all server-side, client-side only).

## Claude's Discretion

Names, flag short forms, unchecked-count envelope, GUI control layout.

## Deferred Ideas

Multi-value/negated filters, created_at filtering, per-repo PR counts, TUI structured filter controls.
