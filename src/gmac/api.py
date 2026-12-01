"""Read-only local JSON API and static web UI. A thin wrapper over `service`, like the other surfaces."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import service
from .config import Config
from .github import GitHub
from .gitlab import GitLab
from .rest import ProviderError

WEB_DIR = Path(__file__).parent / "web"
ASSETS = {"app.js": "text/javascript", "style.css": "text/css"}
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}

_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
_NAME = re.compile(r"(?!\.+$)[A-Za-z0-9._-]{1,100}")
_SEGMENT = re.compile(r"(?!\.+$)[A-Za-z0-9_.-]{1,100}")
_HOST = re.compile(r"[A-Za-z0-9.-]+(?::\d{1,5})?")
_NUMBER = re.compile(r"[1-9][0-9]{0,8}")
_SOURCE = re.compile(r"[A-Za-z0-9._-]{1,100}")
_LEAVES = {"local", "issues", "pulls"}
_MAX_GITLAB_SEGMENTS = 10
_GUI_STATUS_LIMIT = 20  # newest PRs enriched with review/CI when ?status=true

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Cache-Control": "no-store",
}


class BadRequest(ValueError):
    """Client-supplied parameter failed validation."""


def host_allowed(header: str | None) -> bool:
    """True when the Host header names this machine's loopback (DNS-rebinding defense)."""
    if not header:
        return False
    if header.startswith("["):
        host = header[1:].split("]", 1)[0]
    else:
        host = header.rsplit(":", 1)[0] if header.count(":") == 1 else header
    return host.lower() in ALLOWED_HOSTS


def _provider(raw: str) -> str:
    if raw not in ("github", "gitlab"):
        raise BadRequest("invalid provider")
    return raw


def _host(provider: str, raw: str | None) -> str | None:
    if raw is None:
        return None
    if provider != "gitlab":
        raise BadRequest("host is only valid for gitlab")
    if len(raw) > 255 or not _HOST.fullmatch(raw):
        raise BadRequest("invalid host")
    return raw


def _full_name(segments: list[str], provider: str) -> str:
    if provider == "github":
        ok = len(segments) == 2 and _OWNER.fullmatch(segments[0]) and _NAME.fullmatch(segments[1])
    else:
        ok = 2 <= len(segments) <= _MAX_GITLAB_SEGMENTS and all(
            _SEGMENT.fullmatch(s) for s in segments
        )
    if not ok:
        raise BadRequest("invalid repository name")
    return "/".join(segments)


def _number(raw: str) -> int:
    if not _NUMBER.fullmatch(raw):
        raise BadRequest("invalid pull request number")
    return int(raw)


def _source(raw: str | None) -> str | None:
    if raw is not None and not _SOURCE.fullmatch(raw):
        raise BadRequest("invalid source")
    return raw


def _json(data: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(data, status_code=status)


def _dump(items: list[Any]) -> list[dict]:
    return [i.model_dump(mode="json") for i in items]


def create_app(cfg: Config, gh: GitHub | None = None, gl: GitLab | None = None) -> FastAPI:
    app = FastAPI(title="GMAC", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]):
        if not host_allowed(request.headers.get("host")):
            response: Response = _json({"error": "forbidden host"}, 403)
        else:
            response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response

    @app.exception_handler(ValueError)
    async def _value_error(request: Request, exc: ValueError) -> JSONResponse:
        return _json({"error": str(exc)}, 400)

    @app.exception_handler(ProviderError)
    async def _github_error(request: Request, exc: ProviderError) -> JSONResponse:
        return _json({"error": str(exc)}, 502)

    @app.exception_handler(httpx.HTTPError)
    async def _http_error(request: Request, exc: httpx.HTTPError) -> JSONResponse:
        return _json({"error": "could not reach the provider"}, 502)

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _json({"error": "invalid request"}, 400)

    @app.exception_handler(StarletteHTTPException)
    async def _http_status(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _json({"error": str(exc.detail)}, exc.status_code)

    @app.get("/", include_in_schema=False)
    async def index() -> Response:
        return Response((WEB_DIR / "index.html").read_bytes(), media_type="text/html")

    @app.get("/static/{name}", include_in_schema=False)
    async def asset(name: str) -> Response:
        if name not in ASSETS:  # explicit allowlist: never serve any other file
            return _json({"error": "not found"}, 404)
        return Response((WEB_DIR / name).read_bytes(), media_type=ASSETS[name])

    @app.get("/api/sources")
    async def sources() -> JSONResponse:
        return _json([s.model_dump(mode="json") for s in cfg.sources])

    @app.get("/api/repos")
    async def repos(source: str | None = None, archived: bool = False) -> JSONResponse:
        rows = await service.list_repos(cfg, _source(source), archived, gh=gh, gl=gl)
        return _json(_dump(rows))

    @app.get("/api/pulls")
    async def pulls(source: str | None = None, status: bool = False) -> JSONResponse:
        limit = _GUI_STATUS_LIMIT if status else 0
        rows = await service.list_pulls(cfg, _source(source), gh=gh, gl=gl, status_limit=limit)
        return _json(_dump(rows))

    @app.get("/api/repos/{path:path}")
    async def drill(path: str, provider: str = "github", host: str | None = None) -> JSONResponse:
        segs = path.split("/")
        prov = _provider(provider)
        gl_host = _host(prov, host)
        leaf = segs[-1]
        number: str | None = None
        if len(segs) >= 4 and segs[-2] == "pulls" and leaf not in _LEAVES:
            number, leaf, segs = segs[-1], "pulls", segs[:-2]
        elif len(segs) >= 3 and leaf in _LEAVES:
            segs = segs[:-1]
        else:
            return _json({"error": "not found"}, 404)
        repo = _full_name(segs, prov)
        kw: dict[str, Any] = {"provider": prov, "host": gl_host, "gl": gl}
        if number is not None:
            detail = await service.get_pull(repo, _number(number), gh, **kw)
            return _json(detail.model_dump(mode="json"))
        if leaf == "local":
            info = await service.local_info(cfg, repo, host=gl_host)
            data = info.model_dump(mode="json")
            if info.status is not None:
                data["status"]["clean"] = info.status.clean
            return _json(data)
        if leaf == "issues":
            return _json(_dump(await service.list_issues(repo, gh, **kw)))
        return _json(_dump(await service.list_repo_pulls(repo, gh, **kw)))

    return app
