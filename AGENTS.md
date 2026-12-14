# AGENTS.md

Guidance for AI agents (Claude Code, Copilot, Cursor, etc.) working in this repository.

## What this repo is

**ha-deadband-filter** is a HACS-compatible Home Assistant custom helper integration (`domain: deadband_filter`) that creates deadband-filtered derived numeric sensors to reduce SQLite recorder writes while preserving instant reactivity and Long-Term Statistics (LTS).

## Hard rules

- **Write everything in English** — code, comments, docstrings, commit messages,
  PR descriptions, documentation (Italian strings belong only in `translations/it.json`).
- **Never edit `CHANGELOG.md` manually** — it is managed by `release-please`.
- **Never bump `version` in `manifest.json` manually** — `release-please` does it.
- **Never edit `.release-please-manifest.json`** — same reason.
- **Never edit `version.txt`** (if present) — same reason.
- **Use Conventional Commits** (`feat:`, `fix:`, `docs:`, `chore:`, `refactor:`,
  `perf:`, `ci:`, `test:`). Bumps and changelog entries depend on the prefix:

  | Commit prefix | Version bump | Appears in changelog |
  | --- | --- | --- |
  | `feat: ...` | minor | Yes — **Features** |
  | `fix: ...` | patch | Yes — **Bug Fixes** |
  | `perf: ...` | patch | Yes — **Performance** |
  | `feat!: ...` or `BREAKING CHANGE:` in footer | major | Yes |
  | `refactor: ...` | none | Hidden |
  | `chore: ...` | none | Hidden |
  | `docs: ...` | none | Hidden |
  | `ci: ...` | none | Hidden |

- **Ruff is pinned only in `.pre-commit-config.yaml`** — Dependabot's
  `pre-commit` ecosystem bumps it automatically. Do not add Ruff to
  `requirements.txt`; both `scripts/lint` and CI run it through pre-commit.
- **Do not commit secrets** or files under `config/` other than
  `config/configuration.yaml` (enforced by `.gitignore`).

## Project layout

```text
custom_components/deadband_filter/   # integration source
  __init__.py        # async_setup / async_setup_entry / async_unload_entry / async_reload_entry
  config_flow.py     # UI config flow and options flow (entry.data=source, entry.options=thresholds)
  const.py           # DOMAIN, LOGGER, config keys, mode constants
  diagnostics.py     # Config entry diagnostics (on-demand runtime stats)
  helpers.py         # Shared source name resolution and finite float parsing
  sensor.py          # YAML PLATFORM_SCHEMA, DeadbandFilterSensor (RestoreSensor)
  services.yaml      # Declares deadband_filter.reload service for YAML configs
  manifest.json      # HA integration metadata (helper, calculated)
  brand/icon.png     # Local brand icon (256x256 RGBA PNG)
  translations/      # UI strings (en.json is canonical; it.json for Italian)
tests/               # Unit tests (pytest + pytest-asyncio)
config/              # HA dev config loaded by scripts/develop
scripts/             # setup / lint / test / develop wrappers
```

## Development workflow

### Shell

- `scripts/setup` — create `venv/` (prefers `python3.14`), install dev deps (`requirements.txt`), install pre-commit hooks
- `scripts/lint` — auto-calls `scripts/setup` if the venv is missing or invalid, then runs `pre-commit run --all-files` (same pipeline as CI)
- `scripts/test` — auto-calls `scripts/setup` if the venv is missing or invalid, then runs `pytest -v`
- `scripts/develop` — auto-calls `scripts/setup` if the venv is missing or invalid, then starts Home Assistant on port 8123 with the integration loaded

### VS Code

Tasks are pre-configured in `.vscode/tasks.json`:

- **Run task → "Setup"** — sets up the local virtual environment (`scripts/setup`).
- **Run task → "Lint"** — runs pre-commit / Ruff format + check (`scripts/lint`).
- **Run task → "Test"** — runs the unit test suite (`scripts/test`).
- **Run task → "Run Home Assistant"** — starts the dev server (`scripts/develop`).
- **F5 → "Home Assistant"** — launches HA under the debugger; breakpoints work in `custom_components/`.

### Pre-commit hooks

Runs automatically before every `git commit`. To run manually:

```bash
pre-commit run --all-files              # all hooks
pre-commit run ruff-check --all-files   # single hook
```

| Hook | What it checks |
| --- | --- |
| `check-json` | `manifest.json`, `translations/*.json`, `hacs.json` |
| `check-yaml` | all `.yml` / `.yaml` workflow, services, and config files |
| `trailing-whitespace` | removes trailing spaces |
| `end-of-file-fixer` | ensures files end with a newline |
| `check-merge-conflict` | blocks accidental merge-conflict markers |
| `ruff-check` | lints Python and auto-fixes safe issues |
| `ruff-format` | formats Python code |
| `codespell` | catches common typos in code, comments, and docs |

## Validation

CI runs four workflows on `main` and PRs (see `.github/workflows/`):

- **lint.yml** — the full pre-commit suite (`pre-commit run --all-files`) on Python 3.14.
- **test.yml** — runs `pytest -v` against `requirements.txt` on Python 3.14.
- **validate.yml** — `hassfest` (manifest, structure, translations, services) and HACS validation. Runs daily on cron too.
- **release-please.yml** — opens / updates the Release PR on `main`.

## Python 3.14 syntax

The project targets Python 3.14 (`target-version = "py314"` in `.ruff.toml`). Do not flag 3.14-native syntax as an issue or suggest workarounds for older versions.

- **PEP 649 — lazy annotations**: forward references in annotations do not need to be quoted and `from __future__ import annotations` is not required.
- **`except TypeA, TypeB:`** without parentheses is valid Python 3.14 syntax.

## Ruff configuration

Defined in `.ruff.toml`, deliberately mirroring `home-assistant/core` (`target-version = "py314"`, `select = ["ALL"]`, narrow `ignore` list). Do not relax rules globally — prefer `# noqa: <code>` with a one-line justification when a single line genuinely needs to break a rule.

## Dependencies

- `requirements.txt` is the single source of truth for dev / CI deps. Dependabot updates it weekly with grouped PRs (see `.github/dependabot.yml`).
- Hook versions in `.pre-commit-config.yaml` (including Ruff) are updated by Dependabot's `pre-commit` ecosystem — no manual bumping needed.
- `homeassistant` is **excluded** from Dependabot — it must stay in sync with the `homeassistant` key in `hacs.json`. When bumping the minimum HA version, update all three places in lockstep: `hacs.json → homeassistant`, `requirements.txt → homeassistant==`, and the prerequisite statement in `README.md`.
