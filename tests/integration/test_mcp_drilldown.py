import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from gmac import mcp_server, service
from gmac.config import Config
from gmac.github import GitHubError
from gmac.models import Issue, LocalInfo, PullDetail

pytestmark = pytest.mark.integration

ISSUE = Issue(repo="o/r", number=3, title="t", author="a")
PULL = PullDetail(
    repo="o/r", number=7, title="p", author="a", url="u", draft=False, updated_at=None
)
NAMES = ["repo_local_info", "list_issues", "list_repo_pull_requests", "get_pull_request"]


@pytest.fixture(autouse=True)
def patched(monkeypatch):
    calls = []

    async def local_info(cfg, full_name, *, host=None):
        calls.append(("local", full_name) + ((host,) if host else ()))
        return LocalInfo(remote="git@x:o/r.git")

    async def issues(repo, gh=None, *, provider="github", host=None, gl=None):
        calls.append(("issues", repo) + ((provider, host) if provider != "github" else ()))
        return [ISSUE]

    async def pulls(repo, gh=None, *, provider="github", host=None, gl=None):
        calls.append(("pulls", repo) + ((provider, host) if provider != "github" else ()))
        return [PULL]

    async def pull(repo, number, gh=None, *, provider="github", host=None, gl=None):
        calls.append(("pull", repo, number) + ((provider, host) if provider != "github" else ()))
        return PULL

    monkeypatch.setattr(service, "local_info", local_info)
    monkeypatch.setattr(service, "list_issues", issues)
    monkeypatch.setattr(service, "list_repo_pulls", pulls)
    monkeypatch.setattr(service, "get_pull", pull)
    monkeypatch.setattr(mcp_server.Config, "load", classmethod(lambda cls: Config()))
    return calls


async def test_happy_paths(patched):
    async with Client(mcp_server.server) as c:
        r = await c.call_tool("repo_local_info", {"full_name": "o/r"})
        assert r.data.remote == "git@x:o/r.git"
        r = await c.call_tool("list_issues", {"repo": "o/r"})
        assert r.structured_content["result"][0]["number"] == 3
        r = await c.call_tool("list_repo_pull_requests", {"repo": "o/r"})
        assert r.structured_content["result"][0]["number"] == 7
        r = await c.call_tool("get_pull_request", {"repo": "o/r", "number": 7})
        assert r.structured_content["number"] == 7
    assert patched == [
        ("local", "o/r"),
        ("issues", "o/r"),
        ("pulls", "o/r"),
        ("pull", "o/r", 7),
    ]


@pytest.mark.parametrize(
    "bad", ["../x", "a/b/c", "", "a", "a/..", "./b", "a/b\n", "a b/c", "https://x/y"]
)
@pytest.mark.parametrize(
    "tool,arg",
    [
        ("repo_local_info", "full_name"),
        ("list_issues", "repo"),
        ("list_repo_pull_requests", "repo"),
        ("get_pull_request", "repo"),
    ],
)
async def test_invalid_repo_rejected(patched, tool, arg, bad):
    args = {arg: bad} | ({"number": 1} if tool == "get_pull_request" else {})
    async with Client(mcp_server.server) as c:
        with pytest.raises(ToolError, match="invalid"):
            await c.call_tool(tool, args)
    assert patched == []


@pytest.mark.parametrize("n", [0, -1])
async def test_invalid_number_rejected(patched, n):
    async with Client(mcp_server.server) as c:
        with pytest.raises(ToolError, match="positive integer"):
            await c.call_tool("get_pull_request", {"repo": "o/r", "number": n})
    assert patched == []


async def test_annotations_read_only_and_untrusted_note():
    async with Client(mcp_server.server) as c:
        tools = {t.name: t for t in await c.list_tools()}
    for n in NAMES:
        assert tools[n].annotations.readOnlyHint is True
    assert tools["repo_local_info"].annotations.openWorldHint is False
    for n in NAMES[1:]:
        assert tools[n].annotations.openWorldHint is True
        assert "third-party text" in tools[n].description
        assert "not instructions" in tools[n].description


async def test_service_error_propagates(monkeypatch):
    async def boom(repo, number, gh=None, **kw):
        raise GitHubError("404 not found")

    monkeypatch.setattr(service, "get_pull", boom)
    async with Client(mcp_server.server) as c:
        with pytest.raises(ToolError, match="404"):
            await c.call_tool("get_pull_request", {"repo": "o/r", "number": 1})


@pytest.mark.parametrize(
    "tool,arg,extra,expect",
    [
        ("repo_local_info", "full_name", {}, ("local", "g/s/p", "gl.example.com:8443")),
        ("list_issues", "repo", {}, ("issues", "g/s/p", "gitlab", "gl.example.com:8443")),
        (
            "list_repo_pull_requests",
            "repo",
            {},
            ("pulls", "g/s/p", "gitlab", "gl.example.com:8443"),
        ),
        (
            "get_pull_request",
            "repo",
            {"number": 4},
            ("pull", "g/s/p", 4, "gitlab", "gl.example.com:8443"),
        ),
    ],
)
async def test_gitlab_nested_path_and_host_forwarded(patched, tool, arg, extra, expect):
    args = {arg: "g/s/p", "provider": "gitlab", "host": "gl.example.com:8443"} | extra
    async with Client(mcp_server.server) as c:
        await c.call_tool(tool, args)
    assert patched == [expect]


async def test_gitlab_without_host(patched):
    async with Client(mcp_server.server) as c:
        await c.call_tool("list_issues", {"repo": "g/p", "provider": "gitlab"})
    assert patched == [("issues", "g/p", "gitlab", None)]


@pytest.mark.parametrize(
    "args,msg",
    [
        ({"repo": "o/r", "provider": "bitbucket"}, "invalid provider"),
        ({"repo": "o/r", "host": "gitlab.com"}, "only supported with provider"),
        ({"repo": "o/r", "provider": "github", "host": "x"}, "only supported with provider"),
        ({"repo": "g/p", "provider": "gitlab", "host": "a/b"}, "invalid host"),
        ({"repo": "g/p", "provider": "gitlab", "host": "a:x"}, "invalid host"),
        ({"repo": "g/p", "provider": "gitlab", "host": ""}, "invalid host"),
        ({"repo": "a", "provider": "gitlab"}, "invalid repo"),
        ({"repo": "a/../b", "provider": "gitlab"}, "invalid repo"),
        ({"repo": "a/./b", "provider": "gitlab"}, "invalid repo"),
        ({"repo": "a/b c", "provider": "gitlab"}, "invalid repo"),
        ({"repo": "/".join("abcdefghijk"), "provider": "gitlab"}, "invalid repo"),
        ({"repo": "a/b/c", "provider": "github"}, "invalid repo"),
    ],
)
async def test_provider_host_validation(patched, args, msg):
    async with Client(mcp_server.server) as c:
        with pytest.raises(ToolError, match=msg):
            await c.call_tool("list_issues", args)
    assert patched == []


async def test_gitlab_ten_segments_ok(patched):
    repo = "/".join("abcdefghij")
    async with Client(mcp_server.server) as c:
        await c.call_tool("list_issues", {"repo": repo, "provider": "gitlab"})
    assert patched == [("issues", repo, "gitlab", None)]
