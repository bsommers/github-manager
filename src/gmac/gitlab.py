"""GitLab REST v4 client. Same surface as GitHub so service.py treats them alike."""

from __future__ import annotations

import re
from urllib.parse import quote

import httpx

from .models import Issue, PullDetail, PullRequest, Repo, Source
from .rest import SOFT_ERRORS, ProviderError, RestClient

DEFAULT_HOST = "gitlab.com"


class GitLabError(ProviderError):
    pass


def _enc(path: str) -> str:
    """Project and group paths ('a/b/c') go into URLs as one percent-encoded segment."""
    return quote(path, safe="")


def _user(u: dict | None) -> str:
    return (u or {}).get("username", "ghost")


_PIPELINE = {
    "success": "success",
    "success_with_warnings": "success",
    "failed": "failure",
    "canceled": "failure",
    "skipped": "none",
}
_PIPELINE_PENDING = {
    "created", "pending", "running", "preparing", "waiting_for_resource", "scheduled", "manual",
}  # fmt: skip


def _pipeline_state(mr: dict) -> str:
    status = (mr.get("head_pipeline") or {}).get("status")
    if status is None:
        return "none"
    return _PIPELINE.get(status) or ("pending" if status in _PIPELINE_PENDING else "unknown")


class GitLab(RestClient):
    error_cls = GitLabError

    def __init__(
        self,
        token: str | None,
        host: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.host = host or DEFAULT_HOST
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"  # works for PATs and OAuth tokens
        super().__init__(f"https://{self.host}/api/v4", headers, transport)

    async def repos(self, source: Source, limit: int = 500) -> list[Repo]:
        if source.kind == "org":  # a GitLab group, subgroups included
            path = f"/groups/{_enc(source.name)}/projects"
            params = {"include_subgroups": "true", "order_by": "last_activity_at"}
        else:
            path = f"/users/{_enc(source.name)}/projects"
            params = {"order_by": "last_activity_at"}
        raw = await self._paged(path, limit, **params)
        return [
            Repo(
                provider="gitlab",
                full_name=p["path_with_namespace"],
                owner=p["namespace"]["full_path"],
                private=p.get("visibility") == "private",
                archived=p.get("archived", False),
                fork="forked_from_project" in p,
                language=None,  # needs one extra call per project; not worth it for a list
                stars=p.get("star_count", 0),
                open_issues=p.get("open_issues_count", 0),
                pushed_at=p.get("last_activity_at"),
                url=p["web_url"],
            )
            for p in raw
        ]

    async def pulls(self, source: Source, limit: int = 200) -> list[PullRequest]:
        """Open MRs in a group's projects; for a user, open MRs that user authored."""
        if source.kind == "org":
            path, params = f"/groups/{_enc(source.name)}/merge_requests", {}
        else:
            path, params = "/merge_requests", {"author_username": source.name}
        raw = await self._paged(
            path, limit, state="opened", scope="all", order_by="updated_at", **params
        )
        return [self._mr(m, PullRequest) for m in raw]

    async def issues(self, repo: str, limit: int = 200) -> list[Issue]:
        raw = await self._paged(
            f"/projects/{_enc(repo)}/issues", limit, state="opened", order_by="updated_at"
        )
        return [
            Issue(
                provider="gitlab",
                repo=repo,
                number=i["iid"],
                title=i["title"],
                author=_user(i.get("author")),
                labels=list(i.get("labels", [])),
                comments=i.get("user_notes_count", 0),
                body=i.get("description") or "",
                updated_at=i["updated_at"],
                url=i["web_url"],
            )
            for i in raw
        ]

    async def repo_pulls(self, repo: str, limit: int = 200) -> list[PullDetail]:
        raw = await self._paged(
            f"/projects/{_enc(repo)}/merge_requests", limit, state="opened", order_by="updated_at"
        )
        return [self._mr(m, PullDetail, repo) for m in raw]

    async def pull(self, repo: str, number: int) -> PullDetail:
        """MR detail plus review decision (1 extra call) and CI state (free: head_pipeline)."""
        raw = await self._get(f"/projects/{_enc(repo)}/merge_requests/{number}")
        d = self._mr(raw, PullDetail, repo)
        d.ci = _pipeline_state(raw)
        d.review = await self._review(repo, number, raw)
        return d

    async def _review(self, repo: str, number: int, mr: dict) -> str:
        if mr.get("detailed_merge_status") == "requested_changes":
            return "changes_requested"
        try:
            a = await self._get(f"/projects/{_enc(repo)}/merge_requests/{number}/approvals")
            if a.get("approved"):
                return "approved"
            return "review_required" if a.get("approvals_left") else "none"
        except SOFT_ERRORS:
            return "unknown"

    @staticmethod
    def _mr(m: dict, cls: type, repo: str | None = None):
        extra = {}
        if cls is PullDetail:
            changes = re.match(r"\d+", str(m.get("changes_count") or ""))  # "1000+" when huge
            extra = {
                "head": m.get("source_branch", ""),
                "base": m.get("target_branch", ""),
                "body": m.get("description") or "",
                "created_at": m.get("created_at"),
                "changed_files": int(changes[0]) if changes else 0,
                "comments": m.get("user_notes_count", 0),
                "mergeable_state": m.get("detailed_merge_status") or "",
            }
        return cls(
            provider="gitlab",
            repo=repo or m["references"]["full"].rsplit("!", 1)[0],
            number=m["iid"],
            title=m["title"],
            author=_user(m.get("author")),
            draft=bool(m.get("draft")),
            updated_at=m["updated_at"],
            url=m["web_url"],
            **extra,
        )
