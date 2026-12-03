Project rules live in `.agents/rules/`. Read and apply each:

- `.agents/rules/**`

## Agent Configuration

All agent rules are canonical in `.agents/rules/`. Each tool's files are thin stubs that point
back to them, so every agent shares one source of truth:

```
.agents/
└── rules/    Always-on rules — loaded by all agents on startup
```

| Tool        | Rules                                                                 |
| ----------- | --------------------------------------------------------------------- |
| Claude Code | `CLAUDE.md` → `@AGENTS.md`; `.claude/rules/` stubs → `.agents/rules/`  |
| Cursor      | `.cursor/rules/*.mdc` (alwaysApply: true) → `.agents/rules/`           |

To add a rule: create it in `.agents/rules/`, then add the matching stubs under `.claude/rules/`
and `.cursor/rules/`.

## Overview

`bria-workflow` — a lazy, chainable **graph (DAG)** over the Bria Engine API Python SDK
([`bria-client`](https://github.com/Bria-AI/bria-client)). You describe an image/video
pipeline as a fluent chain; it builds an immutable graph and runs it — concurrent,
de-duplicated, type-checked, and with passable params (seed) flowing through — all over
the existing client, which it wraps without changing.

```
python/            → bria-workflow (Python package)
```

- Import: `from bria_workflow import connect, WorkflowClient`
- Build: hatchling + uv-dynamic-versioning. Runtime deps: bria-client, tqdm, typing-extensions (<3.11)
- Layout: `src/bria_workflow/`, `tests/`, `examples/`
- Env: Python 3.10+, uv (`cd python && uv sync`); run via `uv run`

### Design (one-liner)

The chain builds a content-addressed DAG of `Node`s; each op yields a typed
`Artifact{kind,url,meta}`; only the URL is piped, into a named declared slot. Wire field
names + accepted params live in `ops.py`, verified against the v2 OpenAPI specs. The real
client is bound in one adapter (`adapters/bria.py`, generic `submit`+`poll`). See `README.md`.

## Environment

- `BRIA_API_TOKEN` — required for live runs / examples
- `BRIA_BASE_URL` — defaults to `https://engine.prod.bria-api.com`

## Code quality

All changes must pass pre-commit before committing. From the repo root:
`uv run --project python pre-commit run --all-files`.
