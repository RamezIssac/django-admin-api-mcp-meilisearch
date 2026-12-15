"""Test matrix and lint, run with nox (https://nox.thea.codes).

    uvx nox                              # everything: lint + the whole matrix
    uvx nox -s lint
    uvx nox -s "tests(django=6.1)"       # one combination (see `uvx nox -l`)
    uvx nox -s tests -- -k resolve       # extra args go to pytest

The tests need a Meilisearch server at MEILI_URL (default http://127.0.0.1:7700, see tests/settings.py).
uv installs django-admin-api-mcp from the source in pyproject.toml's ``[tool.uv]`` table.
"""

from __future__ import annotations

import nox

nox.needs_version = ">=2025.2.9"
nox.options.default_venv_backend = "uv"
nox.options.reuse_venv = "yes"
nox.options.sessions = ["lint", "tests"]

PYPROJECT = nox.project.load_toml("pyproject.toml")

# The core's rows: each Django version on the lowest Python it supports, plus one row each for the
# Python and Django versions between and above them.
DJANGOS = {"4.2": "3.10", "5.2": "3.12", "6.1": "3.13"}
MATRIX = [nox.param(python, django, id=f"django={django}") for django, python in DJANGOS.items()] + [
    nox.param(python, django, id=f"django={django}, python={python}")
    for python, django in (("3.11", "5.2"), ("3.12", "6.0"), ("3.14", "6.1"))
]


@nox.session
@nox.parametrize("python, django", MATRIX)
def tests(session: nox.Session, django: str) -> None:
    """The test suite on one Django version, against the Meilisearch server at MEILI_URL."""
    major, minor = django.split(".")
    dev = nox.project.dependency_groups(PYPROJECT, "dev")
    session.install("-e", ".", *dev, f"django>={django},<{major}.{int(minor) + 1}")
    session.run("pytest", "-q", "-rs", *session.posargs)


@nox.session(python="3.12")
def lint(session: nox.Session) -> None:
    """ruff check, ruff format --check and zizmor (the workflows), with the versions of the lint group."""
    session.install(*nox.project.dependency_groups(PYPROJECT, "lint"))
    session.run("ruff", "check", ".")
    session.run("ruff", "format", "--check", "admin_api_mcp_meilisearch", "tests", "noxfile.py")
    session.run("zizmor", "--offline", ".github/workflows")
