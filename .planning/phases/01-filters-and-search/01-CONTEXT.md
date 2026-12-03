# Phase 1: Filters and Search - Context

**Gathered:** 2026-12-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Repos and PRs can be narrowed by structured filters and free-text search. Filtering is implemented once in `service.py` and exposed with identical parameter names on CLI flags, MCP tool arguments and API query params. The TUI and GUI add an interactive search box. Requirements: FILT-01..05. No caching (Phase 2), no doctor (Phase 3), no new data fields from providers.

</domain>

<decisions>
## Implementation Decisions

### Filter model and naming
- **D-01:** One shared filter implementation in `service.py` (a `Filter`-style model plus pure match functions), used by `list_repos` / `list_pulls`. Surfaces only translate their inputs into it.
- **D-02:** Every parameter takes a single value (no repeatable flags, no lists, no negation) with identical snake_case names on all surfaces; CLI flags are the kebab-case form (e.g. `--stale-days`). The model is shaped so list values can be added later without renaming. — **Reversibility:** reversible — adding multi-value later extends the model without renaming.
- **D-03:** Repo filters: `source`, `language`, `visibility`, `fork`, `archived`, `name` (substring), `stale_days` (no push in N days), `has_open_prs`. PR filters: `source`, `repo`, `author`, `draft`, `review`, `ci`, `idle_days`.
- **D-04:** Free-text `search` is a case-insensitive substring. Repos match `full_name`; PRs match `title`, `repo` and `author`. This is the same function the TUI and GUI search boxes use.

### has_open_prs
- **D-05:** `has_open_prs` cross-references the PR list (`list_pulls`) by repo name. No `open_prs` field is added to `Repo` and providers are not changed. The PR fetch happens only when this filter is used.

### PR age
- **D-06:** "Age" means last activity (`updated_at`), exposed as `idle_days`. No `created_at` is added to providers or models.

### Review/CI filters and the enrichment cap
- **D-07:** Filter-then-enrich: apply cheap filters first (source, repo, author, draft, idle_days, search), then enrich up to the existing cap (`MAX_STATUS_LIMIT=50`, newest first) and match `review` / `ci` on those. Using a `review` or `ci` filter turns enrichment on without `--status`.
- **D-08:** PRs whose review/CI state is `unknown` never match a `review`/`ci` filter. PRs beyond the cap are not evaluated.
- **D-09:** When the filter could not evaluate every candidate (beyond the cap or `unknown`), results carry an unchecked count. CLI prints a note to stderr, MCP and API return it as a field (without breaking the existing list shape; planner decides the envelope), TUI/GUI show it in the status line.
- **D-10:** GitHub PRs never match `review=review_required` (GitHub does not report it); documented, not worked around.

### TUI and GUI search
- **D-11:** TUI: `/` opens a filter `Input`; the active table narrows live; `Esc` clears. Free-text only; structured filters stay on CLI/MCP/API/GUI in this phase. User text is never parsed as markup.
- **D-12:** GUI keeps the instant client-side free-text box, changed to the agreed fields and case-insensitive matching. Structured filters are added as controls that call `/api/repos` and `/api/pulls` with the shared params.

### Claude's Discretion
- Exact class and function names, CLI flag short forms, the MCP/API envelope for the unchecked count, and GUI control layout.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project planning
- `.planning/ROADMAP.md` §Phase 1 — goal and 5 success criteria
- `.planning/REQUIREMENTS.md` — FILT-01..05 (FILT-02 notes on-demand enrichment within the cap)
- `.planning/PROJECT.md` — constraints: 100% coverage, escape user text, no secrets, ask before push

### Specs and architecture
- `docs/SPEC.md` — F7 (enrichment cap, per-surface defaults), F9, F10
- `docs/ARCHITECTURE.md` — layering: surfaces stay thin, logic in `service.py`
- `CLAUDE.md` — repo gates and rules

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `service.list_repos` / `service.list_pulls`: the single place to apply filters.
- `service._with_status`, `MAX_STATUS_LIMIT`, `_STATUS_CONCURRENCY`: reuse for filter-driven enrichment.
- `rest.SOFT_ERRORS`: failed lookups already degrade to `unknown`.
- `src/gmac/web/app.js:125`: existing client-side filter box (matches every column, lowercase); to be narrowed to the agreed fields.

### Established Patterns
- Surfaces (`cli.py`, `tui.py`, `screens.py`, `mcp_server.py`, `api.py`) stay thin and call `service.py`.
- Tests are offline (httpx `MockTransport`), 100% line+branch coverage, fake values only.
- User-derived text is escaped before Rich/Textual rendering.
- Models: `Repo` has no PR count; `PullRequest` has `updated_at` only; `review`/`ci` are `None` when not fetched.

### Integration Points
- CLI `repos` (`cli.py:87`) and the PRs command; MCP `list_repos`, `list_pull_requests`; API `/api/repos`, `/api/pulls`; TUI repo and PR tables; GUI tables.

</code_context>

<specifics>
## Specific Ideas

No specific requirements — open to standard approaches.

</specifics>

<deferred>
## Deferred Ideas

- Multi-value and negated filters (the model is shaped to allow it later)
- Creation-date (`created_at`) filtering
- Per-repo open-PR counts on `Repo`
- Structured filter controls in the TUI

</deferred>

---

*Phase: 1-Filters and Search*
*Context gathered: 2026-12-02*
