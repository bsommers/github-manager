"""Shared async REST plumbing for provider clients (GitHub, GitLab)."""

from __future__ import annotations

from typing import Any, Self

import httpx


class ProviderError(RuntimeError):
    """Any failure talking to a git hosting provider; surfaces catch this one type."""


# Failures that degrade optional data (review/CI state) to "unknown" instead of failing a view.
SOFT_ERRORS = (
    ProviderError,
    httpx.HTTPError,
    ValueError,
    AttributeError,
    TypeError,
)  # + malformed JSON


class RestClient:
    error_cls: type[ProviderError] = ProviderError
    list_key: str | None = None  # key wrapping the list in paged responses (GitHub search: "items")

    def __init__(
        self,
        base_url: str,
        headers: dict[str, str],
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers=headers,
            transport=transport,
            timeout=30,
            follow_redirects=True,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def _get(self, path: str, **params: Any) -> Any:
        r = await self._http.get(path, params=params)
        if r.status_code >= 400:
            try:
                body = r.json()
                detail = body.get("message", r.text) if isinstance(body, dict) else r.text[:200]
            except ValueError:  # e.g. an HTML 502 page
                detail = r.text[:200]
            raise self.error_cls(f"{r.status_code} on {path}: {detail}")
        return r.json()

    async def _paged(self, path: str, limit: int, **params: Any) -> list[Any]:
        items: list[Any] = []
        page = 1
        while len(items) < limit:
            batch = await self._get(path, per_page=100, page=page, **params)
            batch = batch["items"] if isinstance(batch, dict) else batch
            items += batch
            if len(batch) < 100:
                break
            page += 1
        return items[:limit]
