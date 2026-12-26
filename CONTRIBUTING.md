# Contributing to SparklVC

Thanks for your interest in contributing.

This repository is the open-source version of SparklVC, a local-first version history and visual comparison tool for design files.

## Before you start

- Please read [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
- For security issues, do **not** open a public issue. See [SECURITY.md](SECURITY.md).
- For larger changes, open an issue first so we can align on scope and approach.

## Development setup (Windows)

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Run the app locally:

```powershell
.\.venv\Scripts\python.exe run_sparklvc.py
```

## Project principles

When contributing, preserve these core guarantees:

- **Do not damage user design files.** Never modify, move, rename, or delete source files.
- **Restore must be safe.** Restores create new copies; never overwrite originals.
- **Local-first and privacy-respecting.** No cloud dependency for core behavior.
- **Capture is resilient.** Preview/export failures must not block version capture.
- **Immutable history.** Stored objects are content-addressed and hash-verified.

## Branching and commits

- Create a branch from `main` (or the default integration branch used by maintainers).
- Use clear commit messages, e.g. `feat: ...`, `fix: ...`, `docs: ...`, `test: ...`, `chore: ...`.
- Keep commits focused and reviewable.

## Pull request checklist

- [ ] The change is scoped and explained clearly.
- [ ] Tests added/updated where appropriate.
- [ ] `python -m pytest -q` passes locally.
- [ ] No secrets, personal files, sample client files, databases, `.venv`, or build artifacts are included.
- [ ] Docs updated if behavior/setup changed.
- [ ] UI changes include screenshots/video when relevant.

## Code style / notes

- Python code should be readable, typed where practical, and covered by tests.
- Prefer small, safe changes over broad refactors.
- Add comments/docstrings when behavior is non-obvious (especially file safety, hashing, save detection, and platform-specific logic).
- The web UI is plain HTML/CSS/JS (no build step).

## Reporting bugs

Please include:
- Windows version
- Python version (if running from source)
- SparklVC version/commit
- Steps to reproduce
- Expected vs actual behavior
- Logs/screenshots (with personal paths redacted as needed)

## License

By contributing, you agree that your contributions will be licensed under the Apache License 2.0.
