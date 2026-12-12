# Developer Docs

This folder collects developer-facing setup/build notes.

## Contents

- `docs/developer/windows-build.md`: Windows binary build notes (PyInstaller).
- `docs/developer/zone-from-ascii.md`: ASCII map to zone settings tool.
- `docs/developer/wall-hug-optimization.md`: Parameter tuning for wall-hugging AI.
- `docs/developer/user-input-spec.md`: User input normalization spec and window-operation pause rules.
- `docs/developer/fog-cache-cli.md`: Fog cache build command and runtime expectations.
- `docs/developer/rubble-relief-table.md`: Rubble wall relief table generation workflow.

## Quick Setup (3.12)

Prerequisites:

- uv is installed
- Run from the repository root

```bash
uv venv --clear --python 3.12
uv pip install -p .venv/bin/python -e ".[dev]"
```

## Verification

```bash
uv run -p .venv/bin/python pytest
uv run -p .venv/bin/python ruff check
uv run -p .venv/bin/python pyright
```

## Export Documentation Images

Run from the repository root to preview the 3D models without changing published images.

```bash
uv run -p .venv/bin/python -m zombie_escape --preview-images
```

Open `imgs/preview/index.png` for the full sheet and `imgs/preview/readme.png` for the five character portraits at 64 px on light and dark backgrounds. The individual transparent PNGs are 128 × 128 px. The preview directory is ignored by Git.

After reviewing, regenerate the documentation images with the same models and poses.

```bash
uv run -p .venv/bin/python -m zombie_escape --export-images
```

This overwrites files in `imgs/exports/` using the filenames shared by both READMEs. It also regenerates the 2D item and terrain samples at 4× scale. Review the diff before committing. For headless use, set `SDL_VIDEODRIVER=dummy` and `SDL_AUDIODRIVER=dummy`.

## Multi-Python Checks

This project targets multiple Python versions. Run the same checks for each
version listed in `pyproject.toml` classifiers.

### Scripted check (recommended)

```bash
./scripts/check-multi-py.sh
```

Optional: override versions.

```bash
PY_VERSIONS="3.10 3.12" ./scripts/check-multi-py.sh
```

### What it does

- Creates per-version virtual environments in `.venv-py310`, `.venv-py311`, etc.
- Installs dev dependencies.
- Runs `python -m ruff check` and `python -m pytest` for each version.
- Runs `python -m compileall src` to verify bytecode compilation.

## Related docs

- `docs/README.md`: top-level docs index.
- `docs/design/README.md`: index of detailed design chapters.
- `docs/developer/user-input-spec.md`: user input normalization spec (keyboard/gamepad).

## Documentation Checklist for Spec Changes

When you change gameplay specs/parameters (e.g., item effects, caps, progression values),
also review and update these docs as needed:

- `README.md`
- `README-ja_JP.md`
- `docs/stages-*plus*.md`
