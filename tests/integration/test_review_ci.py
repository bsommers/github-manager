"""F7: review decision and CI state per PR (GitHub + GitLab), bounded and degrading."""

import re

import httpx
import pytest
from test_gitlab_client import MR
from typer.testing import CliRunner

from conftest import PR
from gmac import cli, service
from gmac.config import Config
from gmac.github import GitHub, _check_state
from gmac.gitlab import GitLab, _pipeline_state
from gmac.models import PullRequest, Source

pytestmark = pytest.mark.integration

GH_PULL = {
    "number": 7,
    "title": "Fix",
    "user": {"login": "me"},
    "updated_at": "2026-01-02T03:04:05Z",
    "html_url": "https://github.com/o/r/pull/7",
    "head": {"ref": "f", "sha": "abc"},
    "base": {"ref": "main"},
}


def gh_with(reviews=None, status=None, runs=None, pull=GH_PULL, fail=()):
    """GitHub client whose endpoints answer from the given payloads; `fail` lists 500 suffixes."""
    calls = []

    def h(req):
        p = req.url.path
        calls.append(p)
        if any(p.endswith(f) for f in fail):
            return httpx.Response(500, json={"message": "boom"})
        if p.endswith("/reviews"):
            return httpx.Response(200, json=reviews or [])
        if p.endswith("/status"):
            return httpx.Response(200, json=status or {"total_count": 0, "state": "pending"})
        if p.endswith("/check-runs"):
            return httpx.Response(200, json={"check_runs": runs or []})
        if p.endswith("/pulls"):
            return httpx.Response(200, json=[pull])
        return httpx.Response(200, json=pull)

    return GitHub("fake", transport=httpx.MockTransport(h)), calls


def rv(user, state):
    return {"user": {"login": user}, "state": state}


@pytest.mark.parametrize(
    ("reviews", "want"),
    [
        ([], "none"),
        ([rv("a", "COMMENTED")], "none"),
        ([rv("a", "APPROVED")], "approved"),
        ([rv("a", "APPROVED"), rv("b", "CHANGES_REQUESTED")], "changes_requested"),
        ([rv("b", "CHANGES_REQUESTED"), rv("b", "APPROVED")], "approved"),  # latest wins
        ([rv("b", "CHANGES_REQUESTED"), rv("b", "DISMISSED")], "none"),
        ([{"user": None, "state": "APPROVED"}], "approved"),
    ],
)
async def test_github_review_decision(reviews, want):
    gh, _ = gh_with(reviews=reviews)
    async with gh:
        assert (await gh.pull("o/r", 7)).review == want


@pytest.mark.parametrize(
    ("status", "runs", "want"),
    [
        (None, [], "none"),
        ({"total_count": 1, "state": "success"}, [], "success"),
        ({"total_count": 1, "state": "pending"}, [], "pending"),
        ({"total_count": 1, "state": "failure"}, [], "failure"),
        (None, [{"status": "completed", "conclusion": "success"}], "success"),
        (None, [{"status": "completed", "conclusion": "skipped"}], "success"),
        (None, [{"status": "in_progress"}], "pending"),
        (
            {"total_count": 1, "state": "success"},
            [{"status": "completed", "conclusion": "timed_out"}],
            "failure",
        ),
    ],
)
async def test_github_ci_combines_status_and_checks(status, runs, want):
    gh, _ = gh_with(status=status, runs=runs)
    async with gh:
        assert (await gh.pull("o/r", 7)).ci == want


def test_check_state_helper_covers_unfinished_and_failed():
    assert _check_state({"status": "queued"}) == "pending"
    assert _check_state({"status": "completed", "conclusion": None}) == "failure"


async def test_github_pull_uses_three_extra_calls_and_head_sha():
    gh, calls = gh_with()
    async with gh:
        await gh.pull("o/r", 7)
        assert calls == [
            "/repos/o/r/pulls/7",
            "/repos/o/r/pulls/7/reviews",
            "/repos/o/r/commits/abc/status",
            "/repos/o/r/commits/abc/check-runs",
        ]
        calls.clear()
        await gh.repo_pulls("o/r")  # list view never pays for status
        assert calls == ["/repos/o/r/pulls"]


