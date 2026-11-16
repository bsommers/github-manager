import httpx
import pytest

from gmac.gitlab import GitLab, GitLabError
from gmac.models import PullDetail, PullRequest, Source
from gmac.rest import ProviderError

pytestmark = pytest.mark.integration

PROJECT = {
    "path_with_namespace": "grp/sub/proj",
    "namespace": {"full_path": "grp/sub"},
    "visibility": "private",
    "archived": False,
    "forked_from_project": {"id": 1},
    "star_count": 4,
    "open_issues_count": 2,
    "last_activity_at": "2026-02-03T04:05:06Z",
    "web_url": "https://gitlab.example.com/grp/sub/proj",
}
MR = {
    "iid": 12,
    "title": "Add thing",
    "author": {"username": "me"},
    "draft": True,
    "updated_at": "2026-02-03T04:05:06Z",
    "created_at": "2026-02-01T00:00:00Z",
    "web_url": "https://gitlab.example.com/grp/sub/proj/-/merge_requests/12",
    "references": {"full": "grp/sub/proj!12"},
    "source_branch": "feat",
    "target_branch": "main",
    "description": None,
    "changes_count": "1000+",
    "user_notes_count": 3,
    "detailed_merge_status": "mergeable",
}
ISSUE = {
    "iid": 7,
    "title": "Bug",
    "author": None,
    "labels": ["bug"],
    "user_notes_count": 1,
    "description": None,
    "updated_at": "2026-02-03T04:05:06Z",
    "web_url": "https://gitlab.example.com/grp/sub/proj/-/issues/7",
}


def client(handler, token="fake", host="gitlab.example.com"):
    return GitLab(token, host, transport=httpx.MockTransport(handler))


async def test_repos_group_and_user_paths_and_mapping():
    seen = []

    def h(req):
        seen.append((req.url.raw_path.decode().split("?")[0], dict(req.url.params)))
        return httpx.Response(200, json=[PROJECT])

    async with client(h) as gl:
        [g] = await gl.repos(Source(name="grp/sub", kind="org", provider="gitlab"))
        await gl.repos(Source(name="me", provider="gitlab"))
    assert seen[0][0] == "/api/v4/groups/grp%2Fsub/projects"
    assert seen[0][1]["include_subgroups"] == "true"
    assert seen[1][0] == "/api/v4/users/me/projects"
    assert (g.provider, g.full_name, g.owner, g.private, g.fork, g.stars) == (
        "gitlab",
        "grp/sub/proj",
        "grp/sub",
        True,
        True,
        4,
    )
    assert g.language is None and g.open_issues == 2


async def test_minimal_project_defaults():
    p = {k: PROJECT[k] for k in ("path_with_namespace", "namespace", "web_url")}
    async with client(lambda r: httpx.Response(200, json=[p])) as gl:
        [r] = await gl.repos(Source(name="u", provider="gitlab"))
    assert (r.private, r.archived, r.fork, r.stars, r.pushed_at) == (False, False, False, 0, None)


async def test_pulls_group_vs_user_queries_and_repo_from_reference():
    seen = []

    def h(req):
        seen.append((req.url.path, dict(req.url.params)))
        return httpx.Response(200, json=[MR])

    async with client(h) as gl:
        [a] = await gl.pulls(Source(name="grp", kind="org", provider="gitlab"))
        await gl.pulls(Source(name="me", provider="gitlab"))
    assert seen[0][0] == "/api/v4/groups/grp/merge_requests"
    assert seen[1][0] == "/api/v4/merge_requests" and seen[1][1]["author_username"] == "me"
    assert seen[0][1]["state"] == "opened"
    assert type(a) is PullRequest
    assert (a.repo, a.number, a.draft, a.author, a.provider) == (
        "grp/sub/proj",
        12,
        True,
        "me",
        "gitlab",
    )


async def test_issues_ghost_author_and_labels():
    async with client(lambda r: httpx.Response(200, json=[ISSUE])) as gl:
        [i] = await gl.issues("grp/sub/proj")
    assert (i.number, i.author, i.labels, i.body, i.comments) == (7, "ghost", ["bug"], "", 1)


async def test_issue_path_is_one_encoded_segment():
    paths = []

    def h(req):
        paths.append(req.url.raw_path.decode().split("?")[0])
        return httpx.Response(200, json=[])

    async with client(h) as gl:
        await gl.issues("grp/sub/proj")
        await gl.repo_pulls("grp/sub/proj")
    assert paths == [
        "/api/v4/projects/grp%2Fsub%2Fproj/issues",
        "/api/v4/projects/grp%2Fsub%2Fproj/merge_requests",
    ]


async def test_pull_detail_fields_and_changes_count_parsing():
    async with client(lambda r: httpx.Response(200, json=MR)) as gl:
        d = await gl.pull("grp/sub/proj", 12)
        [row] = await _list(gl, MR)
    assert type(d) is PullDetail
    assert (d.head, d.base, d.body, d.changed_files, d.comments) == ("feat", "main", "", 1000, 3)
    assert d.mergeable_state == "mergeable" and d.repo == "grp/sub/proj"
    assert row.repo == "grp/sub/proj"


async def _list(gl, mr):
    gl._http = httpx.AsyncClient(
        base_url=gl._http.base_url,
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[mr])),
    )
    return await gl.repo_pulls("grp/sub/proj")


async def test_mr_without_changes_count_or_optionals():
    bare = {k: MR[k] for k in ("iid", "title", "updated_at", "web_url", "references")}
    async with client(lambda r: httpx.Response(200, json=bare)) as gl:
        d = await gl.pull("grp/sub/proj", 12)
    assert (d.changed_files, d.draft, d.author, d.head, d.mergeable_state) == (
        0,
        False,
        "ghost",
        "",
        "",
    )


async def test_auth_header_host_and_default_host():
    got = []

    def h(req):
        got.append((req.headers.get("authorization"), req.url.host))
        return httpx.Response(200, json=[])

    async with client(h, token="fake") as gl:
        await gl.repos(Source(name="u", provider="gitlab"))
    async with GitLab(None, transport=httpx.MockTransport(h)) as gl:
        await gl.repos(Source(name="u", provider="gitlab"))
        assert gl.host == "gitlab.com"
    assert got == [("Bearer fake", "gitlab.example.com"), (None, "gitlab.com")]


async def test_pagination_stops_on_short_page():
    pages = []

    def h(req):
        n = int(req.url.params["page"])
        pages.append(n)
        return httpx.Response(200, json=[PROJECT] * (100 if n < 2 else 5))

    async with client(h) as gl:
        assert len(await gl.repos(Source(name="u", provider="gitlab"))) == 105
    assert pages == [1, 2]


@pytest.mark.parametrize(
    ("resp", "expect"),
    [
        (httpx.Response(401, json={"message": "401 Unauthorized"}), "401 Unauthorized"),
        (httpx.Response(404, json={"error": "404 Not Found"}), "404"),
        (httpx.Response(502, text="<html>Bad Gateway</html>"), "Bad Gateway"),
        (httpx.Response(403, json=["odd", "list"]), "403"),
    ],
)
async def test_errors_become_gitlab_error_and_provider_error(resp, expect):
    async with client(lambda r: resp) as gl:
        with pytest.raises(GitLabError, match=expect) as e:
            await gl.issues("a/b")
    assert isinstance(e.value, ProviderError)
