from __future__ import annotations

import httpx

from .models import Issue, PullDetail, PullRequest, Repo, Source
from .rest import SOFT_ERRORS, ProviderError, RestClient

API = "https://api.github.com"


class GitHubError(ProviderError):
    pass


def _login(user: dict | None) -> str:
    return (user or {}).get("login", "ghost")  # deleted accounts come back as null


def _review_state(reviews: list[dict]) -> str:
    """Decision from each reviewer's latest decisive review (comments don't count)."""
    latest: dict[str, str] = {}
    for r in reviews:
        who, state = _login(r.get("user")), r.get("state")
        if state in ("APPROVED", "CHANGES_REQUESTED"):
            latest[who] = state
        elif state == "DISMISSED":
            latest.pop(who, None)
    if "CHANGES_REQUESTED" in latest.values():
        return "changes_requested"
    return "approved" if latest else "none"


def _check_state(run: dict) -> str:
    if run.get("status") != "completed":
        return "pending"
    return "success" if run.get("conclusion") in ("success", "neutral", "skipped") else "failure"


def _worst(states: list[str]) -> str:
    for s in ("failure", "unknown", "pending", "success"):
        if s in states:
            return s
    return "none"


class GitHub(RestClient):
    error_cls = GitHubError

    def __init__(self, token: str | None, transport: httpx.AsyncBaseTransport | None = None):
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        super().__init__(API, headers, transport)

    async def repos(self, source: Source, limit: int = 500) -> list[Repo]:
        path = (
            f"/orgs/{source.name}/repos" if source.kind == "org" else f"/users/{source.name}/repos"
        )
        raw = await self._paged(path, limit, sort="pushed")
        return [
            Repo(
                full_name=r["full_name"],
                owner=r["owner"]["login"],
                private=r["private"],
                archived=r["archived"],
                fork=r["fork"],
                language=r["language"],
                stars=r["stargazers_count"],
                open_issues=r["open_issues_count"],
                pushed_at=r["pushed_at"],
                url=r["html_url"],
            )
            for r in raw
        ]

    async def pulls(self, source: Source, limit: int = 200) -> list[PullRequest]:
        """Open PRs across every repo of a source, via one search query."""
        qualifier = "org" if source.kind == "org" else "user"
        raw = await self._paged(
            "/search/issues",
            limit,
            q=f"is:pr is:open archived:false {qualifier}:{source.name}",
            sort="updated",
        )
        return [
            PullRequest(
                repo=i["repository_url"].removeprefix(f"{API}/repos/"),
                number=i["number"],
                title=i["title"],
                author=_login(i["user"]),
                draft=i.get("draft", False),
                updated_at=i["updated_at"],
                url=i["html_url"],
            )
            for i in raw
        ]

    async def issues(self, repo: str, limit: int = 200) -> list[Issue]:
        raw = await self._paged(f"/repos/{repo}/issues", limit, state="open", sort="updated")
        return [
            Issue(
                repo=repo,
                number=i["number"],
                title=i["title"],
                author=_login(i["user"]),
                labels=[lbl["name"] for lbl in i["labels"]],
                comments=i["comments"],
                body=i["body"] or "",
                updated_at=i["updated_at"],
                url=i["html_url"],
            )
            for i in raw
            if "pull_request" not in i  # the issues endpoint also returns PRs
        ]

    async def repo_pulls(self, repo: str, limit: int = 200) -> list[PullDetail]:
        raw = await self._paged(
            f"/repos/{repo}/pulls", limit, state="open", sort="updated", direction="desc"
        )
        return [self._pull(repo, p) for p in raw]

    async def pull(self, repo: str, number: int) -> PullDetail:
        """PR detail plus review decision and CI state (3 extra calls, each degrading to unknown)."""
        raw = await self._get(f"/repos/{repo}/pulls/{number}")
        d = self._pull(repo, raw)
        d.review = await self._review(repo, number)
        sha = (raw.get("head") or {}).get("sha")
        d.ci = await self._ci(repo, sha) if sha else "unknown"
        return d

    async def _review(self, repo: str, number: int) -> str:
        try:
            return _review_state(await self._paged(f"/repos/{repo}/pulls/{number}/reviews", 300))
        except SOFT_ERRORS:
            return "unknown"

    async def _ci(self, repo: str, sha: str) -> str:
        """Combine the legacy commit status and check runs: failure > unknown > pending > success."""
        states: list[str] = []
        try:
            s = await self._get(f"/repos/{repo}/commits/{sha}/status")
            if s.get("total_count"):
                states.append(
                    {"success": "success", "pending": "pending"}.get(s.get("state"), "failure")
                )
        except SOFT_ERRORS:
            states.append("unknown")
        try:
            runs = await self._get(f"/repos/{repo}/commits/{sha}/check-runs", per_page=100)
            states += [_check_state(r) for r in runs.get("check_runs", [])]
        except SOFT_ERRORS:
            states.append("unknown")
        return _worst(states)

    @staticmethod
    def _pull(repo: str, p: dict) -> PullDetail:
        return PullDetail(
            repo=repo,
            number=p["number"],
            title=p["title"],
            author=_login(p["user"]),
            draft=p.get("draft", False),
            updated_at=p["updated_at"],
            url=p["html_url"],
            head=p["head"]["ref"],
            base=p["base"]["ref"],
            body=p.get("body") or "",
            created_at=p.get("created_at"),
            additions=p.get("additions", 0),
            deletions=p.get("deletions", 0),
            changed_files=p.get("changed_files", 0),
            commits=p.get("commits", 0),
            comments=p.get("comments", 0) + p.get("review_comments", 0),
            mergeable_state=p.get("mergeable_state") or "",
        )
