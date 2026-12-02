# GMAC (Git Manager Admin Console)

## What This Is

A central registry and coordinator for the repos and PRs of many GitHub and GitLab users and orgs, for humans and AI agents. One service layer is exposed through a CLI, a Textual TUI, an MCP server and a local GUI/API, so the same capabilities are reachable everywhere.

## Core Value

One trustworthy, fast view across all of my repos and PRs on every surface, so nothing in the fleet is lost track of.

## Requirements

### Validated

- ✓ Multi-source registry (GitHub and GitLab users/orgs) with gh/glab/env/keychain auth — M1/M2
- ✓ CLI, TUI, MCP (7 tools), GUI/API surfaces over a shared service layer — M1/M2
- ✓ Repo drill-down: local clone info, git status, issues; PR drill-down to details — M2
- ✓ GitLab provider (merge requests as !N, nested groups, self-hosted via --host) — M2
- ✓ PR review decision and CI state on all surfaces, with bounded enrichment (F7) — M3
- ✓ Single `gmac` command and installer; 100% line+branch coverage gate — M1/M2

### Active

- [ ] F9: filter and search repos and PRs (source, language, draft, author, age, state) consistently on CLI, TUI, GUI and MCP
- [ ] F8: cache provider responses (TTL, manual refresh, stale indicator) to cut API calls and rate-limit pressure
- [ ] F11: `gmac doctor` setup self-check (auth per source, gh/glab/git on PATH, config, roots)

### Out of Scope

- Native OAuth device flow — deferred until the user registers OAuth apps; login delegates to gh/glab
- GitHub Enterprise — unsupported for now
- Acting on PRs (merge, comment, review) — read-only for now

## Context

Python 3.12+, uv, Textual, Typer, FastMCP, FastAPI, httpx, pydantic. Surfaces stay thin; logic lives in `service.py`. Offline tests only (httpx MockTransport). Spec: docs/SPEC.md. Known F7 gaps: GitHub never reports review_required; TUI/GUI re-fetch enrichment on every refresh (F8 fixes this).

## Constraints

- **Security**: never commit or push secrets, never print/log tokens — standing user rule
- **Quality**: 100% line+branch coverage and `scripts/verify.sh --quick` PASS before any commit
- **Rendering**: user-derived text must be escaped before Rich/Textual rendering
- **Process**: ask before every push

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Delegate login to gh/glab | No OAuth app needed yet | — Pending |
| Thin surfaces over service.py | One implementation, four surfaces | ✓ Good |
| Milestone 3 order: filters (F9), cache (F8), then doctor (F11) | User priority | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-01 after initialization*
