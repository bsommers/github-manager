from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gmac import api, service
from gmac.config import Config
from gmac.models import Source

pytestmark = pytest.mark.unit
JS = (Path(api.__file__).parent / "web" / "app.js").read_text()


@pytest.fixture
def client():
    return TestClient(
        api.create_app(Config(sources=[Source(name="o")], roots=[])),
        base_url="http://localhost:8765",
    )


def test_ten_segment_gitlab_path_is_accepted(client, monkeypatch):
    seen = {}

    async def fake(repo, gh=None, **kw):
        seen["repo"] = repo
        return []

    monkeypatch.setattr(service, "list_issues", fake)
    path = "/".join("abcdefghij")
    assert client.get(f"/api/repos/{path}/issues?provider=gitlab").json() == []
    assert seen["repo"] == path


def test_sources_and_lists_get_gl_client(monkeypatch):
    seen = {}

    async def fake(cfg, source=None, *a, gh=None, gl=None):
        seen["gl"] = gl
        return []

    monkeypatch.setattr(service, "list_repos", fake)
    sentinel = object()
    c = TestClient(
        api.create_app(Config(sources=[], roots=[]), gl=sentinel),  # type: ignore[arg-type]
        base_url="http://localhost",
    )
    assert c.get("/api/repos").json() == []
    assert seen["gl"] is sentinel


def test_gui_is_provider_aware():
    assert "providerLabel" in JS and 'provider: "gitlab"' in JS
    assert "new URL(x.url).host" in JS
    assert '"!"' in JS