async def test_github_degrades_to_unknown_on_errors():
    gh, _ = gh_with(fail=("/reviews", "/status", "/check-runs"))
    async with gh:
        d = await gh.pull("o/r", 7)
    assert (d.review, d.ci) == ("unknown", "unknown")
    assert d.title == "Fix"  # the PR itself still loads


async def test_github_one_failed_ci_source_is_unknown_unless_failure_seen():
    gh, _ = gh_with(fail=("/status",), runs=[{"status": "completed", "conclusion": "success"}])
    async with gh:
        assert (await gh.pull("o/r", 7)).ci == "unknown"
    gh, _ = gh_with(fail=("/status",), runs=[{"status": "completed", "conclusion": "failure"}])
    async with gh:
        assert (await gh.pull("o/r", 7)).ci == "failure"
    gh, _ = gh_with(fail=("/check-runs",), status={"total_count": 1, "state": "success"})
    async with gh:
        assert (await gh.pull("o/r", 7)).ci == "unknown"


async def test_github_missing_head_sha_is_unknown_ci():
    gh, calls = gh_with(pull={**GH_PULL, "head": {"ref": "f"}})
    async with gh:
        assert (await gh.pull("o/r", 7)).ci == "unknown"
    assert not any("commits" in c for c in calls)


async def test_github_malformed_payloads_degrade():
    def h(req):
        if req.url.path.endswith("/pulls/7"):
            return httpx.Response(200, json=GH_PULL)
        return httpx.Response(200, json=["not", "a", "dict"])

    async with GitHub("fake", transport=httpx.MockTransport(h)) as gh:
        d = await gh.pull("o/r", 7)
    assert d.ci == "unknown"


# ---- GitLab ----


def gl_with(approvals=None, mr=MR, fail=False):
    calls = []

    def h(req):
        calls.append(req.url.path)
        if req.url.path.endswith("/approvals"):
            if fail:
                return httpx.Response(403, json={"message": "no"})
            return httpx.Response(200, json=approvals or {})
        return httpx.Response(200, json=mr)

    return GitLab("fake", "gitlab.example.com", transport=httpx.MockTransport(h)), calls


@pytest.mark.parametrize(
    ("approvals", "want"),
    [
        ({"approved": True, "approvals_left": 0}, "approved"),
        ({"approved": False, "approvals_left": 1}, "review_required"),
        ({"approved": False, "approvals_left": 0}, "none"),
    ],
)
async def test_gitlab_review_from_approvals(approvals, want):
    gl, calls = gl_with(approvals)
    async with gl:
        assert (await gl.pull("grp/sub/proj", 12)).review == want
    assert len(calls) == 2  # MR + approvals


async def test_gitlab_requested_changes_needs_no_extra_call():
    gl, calls = gl_with(mr={**MR, "detailed_merge_status": "requested_changes"})
    async with gl:
        assert (await gl.pull("grp/sub/proj", 12)).review == "changes_requested"
    assert len(calls) == 1


async def test_gitlab_approvals_denied_is_unknown():
    gl, _ = gl_with(fail=True)
    async with gl:
        assert (await gl.pull("grp/sub/proj", 12)).review == "unknown"


@pytest.mark.parametrize(
    ("pipeline", "want"),
    [
        (None, "none"),
        ({"status": "success"}, "success"),
        ({"status": "failed"}, "failure"),
        ({"status": "canceled"}, "failure"),
        ({"status": "running"}, "pending"),
        ({"status": "manual"}, "pending"),
        ({"status": "skipped"}, "none"),
        ({"status": "weird-new-status"}, "unknown"),
    ],
)
def test_gitlab_pipeline_mapping(pipeline, want):
    assert _pipeline_state({"head_pipeline": pipeline}) == want


