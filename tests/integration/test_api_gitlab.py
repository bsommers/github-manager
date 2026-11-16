import httpx
import pytest
from fastapi.testclient import TestClient

from gmac import api, service
from gmac.config import Config
from gmac.gitlab import GitLab
from gmac.models import LocalInfo, PullDetail, Source

pytestmark = pytest.mark.integration


def handler(request: httpx.Request) -> httpx.Response:
    p = request.url.raw_path.decode().split("?")[0]
    if p.endswith("/issues") and "grp%2Fsub%2Fproj" in p:
        return httpx.Response(
            200,
            json=[
                {
                    "iid": 3,
                    "title": "gl issue",
                    "author": {"username": "me"},
                    "labels": ["bug"],
                    "user_notes_count": 1,
                    "description": "d",
                    "updated_at": "2026-01-02T03:04:05Z",
                    "web_url": "https://gitlab.example.com/grp/sub/proj/-/issues/3",
                }
            ],
        )
    if "boom" in p:
        raise httpx.ConnectError("offline")
    return httpx.Response(404, json={"message": "404 Project Not Found"})


@pytest.fixture
def client(tmp_path):
    cfg = Config(sources=[Source(name="o")], roots=[str(tmp_path)])
    gl = GitLab("fake-token", "gitlab.example.com", transport=httpx.MockTransport(handler))
    return TestClient(api.create_app(cfg, gl=gl), base_url="http://localhost:8765")


def test_nested_issues(client):
    r = client.get("/api/repos/grp/sub/proj/issues?provider=gitlab&host=gitlab.example.com:8443")
    assert r.status_code == 200, r.text
    assert r.json()[0]["number"] == 3 and r.json()[0]["provider"] == "gitlab"


def test_provider_error_maps_to_502(client):
    r = client.get("/api/repos/grp/none/pulls?provider=gitlab")
    assert r.status_code == 502 and "fake-token" not in r.text


def test_network_error_maps_to_502(client):
    r = client.get("/api/repos/grp/boom/issues?provider=gitlab")
    assert r.status_code == 502 and r.json() == {"error": "could not reach the provider"}


def test_local_passes_host(client, monkeypatch):
    seen = {}

    async def fake(cfg, full, host=None):
        seen.update(full=full, host=host)
        return LocalInfo()

    monkeypatch.setattr(service, "local_info", fake)
    assert client.get("/api/repos/a/b/c/local?provider=gitlab&host=gl.x").status_code == 200
    assert seen == {"full": "a/b/c", "host": "gl.x"}


def test_pull_detail_routes_to_service(client, monkeypatch):
    seen = {}

    async def fake(repo, number, gh=None, **kw):
        seen.update(repo=repo, number=number, **kw)
        return PullDetail(repo=repo, number=number, title="t", author="a", provider="gitlab")

    monkeypatch.setattr(service, "get_pull", fake)
    r = client.get("/api/repos/a/b/c/pulls/12?provider=gitlab&host=gl.x")
    assert r.status_code == 200 and r.json()["number"] == 12
    assert (seen["repo"], seen["provider"], seen["host"]) == ("a/b/c", "gitlab", "gl.x")


def test_repo_pulls_routes_to_service(client, monkeypatch):
    async def fake(repo, gh=None, **kw):
        assert repo == "a/b" and kw["provider"] == "gitlab" and kw["host"] is None
        return []

    monkeypatch.setattr(service, "list_repo_pulls", fake)
    assert client.get("/api/repos/a/b/pulls?provider=gitlab").json() == []
