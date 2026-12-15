# Releasing

1. **CHANGELOG entry.** The release turns `## 0.1.0 (Unreleased)` into `## X.Y.Z (YYYY-MM-DD)`: the workflow
   requires that heading and uses its section as the GitHub Release notes.
2. **Core from PyPI.** Once the django-admin-api-mcp release the package needs is on PyPI, delete the `[tool.uv]`
   table from `pyproject.toml`: CI then tests against the released core. The release workflow stops while the
   table is there.
3. **Bump `version`** in `pyproject.toml` (PEP 440, e.g. `0.1.0`).
4. **PR merged to `main`** with CI green (lint, the Django matrix against the Meilisearch service and the `build` job).
5. **Tag on main:** `git tag vX.Y.Z <merge-commit> && git push origin vX.Y.Z`. The
   [release workflow](.github/workflows/release.yml) checks that the tagged commit is on `main` and that the tag
   equals the pyproject version, re-runs the full CI, publishes the sdist and wheel to PyPI with trusted publishing
   after the `pypi` environment approval, then creates the GitHub Release.

   Note: date the CHANGELOG heading and bump the version in the release PR, not after tagging, because the tag
   ruleset blocks moving or deleting a pushed `v*` tag.

## One-time setup (maintainer)

1. On PyPI: https://pypi.org/manage/account/publishing/ → *Add a new pending publisher* (GitHub tab):
   - PyPI project name: `django-admin-api-mcp-meilisearch`
   - Owner: `RamezIssac` · Repository: `django-admin-api-mcp-meilisearch`
   - Workflow name: `release.yml` · Environment name: `pypi`
2. On GitHub: Settings → Environments → *New environment* `pypi`, optionally with required reviewers.
3. On GitHub: Settings → Rules → Rulesets → *New branch ruleset* for `main` with *Require status checks to pass*:
   `lint`, `build` and every `tests(...)` job of CI.
4. On GitHub: Settings → Rules → Rulesets → *New tag ruleset*, enforcement *Active*, target tags *Include by
   pattern* `v*`, rules *Restrict updates*, *Restrict deletions* and *Block force pushes*, with an empty bypass list.
