# Requirements: GMAC

**Defined:** 2026-12-01
**Core Value:** One trustworthy, fast view across all of my repos and PRs on every surface.

## v1 Requirements (Milestone 3)

### Filters

- [ ] **FILT-01**: User can filter repos by source, language, visibility, fork/archived state and name substring
- [ ] **FILT-02**: User can filter PRs by source, repo, author, draft state, review state, CI state and age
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
- [ ] **DOC-02**: Doctor checks `git`, `gh` and `glab` on PATH, config file validity, and scan roots existence
- [ ] **DOC-03**: Doctor prints actionable fix hints, exits non-zero on failures, and is available via MCP and `--json`

## v2 Requirements

- **OAUTH-01**: Native OAuth device flow once OAuth apps are registered
- **GHE-01**: GitHub Enterprise host support
- **ACT-01**: Act on PRs (merge, comment, review)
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
| FILT-01..05 | TBD | Pending |
| CACHE-01..05 | TBD | Pending |
| DOC-01..03 | TBD | Pending |

---
*Requirements defined: 2026-12-01*
