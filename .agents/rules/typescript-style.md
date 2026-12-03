# TypeScript Style (typescript)

Applies to the TypeScript package in `typescript/`. Python style lives in `python-style.md`.

## Formatting, linting, types

- **Prettier** (printWidth 100, double quotes, trailing commas: all) for formatting.
- **ESLint** (typescript-eslint recommended) for linting.
- **tsc --noEmit** for type checking. `strict` + `noUncheckedIndexedAccess` + `verbatimModuleSyntax`.

## Conventions

- ESM. Relative imports carry the `.js` extension; use `import type` for type-only imports.
- Public method params are a single typed options object (mirrors the Python kwargs); keys are the
  real v2 payload fields (snake_case), matching `@bria-ai/client`.
- All op-specific knowledge (wire fields, accepted params, endpoints) lives in `ops.ts` /
  `params.ts` / `adapters/bria.ts` — don't scatter field names through the builder or executor.
- Keep behavior in lockstep with the Python package.

## Commands (from `typescript/`)

`npm run build | typecheck | lint | format:check | test` (vitest).
