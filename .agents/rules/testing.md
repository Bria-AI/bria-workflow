# Testing Rules

Applies to the Python package in `python/`. Run tests from `python/`: `uv run pytest`
(testpaths configured to `tests/`).

## Structure

- `tests/unit/` for fast tests with no external resources (use fakes/mocks, never the network).
- Mark every test module/class: `@pytest.mark.unit` (or `pytestmark = pytest.mark.unit`).
- `asyncio_mode = "auto"` is set, so async tests need no extra marker.

## Naming

`test_<what>_<expected>` — descriptive and specific (e.g. `test_seed_carries_from_input_by_default`).

## Style

- Use `pytest` and `pytest-asyncio` only. No `unittest`.
- Plain `assert` statements. `pytest.raises()` for exceptions.
- One logical assertion per test. Multiple asserts fine if verifying the same behavior.
- Avoid redundant tests — don't write a test implied by a stronger existing test.
- Fixtures go in `conftest.py` or at the top of the test module.

## After making changes

1. `cd python && uv run pytest`
2. Fix failures before considering work complete.
3. From the repo root: `uv run --project python pre-commit run --all-files`.

Skip tests only if: docs-only change, test-file-only change, or user says to.
