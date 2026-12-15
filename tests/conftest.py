import time
import uuid

import meilisearch
import pytest
from admin_api_mcp.contrib.search.conf import get_engine
from admin_api_mcp.contrib.search.indexer import Indexer, set_indexer
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model

from tests.testapp.admin import mcp_site

BACKEND = "admin_api_mcp_meilisearch.engine.MeilisearchEngine"
SERVER_WAIT = 30  # seconds for the Meilisearch server (a CI service container) to answer /health


def meili_settings(**options) -> dict:
    """``ADMIN_API_SEARCH`` with the Meilisearch engine on the test server, ``options`` on top."""
    options = {**django_settings.MEILI_OPTIONS, **options}
    return {"DEFAULT_ENGINE": "meili", "ENGINES": {"meili": {"BACKEND": BACKEND, "OPTIONS": options}}}


@pytest.fixture(scope="session")
def server():
    """Wait for the test server to answer its health check."""
    client = meilisearch.Client(django_settings.MEILI_OPTIONS["URL"], django_settings.MEILI_OPTIONS["API_KEY"])
    deadline = time.monotonic() + SERVER_WAIT
    while not client.is_healthy():
        if time.monotonic() > deadline:
            pytest.fail(f"No Meilisearch server at {client.config.url}: set MEILI_URL or start one.")
        time.sleep(0.5)


@pytest.fixture
def engine(server, settings, db):
    """The engine on an index of its own, deleted after the test."""
    uid = f"test_{uuid.uuid4().hex}"
    settings.ADMIN_API_SEARCH = meili_settings(INDEX=uid)
    engine = get_engine()
    yield engine
    engine.client.wait_for_task(engine.client.delete_index(uid).task_uid)


@pytest.fixture
def indexer(engine):
    """The indexer of the test MCP site, used by the signals and commands."""
    indexer = Indexer(sites=[mcp_site])
    set_indexer(indexer)
    yield indexer
    set_indexer(None)


@pytest.fixture
def indexed(indexer, django_capture_on_commit_callbacks):
    """Create objects inside this context manager: their post_save rows are queued on exit."""
    return lambda: django_capture_on_commit_callbacks(execute=True)


@pytest.fixture
def search_resolve(rf, db, engine, indexer):
    """Call ``resolve_entities`` for one term as a superuser and return its result."""
    user = get_user_model().objects.create_superuser("root", "r@x.io", "pw")

    def do(term):
        engine.flush()
        request = rf.post("/mcp/")
        request.user = user
        result = mcp_site.call_tool(request, "resolve_entities", {"terms": [{"text": term}]})
        return result.data["results"][0]

    return do
