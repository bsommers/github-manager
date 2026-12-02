# Roadmap: GMAC

## Overview

GMAC already gives one view across all repos and PRs on CLI, TUI, MCP and GUI. Milestone 3 makes that view faster to use, cheaper to run and easier to trust. First, users can narrow repos and PRs with the same filters on every surface (F9). Next, an on-disk cache with TTL, manual refresh and stale indicators removes redundant API calls and rate-limit pressure (F8). Last, `gmac doctor` tells users whether setup is healthy and how to fix it when it is not (F11). The order is the user's priority: filters, then cache, then doctor. Every phase closes with `scripts/verify.sh --quick` at PASS and 100% line+branch coverage, with offline tests only.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [ ] **Phase 1: Filters and Search** - Repos and PRs filterable and searchable with identical names on CLI, MCP, API, TUI and GUI
- [ ] **Phase 2: Response Cache** - Cached provider responses with TTL, refresh, stale indicators and cached PR enrichment
- [ ] **Phase 3: Doctor** - `gmac doctor` setup self-check with fix hints, `--json` and MCP

## Phase Details

### Phase 1: Filters and Search
**Goal**: Users can narrow repos and PRs to what they care about, using one filter implementation in `service.py` that CLI flags, MCP arguments and API query params all share, plus interactive search in the TUI and GUI
**Depends on**: Nothing (first phase)
**Requirements**: FILT-01, FILT-02, FILT-03, FILT-04, FILT-05
**Success Criteria** (what must be TRUE):
  1. User can list repos filtered by source, language, visibility, fork/archived state and name substring, and list PRs filtered by source, repo, author, draft state, review state, CI state and age, and see only matching rows (also in `--json` output)
  2. The same filter returns the same results from the CLI, the MCP tools and the GUI API, and the filter parameters have identical names on all three
  3. User can type in a filter/search box on the repo and PR tables in the TUI and GUI and the table narrows to matching rows
  4. Text typed into a filter box or contained in a repo/PR title (for example `[red]` or `[bold]`) is shown literally and never interpreted as markup
  5. Free-text search matches repo and PR titles/names regardless of letter case on every surface
**Plans**: TBD
**UI hint**: yes

### Phase 2: Response Cache
**Goal**: Users get fast, rate-limit-friendly responses from an on-disk cache that never holds secrets, can be refreshed or cleared on demand, and always shows how fresh the data is
**Depends on**: Phase 1
**Requirements**: CACHE-01, CACHE-02, CACHE-03, CACHE-04, CACHE-05
**Success Criteria** (what must be TRUE):
  1. After a first listing, repeating it within the TTL makes no provider API calls and returns the same data, and after the TTL expires the data is fetched again
  2. User can force a refresh (`--refresh` on the CLI, `r` in the TUI, the refresh button in the GUI, an argument on MCP) and can clear the whole cache with one command, and the cache directory contains no token or secret
  3. Every surface shows the age of the data or a stale indicator, and when a provider call fails the user still sees the last cached data with a visible warning instead of an error or an empty view
  4. Refreshing the TUI or GUI re-fetches review/CI status only for PRs that changed, not for every PR on every refresh
  5. The offline test suite covers TTL expiry, forced refresh, clear and stale fallback deterministically using an injected clock and cache directory, and `scripts/verify.sh --quick` reports PASS at 100% coverage
**Plans**: TBD
**UI hint**: yes

### Phase 3: Doctor
**Goal**: Users can run one command to learn whether GMAC is set up correctly, with live (not cache-served) provider checks and a concrete fix for each problem found
**Depends on**: Phase 2
**Requirements**: DOC-01, DOC-02, DOC-03
**Success Criteria** (what must be TRUE):
  1. `gmac doctor` shows, for each source, whether auth resolves (env, keychain, gh/glab) and whether the provider API answers a live request, and never prints a token
  2. `gmac doctor` shows whether `git`, `gh` and `glab` are found on PATH, whether the config file is valid, and whether each scan root exists
  3. Each failing check prints an actionable fix hint, and the command exits non-zero when any check fails and zero when all pass
  4. User can get the same results as `gmac doctor --json` and through an MCP tool
**Plans**: TBD

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Filters and Search | 0/0 | Not started | - |
| 2. Response Cache | 0/0 | Not started | - |
| 3. Doctor | 0/0 | Not started | - |
