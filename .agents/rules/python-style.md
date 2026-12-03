# Python Style

Applies to the Python package in `python/`.

## Formatting & Linting

- **Ruff** for formatting and linting. Do not use black, isort, or flake8.
- **Pyright** for type checking.
- Line length: 160. Target: Python 3.10+.
- Lint rules: `C4`, `E`, `F`, `I`, `PERF`, `UP`. Ignored: `PERF203`, `E402`, `F821`. `F401` ignored in `__init__.py`.

## Pre-commit hooks (fail_fast: true)

Run from the repo root (see `.pre-commit-config.yaml`); Python hooks run in `python/`.

1. Gitleaks — secret scanning
2. Prettier — YAML/JSON
3. Commitizen — conventional commits (commit-msg stage)
4. Ruff Format / Ruff Check (`--fix --exit-non-zero-on-fix`)
5. Pyright, and Pyright (examples)
6. uv lock --check — lock sync

## Commit messages

Conventional Commits, sentence-case subject. Types: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert`.

Examples: `feat: Add workflow save/load`, `fix: Carry seed only into ops that accept it`

## Python conventions

- Type hints on all public signatures. Use `X | None` (not `Optional[X]`).
- Google-style docstrings (`Args:`, `Returns:`, `Example:`) on public API only.
- Import order handled by Ruff `I` rule: stdlib → third-party → local (`bria_workflow.*`).
- All op-specific knowledge (wire fields, accepted params, endpoints) stays in `ops.py` /
  `params.py` / `adapters/bria.py`, generated from the v2 OpenAPI specs
  (`scripts/gen_ops_params.py`). Don't scatter field names through the builder or executor.
