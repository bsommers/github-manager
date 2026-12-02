# Requirements: GMAC

**Defined:** 2026-12-01
**Core Value:** One trustworthy, fast view across all of my repos and PRs on every surface.

## v1 Requirements (Milestone 3)

### Filters

- [ ] **FILT-01**: User can filter repos by source, language, visibility, fork/archived state, name substring, stale (no push in N days) and has-open-PRs
- [ ] **FILT-02**: User can filter PRs by source, repo, author, draft state, review state, CI state and age; review/CI filters enrich matching PRs on demand within the existing enrichment cap, and GitHub PRs never match `review_required`
- [ ] **FILT-03**: Filters are implemented once in `service.py` and exposed with the same names on CLI flags, MCP tool arguments and API query params
- [ ] **FILT-04**: TUI and GUI offer an interactive filter/search box on the repo and PR tables, with user text never parsed as markup
- [ ] **FILT-05**: Free-text search matches repo and PR titles/names case-insensitively

### Cache

- [ ] **CACHE-01**: Provider responses are cached on disk with a per-resource TTL; no token or secret is ever written to the cache
- [ ] **CACHE-02**: User can force refresh (`--refresh` on CLI, `r` in TUI, refresh button in GUI, argument on MCP) and clear the cache with a command
- [ ] **CACHE-03**: Surfaces show data age / stale indicator; a provider error falls back to stale data with a visible warning
- [ ] **CACHE-04**: PR review/CI enrichment is cached so TUI/GUI refreshes stop re-fetching unchanged PRs
- [ ] **CACHE-05**: Tests stay offline and deterministic (injectable clock and cache dir)

### Doctor

- [ ] **DOC-01**: `gmac doctor` reports per source whether auth resolves (env, keychain, gh/glab) and the API answers, without ever printing a token
- [ ] **DOC-02**: Doctor checks `git`, `gh` and `glab` on PATH, config file validity, and scan roots existence; best-effort token scope, SAML-omitted org and rate-limit checks
- [ ] **DOC-03**: Doctor prints actionable fix hints, exits non-zero on failures, and is available via MCP and `--json`

## v2 Requirements

- **OAUTH-01**: Native OAuth device flow once OAuth apps are registered
- **GHE-01**: GitHub Enterprise host support
- **ACT-01**: Act on PRs (merge, comment, review)
- **HTTP-01**: ETag conditional requests and X-RateLimit/Retry-After handling
- **GL-01**: GitLab `--deep` merge-request coverage for user sources

## Out of Scope

| Feature | Reason |
|---------|--------|
| Native OAuth | Deferred until the user registers OAuth apps |
| Writing to PRs/issues | Read-only tool for now |
| Secrets in cache or git | Standing rule: no secrets in git, never log tokens |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| FILT-01 | Phase 1 | Pending |
| FILT-02 | Phase 1 | Pending |
| FILT-03 | Phase 1 | Pending |
| FILT-04 | Phase 1 | Pending |
| FILT-05 | Phase 1 | Pending |
| CACHE-01 | Phase 2 | Pending |
| CACHE-02 | Phase 2 | Pending |
| CACHE-03 | Phase 2 | Pending |
| CACHE-04 | Phase 2 | Pending |
| CACHE-05 | Phase 2 | Pending |
| DOC-01 | Phase 3 | Pending |
| DOC-02 | Phase 3 | Pending |
| DOC-03 | Phase 3 | Pending |

**Coverage:** 13/13 v1 requirements mapped (Phase 1: 5, Phase 2: 5, Phase 3: 3). No orphans, no duplicates.

---
*Requirements defined: 2026-12-01*
