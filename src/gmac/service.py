"""Surface-independent operations. CLI, TUI and MCP are thin wrappers over these."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Protocol
from urllib.parse import urlparse

from . import local
from .auth import default_host, resolve_token
from .config import Config
from .github import GitHub
from .gitlab import GitLab
from .models import Issue, LocalInfo, PullDetail, PullRequest, Repo, Source
from .rest import SOFT_ERRORS


class Provider(Protocol):
    """What service.py needs from a hosting provider client (GitHub and GitLab both fit)."""

    async def repos(self, source: Source) -> list[Repo]: ...
    async def pulls(self, source: Source) -> list[PullRequest]: ...
    async def issues(self, repo: str) -> list[Issue]: ...
    async def repo_pulls(self, repo: str) -> list[PullDetail]: ...
    async def pull(self, repo: str, number: int) -> PullDetail: ...
    async def aclose(self) -> None: ...


def _sources(cfg: Config, only: str | None) -> list[Source]:
    chosen = [s for s in cfg.sources if only is None or s.name.lower() == only.lower()]
    if not chosen:
        raise ValueError(
            f"no sources match {only!r}"
            if only
            else "no sources configured; run `gmac sources add`"
        )
    return chosen


class Clients:
    """One client per (provider, host), built lazily from the credential chain, closed together.

    `injected` maps a provider name to a ready client (tests, or callers sharing a connection).
    """

    def __init__(self, injected: dict[str, Provider] | None = None):
        self._injected = {k: v for k, v in (injected or {}).items() if v is not None}
        self._own: dict[tuple[str, str], Provider] = {}

    def get(self, provider: str, host: str | None = None) -> Provider:
        if provider in self._injected:
            return self._injected[provider]
        host = host or default_host(provider)
        if (provider, host) not in self._own:
            if provider == "gitlab":
                self._own[provider, host] = GitLab(resolve_token("gitlab", host), host)
            elif host == "github.com":
                self._own[provider, host] = GitHub(resolve_token("github", host))
            else:
                raise ValueError(f"GitHub Enterprise host {host!r} is not supported yet")
        return self._own[provider, host]

    async def aclose(self) -> None:
        for c in self._own.values():
            await c.aclose()


@asynccontextmanager
async def _clients(gh: Provider | None, gl: Provider | None) -> AsyncIterator[Clients]:
    clients = Clients({"github": gh, "gitlab": gl})  # type: ignore[dict-item]
    try:
        yield clients
    finally:
        await clients.aclose()


async def list_repos(
    cfg: Config,
    source: str | None = None,
    include_archived: bool = False,
    gh: Provider | None = None,
    gl: Provider | None = None,
) -> list[Repo]:
    async with _clients(gh, gl) as c:
        groups = await asyncio.gather(
            *(c.get(s.provider, s.host).repos(s) for s in _sources(cfg, source))
        )
    repos = [r for g in groups for r in g if include_archived or not r.archived]
    return sorted(repos, key=lambda r: r.pushed_at.timestamp() if r.pushed_at else 0, reverse=True)


# Review/CI state costs 2-4 API calls per PR, so list views enrich only the newest PRs, opt-in.
MAX_STATUS_LIMIT = 50
_STATUS_CONCURRENCY = 5


def _gitlab_host(p: PullRequest) -> str | None:
    """Self-hosted GitLab instance an item lives on, from its URL (GitHub: None)."""
    if p.provider != "gitlab":
        return None
    try:
        return urlparse(p.url).hostname
    except ValueError:
        return None


async def _with_status(c: Clients, prs: list[PullRequest], limit: int) -> list[PullRequest]:
    """Fill review/CI on the first `limit` PRs (bounded concurrency); failures become 'unknown'."""
    sem = asyncio.Semaphore(_STATUS_CONCURRENCY)

    async def one(p: PullRequest) -> PullRequest:
        async with sem:
            try:
                d = await c.get(p.provider, _gitlab_host(p)).pull(p.repo, p.number)
            except SOFT_ERRORS:
                return p.model_copy(update={"review": "unknown", "ci": "unknown"})
        return p.model_copy(update={"review": d.review, "ci": d.ci})

    head = await asyncio.gather(*(one(p) for p in prs[:limit]))
    return [*head, *prs[limit:]]


async def list_pulls(
    cfg: Config,
    source: str | None = None,
    gh: Provider | None = None,
    gl: Provider | None = None,
    *,
    status_limit: int = 0,
) -> list[PullRequest]:
    """Open PRs, newest first. `status_limit` > 0 adds review/CI state to that many newest PRs."""
    async with _clients(gh, gl) as c:
        groups = await asyncio.gather(
            *(c.get(s.provider, s.host).pulls(s) for s in _sources(cfg, source))
        )
        prs = [p for g in groups for p in g]
        prs.sort(key=lambda p: p.updated_at.timestamp() if p.updated_at else 0, reverse=True)
        limit = min(max(status_limit, 0), MAX_STATUS_LIMIT)
        return await _with_status(c, prs, limit) if limit else prs


async def local_info(cfg: Config, full_name: str, *, host: str | None = None) -> LocalInfo:
    """Clone location, remote and git status; disk and git work runs off the event loop.

    `host` (e.g. 'gitlab.com') disambiguates the same path on different hosts.
    """
    return await asyncio.to_thread(local.locate, full_name, cfg.roots, host)


async def list_issues(
    repo: str,
    gh: Provider | None = None,
    *,
    provider: str = "github",
    host: str | None = None,
    gl: Provider | None = None,
) -> list[Issue]:
    async with _clients(gh, gl) as c:
        return await c.get(provider, host).issues(repo)


async def list_repo_pulls(
    repo: str,
    gh: Provider | None = None,
    *,
    provider: str = "github",
    host: str | None = None,
    gl: Provider | None = None,
) -> list[PullDetail]:
    async with _clients(gh, gl) as c:
        return await c.get(provider, host).repo_pulls(repo)


async def get_pull(
    repo: str,
    number: int,
    gh: Provider | None = None,
    *,
    provider: str = "github",
    host: str | None = None,
    gl: Provider | None = None,
) -> PullDetail:
    async with _clients(gh, gl) as c:
        return await c.get(provider, host).pull(repo, number)
