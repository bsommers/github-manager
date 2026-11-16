import httpx
import pytest
from test_gitlab_client import MR, PROJECT

from conftest import PR, REPO
from gmac import service
from gmac.config import Config
from gmac.github import GitHub
from gmac.gitlab import GitLab
from gmac.models import Source

pytestmark = pytest.mark.integration


def gh_client():
    def h(req):
        if req.url.path == "/search/issues":
            return httpx.Response(200, json={"items": [PR]})
        return httpx.Response(200, json=[REPO])

    return GitHub("fake", transport=httpx.MockTransport(h))


def gl_client():
    def h(req):
        if req.url.path.endswith("/merge_requests/12"):
            return httpx.Response(200, json=MR)
        return httpx.Response(200, json=[MR] if "merge_requests" in req.url.path else [PROJECT])

    return GitLab("fake", "gl.example.com", transport=httpx.MockTransport(h))


CFG = Config(
    sources=[
        Source(name="o", kind="org"),
        Source(name="grp", kind="org", provider="gitlab", host="gl.example.com"),
    ]
)


async def test_mixed_providers_merge_and_route_to_the_right_client():
    repos = await service.list_repos(CFG, gh=gh_client(), gl=gl_client())
    assert {(r.provider, r.full_name) for r in repos} == {
        ("github", "o/r"),
        ("gitlab", "grp/sub/proj"),
    }
    prs = await service.list_pulls(CFG, gh=gh_client(), gl=gl_client())
    assert {(p.provider, p.repo, p.number) for p in prs} == {
        ("github", "o/r", 7),
        ("gitlab", "grp/sub/proj", 12),
    }


async def test_drilldowns_route_by_provider():
    gl = gl_client()
    [mr] = await service.list_repo_pulls("grp/sub/proj", provider="gitlab", gl=gl)
    assert (mr.provider, mr.number) == ("gitlab", 12)
    assert (await service.get_pull("grp/sub/proj", 12, provider="gitlab", gl=gl)).head == "feat"


async def test_clients_builds_per_host_once_and_closes(monkeypatch):
    monkeypatch.setattr(service, "resolve_token", lambda provider, host=None: f"tok-{provider}")
    c = service.Clients()
    a = c.get("gitlab", "gl.example.com")
    assert c.get("gitlab", "gl.example.com") is a  # reused
    assert c.get("gitlab", "other.example.com") is not a  # distinct host
    assert c.get("gitlab").host == "gitlab.com"  # default host
    assert isinstance(c.get("github"), GitHub)
    await c.aclose()
    assert a._http.is_closed


def test_injected_client_wins_for_its_provider():
    sentinel = object()
    assert service.Clients({"gitlab": sentinel}).get("gitlab", "anything") is sentinel


def test_github_enterprise_is_rejected_clearly():
    with pytest.raises(ValueError, match="not supported yet"):
        service.Clients().get("github", "ghe.example.com")


async def test_gitlab_error_propagates_and_closes(monkeypatch):
    from gmac.gitlab import GitLabError

    monkeypatch.setattr(service, "resolve_token", lambda provider, host=None: None)
    bad = GitLab(
        None,
        "gl.example.com",
        transport=httpx.MockTransport(lambda r: httpx.Response(500, json={})),
    )
    with pytest.raises(GitLabError, match="500"):
        await service.list_repos(Config(sources=[Source(name="g", provider="gitlab")]), gl=bad)
