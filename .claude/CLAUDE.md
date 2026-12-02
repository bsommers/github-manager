<!-- GSD:project-start source:PROJECT.md -->

## Project

**GMAC (Git Manager Admin Console)**

A central registry and coordinator for the repos and PRs of many GitHub and GitLab users and orgs, for humans and AI agents. One service layer is exposed through a CLI, a Textual TUI, an MCP server and a local GUI/API, so the same capabilities are reachable everywhere.

**Core Value:** One trustworthy, fast view across all of my repos and PRs on every surface, so nothing in the fleet is lost track of.

### Constraints

- **Security**: never commit or push secrets, never print/log tokens — standing user rule
- **Quality**: 100% line+branch coverage and `scripts/verify.sh --quick` PASS before any commit
- **Rendering**: user-derived text must be escaped before Rich/Textual rendering
- **Process**: ask before every push

<!-- GSD:project-end -->

<!-- GSD:stack-start source:STACK.md -->

## Technology Stack

Technology stack not yet documented. Will populate after codebase mapping or first phase.
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-fast` for a trivial task inline, with no subagents and no PLAN.md
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
