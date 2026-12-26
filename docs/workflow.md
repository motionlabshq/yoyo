# Development Workflow (WIP)

This is a lightweight workflow for contributors.

## Branching

- Create a feature/fix branch from `main`.
- Suggested names:
  - `feature/<short-name>`
  - `fix/<short-name>`
  - `docs/<short-name>`

## Local checks

Run tests before opening a PR:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

If you changed frontend JS syntax-sensitive code, also run:

```powershell
node --check sparklvc/web/static/app.js
```

## Commits

- Prefer small, focused commits.
- Use prefixes like `feat:`, `fix:`, `docs:`, `test:`, `chore:`.
- Do not commit secrets, local app data, build outputs, or real client files.

## Pull requests

Include in the PR description:
- what changed
- why it changed
- how it was tested
- screenshots for UI changes (if applicable)

## Releases (maintainers)

Release steps may include:
- merge approved PRs
- run full test suite
- build Windows EXE
- publish release notes and checksums