async def test_gitlab_pull_ci_from_head_pipeline():
    gl, _ = gl_with({}, mr={**MR, "head_pipeline": {"status": "failed"}})
    async with gl:
        assert (await gl.pull("grp/sub/proj", 12)).ci == "failure"


# ---- service: bounded, opt-in enrichment ----

CFG = Config(sources=[Source(name="o", kind="org")])


def many_prs_gh(n, fail_numbers=()):
    calls = []

    def h(req):
        p = req.url.path
        calls.append(p)
        if p == "/search/issues":
            items = [
                {**PR, "number": i, "updated_at": f"2026-01-01T00:{59 - i:02d}:00Z"}
                for i in range(1, n + 1)
            ]
            return httpx.Response(200, json={"items": items})
        m = re.search(r"/pulls/(\d+)$", p)
        number = int(m[1]) if m else 0
        if number in fail_numbers:
            return httpx.Response(404, json={"message": "nope"})
        if p.endswith("/reviews"):
            return httpx.Response(200, json=[rv("a", "APPROVED")])
        if p.endswith("/status"):
            return httpx.Response(200, json={"total_count": 1, "state": "success"})
        if p.endswith("/check-runs"):
            return httpx.Response(200, json={"check_runs": []})
        return httpx.Response(200, json={**GH_PULL, "number": number})

    return GitHub("fake", transport=httpx.MockTransport(h)), calls


async def test_list_pulls_is_not_enriched_by_default():
    gh, calls = many_prs_gh(3)
    prs = await service.list_pulls(CFG, gh=gh)
    assert all(p.review is None and p.ci is None for p in prs)
    assert calls == ["/search/issues"]


async def test_status_limit_bounds_enrichment_to_newest_prs():
    gh, calls = many_prs_gh(5)
    prs = await service.list_pulls(CFG, gh=gh, status_limit=2)
    assert [p.number for p in prs] == [1, 2, 3, 4, 5]
    assert [(p.review, p.ci) for p in prs[:2]] == [("approved", "success")] * 2
    assert all(p.review is None for p in prs[2:])
    assert len(calls) == 1 + 2 * 4  # search + 4 calls for each enriched PR


async def test_status_limit_is_capped_and_failures_become_unknown():
    gh, calls = many_prs_gh(service.MAX_STATUS_LIMIT + 5, fail_numbers=(2,))
    prs = await service.list_pulls(CFG, gh=gh, status_limit=10_000)
    assert sum(p.review is not None for p in prs) == service.MAX_STATUS_LIMIT
    assert (prs[1].review, prs[1].ci) == ("unknown", "unknown")
    assert (prs[0].review, prs[0].ci) == ("approved", "success")


async def test_enrichment_routes_gitlab_by_item_host():
    def h(req):
        if req.url.path.endswith("/approvals"):
            return httpx.Response(200, json={"approved": True})
        if req.url.path.endswith("/merge_requests/12"):
            return httpx.Response(200, json=MR)
        return httpx.Response(200, json=[MR])

    gl = GitLab("fake", "gitlab.example.com", transport=httpx.MockTransport(h))
    cfg = Config(
        sources=[Source(name="g", kind="org", provider="gitlab", host="gitlab.example.com")]
    )
    [p] = await service.list_pulls(cfg, gl=gl, status_limit=5)
    assert (p.review, p.ci) == ("approved", "none")


def test_gitlab_host_helper_handles_bad_urls():
    bad = PullRequest(
        provider="gitlab", repo="a/b", number=1, title="t", author="a", url="http://[x"
    )
    assert service._gitlab_host(bad) is None
    gh = PullRequest(
        repo="a/b", number=1, title="t", author="a", url="https://github.com/a/b/pull/1"
    )
    assert service._gitlab_host(gh) is None


