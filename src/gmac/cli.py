from __future__ import annotations

import asyncio
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from . import auth, service
from .config import Config, ConfigError, config_path
from .models import Source

app = typer.Typer(no_args_is_help=True, help="GMAC: Git Manager Admin Console.")
sources_app = typer.Typer(no_args_is_help=True, help="Manage tracked users/orgs.")
app.add_typer(sources_app, name="sources")
auth_app = typer.Typer(
    no_args_is_help=True, help="Credentials: reuse gh/glab, env tokens, or store one."
)
app.add_typer(auth_app, name="auth")
out = Console()
err = Console(stderr=True)

SourceOpt = Annotated[str | None, typer.Option("--source", "-s", help="Limit to one source.")]
JsonOpt = Annotated[bool, typer.Option("--json", help="Machine-readable output.")]


def _load() -> Config:
    try:
        return Config.load()
    except ConfigError as e:
        err.print(f"[red]error:[/red] {escape(str(e))}")
        raise typer.Exit(1) from e


def _run(coro):
    try:
        return asyncio.run(coro)
    except Exception as e:  # surface as a clean CLI error, not a traceback
        err.print(f"[red]error:[/red] {escape(str(e))}")
        raise typer.Exit(1) from e


@sources_app.command("add")
def sources_add(
    name: str,
    org: Annotated[bool, typer.Option("--org", help="An organization (GitLab: a group).")] = False,
    provider: Annotated[str, typer.Option("--provider", "-p", help="github or gitlab")] = "github",
    host: Annotated[str | None, typer.Option("--host", help="Self-hosted GitLab host.")] = None,
) -> None:
    """Track a user (default) or organization/group."""
    if provider not in auth.CLI:
        err.print("[red]provider must be github or gitlab[/red]")
        raise typer.Exit(2)
    if host and provider != "gitlab":
        err.print("[red]--host is only supported for gitlab[/red]")
        raise typer.Exit(2)
    cfg = _load()
    cfg.add(Source(name=name, kind="org" if org else "user", provider=provider, host=host))
    out.print(f"saved to {cfg.save()}")


@sources_app.command("remove")
def sources_remove(
    name: str,
    provider: Annotated[str | None, typer.Option("--provider", "-p")] = None,
) -> None:
    cfg = _load()
    if not cfg.remove(name, provider):
        err.print(f"[red]not tracked:[/red] {name}")
        raise typer.Exit(1)
    cfg.save()


@sources_app.command("list")
def sources_list() -> None:
    cfg = _load()
    for s in cfg.sources:
        where = f"{s.provider}" + (f"@{s.host}" if s.host else "")
        out.print(escape(f"{s.kind:5} {s.name}  [{where}]"))
    if not cfg.sources:
        out.print(f"none configured ({config_path()})")


@app.command()
def repos(
    source: SourceOpt = None,
    archived: Annotated[bool, typer.Option("--archived")] = False,
    as_json: JsonOpt = False,
) -> None:
    """List repos across all tracked sources, most recently pushed first."""
    rows = _run(service.list_repos(_load(), source, archived))
    if as_json:
        typer.echo("[" + ",".join(r.model_dump_json() for r in rows) + "]")
        return
    t = Table("repo", "lang", "★", "issues", "pushed")
    for r in rows:
        t.add_row(
            escape(r.full_name) + (" 🔒" if r.private else ""),
            escape(r.language or ""),
            str(r.stars),
            str(r.open_issues),
            r.pushed_at.strftime("%Y-%m-%d") if r.pushed_at else "",
        )
    out.print(t)


@app.command()
def prs(
    source: SourceOpt = None,
    as_json: JsonOpt = False,
    status: Annotated[
        bool, typer.Option("--status", help="Add review/CI state (extra API calls per PR).")
    ] = False,
    status_limit: Annotated[
        int, typer.Option("--status-limit", min=1, help="With --status: newest N PRs (max 50).")
    ] = 20,
) -> None:
    """List open PRs across all tracked sources, most recently updated first."""
    rows = _run(service.list_pulls(_load(), source, status_limit=status_limit if status else 0))
    if as_json:
        typer.echo("[" + ",".join(p.model_dump_json() for p in rows) + "]")
        return
    cols = ["repo", "#", "title", "author", "updated"] + (["review", "ci"] if status else [])
    t = Table(*cols)
    for p in rows:
        t.add_row(
            escape(p.repo),
            str(p.number),
            escape(p.title) + (" \\[draft]" if p.draft else ""),
            escape(p.author),
            p.updated_at.strftime("%Y-%m-%d") if p.updated_at else "",
            *((p.review or "-", p.ci or "-") if status else ()),
        )
    out.print(t)


@app.command()
def tui() -> None:
    """Interactive terminal UI."""
    from .tui import GmacApp

    GmacApp(_load()).run()


@app.command()
def mcp(
    http: Annotated[bool, typer.Option("--http", help="Serve over HTTP instead of stdio.")] = False,
) -> None:
    """Run the MCP server (stdio by default)."""
    from .mcp_server import server

    server.run(transport="http") if http else server.run()


@app.command()
def gui(
    host: Annotated[str, typer.Option("--host", help="Interface to bind.")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", help="TCP port.")] = 8765,
    no_open: Annotated[bool, typer.Option("--no-open", help="Do not open a browser.")] = False,
) -> None:
    """Local read-only web GUI (default http://127.0.0.1:8765)."""
    import webbrowser

    import uvicorn

    from .api import create_app

    api = create_app(_load())
    shown = f"[{host}]" if ":" in host else host
    url = f"http://{shown}:{port}/"
    out.print(f"GMAC GUI at {url} (Ctrl+C to stop)")
    if not no_open:
        webbrowser.open(url)
    uvicorn.run(api, host=host, port=port, log_level="warning")


ProviderOpt = Annotated[str, typer.Option("--provider", "-p", help="github or gitlab")]


@auth_app.command("status")
def auth_status() -> None:
    """Show where each provider's credential comes from (never prints the token)."""
    for provider in ("github", "gitlab"):
        c = auth.find_credential(provider)
        out.print(
            f"{provider:7} "
            + (f"[green]ok[/green] via {c.origin}" if c else "[yellow]none[/yellow]")
        )


@auth_app.command("login")
def auth_login(
    provider: ProviderOpt = "github",
    token: Annotated[
        bool, typer.Option("--token", help="Paste an API token instead of browser login.")
    ] = False,
    host: Annotated[str | None, typer.Option("--host", help="Self-hosted GitLab host.")] = None,
) -> None:
    """Browser/OAuth login via gh or glab, or store a pasted personal access token in the keychain."""
    if provider not in auth.CLI:
        err.print("[red]provider must be github or gitlab[/red]")
        raise typer.Exit(2)
    if token:
        auth.store_token(provider, typer.prompt("Token", hide_input=True), host)
        out.print("stored in OS keychain")
        return
    try:
        code = auth.cli_login(provider, host)
    except RuntimeError as e:
        err.print(f"[red]{escape(str(e))}[/red]")
        raise typer.Exit(1) from e
    raise typer.Exit(code)  # outside the try: typer.Exit is itself a RuntimeError


@auth_app.command("logout")
def auth_logout(provider: ProviderOpt = "github") -> None:
    """Remove the token GMAC stored (does not touch gh/glab sessions)."""
    out.print("removed" if auth.forget_token(provider) else "nothing stored by gmac")