async def test_unsupported_host_during_enrichment_degrades():
    p = PullRequest(provider="github", repo="a/b", number=1, title="t", author="a")

    class Boom:
        def get(self, provider, host=None):
            raise ValueError("no such host")

    [out] = await service._with_status(Boom(), [p], 1)
    assert (out.review, out.ci) == ("unknown", "unknown")


# ---- CLI ----


def test_cli_prs_status_flag(monkeypatch):
    got = {}

    async def pulls(cfg, source=None, **k):
        got.update(k)
        return [
            PullRequest(
                repo="o/r", number=1, title="t", author="a", review="approved", ci="failure"
            ),
            PullRequest(repo="o/r", number=2, title="t", author="a"),
        ]

    monkeypatch.setattr(cli.service, "list_pulls", pulls)
    monkeypatch.setattr(cli.Config, "load", classmethod(lambda c, path=None: CFG))
    r = CliRunner().invoke(cli.app, ["prs", "--status", "--status-limit", "3"])
    assert got == {"status_limit": 3}
    assert "approved" in r.output and "failure" in r.output and "review" in r.output
    r = CliRunner().invoke(cli.app, ["prs"])
    assert got == {"status_limit": 0} and "review" not in r.output
    r = CliRunner().invoke(cli.app, ["prs", "--json", "--status"])
    assert '"review":"approved"' in r.output


# ---- MCP, API, TUI ----


async def test_mcp_with_status_bounds_and_passes_limit(monkeypatch):
    from fastmcp import Client

    from gmac import mcp_server

    got = []

    async def pulls(cfg, source=None, **k):
        got.append(k)
        return [PullRequest(repo="o/r", number=1, title="t", author="a", review="none", ci="none")]

    monkeypatch.setattr(mcp_server.service, "list_pulls", pulls)
    monkeypatch.setattr(mcp_server.Config, "load", classmethod(lambda c, path=None: CFG))
    async with Client(mcp_server.server) as c:
        r = await c.call_tool("list_pull_requests", {"with_status": True, "status_limit": 9999})
        await c.call_tool("list_pull_requests", {"with_status": True, "status_limit": -5})
        await c.call_tool("list_pull_requests", {})
    assert r.structured_content["result"][0]["review"] == "none"
    assert got == [
        {"status_limit": service.MAX_STATUS_LIMIT},
        {"status_limit": 1},
        {"status_limit": 0},
    ]


def test_api_pulls_status_param(monkeypatch):
    from fastapi.testclient import TestClient

    from gmac import api

    got = []

    async def pulls(cfg, source=None, **k):
        got.append(k["status_limit"])
        return [PullRequest(repo="o/r", number=1, title="t", author="a", review="approved")]

    monkeypatch.setattr(api.service, "list_pulls", pulls)
    c = TestClient(api.create_app(CFG), base_url="http://127.0.0.1:8765")
    assert c.get("/api/pulls?status=true").json()[0]["review"] == "approved"
    c.get("/api/pulls")
    assert got == [20, 0]


async def test_tui_pr_table_shows_review_and_ci_columns(monkeypatch):
    from gmac import tui

    got = []

    async def repos(cfg, *a, **k):
        return []

    async def pulls(cfg, *a, **k):
        got.append(k)
        return [
            PullRequest(
                repo="o/r", number=1, title="t", author="a", review="approved", ci="failure"
            ),
            PullRequest(repo="o/r", number=2, title="t", author="a"),
        ]

    monkeypatch.setattr(tui.service, "list_repos", repos)
    monkeypatch.setattr(tui.service, "list_pulls", pulls)
    app = tui.GmacApp(CFG)
    async with app.run_test() as pilot:
        await pilot.pause(0.4)
        t = app.query_one("#pr-table")
        assert [c.plain for c in t.get_row_at(0)[-2:]] == ["approved", "failure"]
        assert [c.plain for c in t.get_row_at(1)[-2:]] == ["-", "-"]
    assert got == [{"status_limit": tui.TUI_STATUS_LIMIT}]
