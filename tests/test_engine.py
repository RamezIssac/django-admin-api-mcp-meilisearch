"""MeilisearchEngine against the test server: the index setup, each write, the search contract, flush on a
failed task, the check and the fingerprint identity."""

import datetime
from io import StringIO

import pytest
from admin_api_mcp.contrib.search.engines.base import MODEL, OBJECT, Entry, Scope, SearchQuery
from admin_api_mcp.contrib.search.indexer import Indexer
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from meilisearch.errors import MeilisearchApiError

from admin_api_mcp_meilisearch.engine import FILTERABLE, SEARCHABLE, MeilisearchEngine, MeilisearchTaskError
from tests.conftest import meili_settings
from tests.testapp.admin import mcp_site
from tests.testapp.models import Customer, Product


@pytest.fixture
def ct(db):
    """The content types of the test models."""
    return {model: ContentType.objects.get_for_model(model) for model in (Customer, Product)}


def obj(content_type, pk, field, norm):
    """An object row."""
    return Entry(OBJECT, content_type, str(pk), field, "", norm, norm)


def label(content_type, field, norm, language="en"):
    """A model row."""
    return Entry(MODEL, content_type, None, field, language, norm, norm)


def stored(engine) -> set:
    """``(kind, content type id, pk, field, norm)`` of every stored document, after a flush."""
    engine.flush()
    docs = engine.client.index(engine.index_uid).get_documents({"limit": 1000}).results
    return {(d.kind, d.content_type, d.object_pk, d.field, d.norm) for d in docs}


def found(engine, text, scopes, kind=OBJECT, limit=6, offset=0) -> list:
    """``(content type id, pk, field, norm)`` of the engine's hits, in order."""
    engine.flush()
    hits = engine.search(SearchQuery(text, kind, scopes, limit=limit, offset=offset))
    return [(h.content_type.pk, h.object_pk, h.field, h.norm) for h in hits]


def test_prepare_creates_the_index_once(engine):
    engine.prepare()
    settings = engine.client.index(engine.index_uid).get_settings()
    assert (settings["searchableAttributes"], settings["filterableAttributes"]) == (SEARCHABLE, FILTERABLE)
    tasks = engine.client.get_tasks({"indexUids": [engine.index_uid]}).total
    engine.prepare()
    assert engine.client.get_tasks({"indexUids": [engine.index_uid]}).total == tasks


def test_first_write_prepares_the_index(engine, ct):
    engine.upsert([obj(ct[Customer], 1, "name", "acme trading")])
    assert engine.prepared
    engine.flush()
    [doc] = engine.client.index(engine.index_uid).get_documents().results
    assert doc.object_key == f"{ct[Customer].pk}:1"
    assert stored(engine) == {(OBJECT, ct[Customer].pk, "1", "name", "acme trading")}


def test_upsert_replaces_a_row_and_delete_rows_removes_fields(engine, ct):
    c = ct[Customer]
    engine.upsert([obj(c, 1, "name", "acme"), obj(c, 1, "email", "a@x.io"), obj(c, 2, "name", "nile")])
    engine.upsert([obj(c, 1, "name", "acme trading")])
    engine.delete_rows(c, "1", ["email"])
    engine.delete_rows(c, "1", [])
    assert stored(engine) == {(OBJECT, c.pk, "1", "name", "acme trading"), (OBJECT, c.pk, "2", "name", "nile")}


def test_replace_model_rows_keeps_object_rows(engine, ct):
    c = ct[Customer]
    engine.upsert([obj(c, 1, "name", "acme")])
    engine.replace_model_rows([label(c, "verbose_name", "customer"), label(c, "verbose_name_plural", "customers")])
    engine.replace_model_rows([label(c, "verbose_name", "client")])
    assert stored(engine) == {(OBJECT, c.pk, "1", "name", "acme"), (MODEL, c.pk, None, "verbose_name", "client")}


def test_prune_deletes_older_object_rows_of_the_content_types(engine, ct):
    c, p = ct[Customer], ct[Product]
    engine.upsert([obj(c, 1, "name", "old"), obj(p, "P-1", "name", "old product"), label(c, "model_name", "customer")])
    engine.flush()
    cutoff = datetime.datetime.now(datetime.timezone.utc)
    engine.upsert([obj(c, 2, "name", "new")])
    assert engine.prune([c], older_than=cutoff) == 0
    assert stored(engine) == {
        (OBJECT, c.pk, "2", "name", "new"),
        (OBJECT, p.pk, "P-1", "name", "old product"),
        (MODEL, c.pk, None, "model_name", "customer"),
    }


def test_search_pages_candidates_and_returns_their_rows(engine, ct):
    c = ct[Customer]
    engine.upsert(
        [
            obj(c, 1, "name", "acme trading"),
            obj(c, 1, "email", "acme@x.io"),
            obj(c, 2, "name", "acme logistics"),
            obj(c, 3, "name", "nile foods"),
        ]
    )
    scope = Scope([c], ("name", "email"))
    rows = found(engine, "acme", [scope])
    pks = [pk for _ct, pk, _f, _n in rows]
    assert set(pks) == {"1", "2"}
    assert pks == sorted(pks, key=pks.index)  # each candidate's rows together
    first, second = found(engine, "acme", [scope], limit=1), found(engine, "acme", [scope], limit=1, offset=1)
    assert {r[1] for r in first} | {r[1] for r in second} == {"1", "2"}
    assert len({r[1] for r in first}) == len({r[1] for r in second}) == 1
    assert found(engine, "acme", [Scope([c], ("email",))]) == [(c.pk, "1", "email", "acme@x.io")]
    assert found(engine, "zzz", [scope]) == []
    assert found(engine, "", [scope]) == found(engine, "acme", []) == []


def test_search_scopes_kind_and_content_type(engine, ct):
    c, p = ct[Customer], ct[Product]
    engine.upsert([obj(c, 1, "name", "acme"), obj(p, 'A"\\1', "name", "acme widget")])
    engine.replace_model_rows([label(c, "verbose_name", "acme customer")])
    assert found(engine, "acme", [Scope([p], ("name",))]) == [(p.pk, 'A"\\1', "name", "acme widget")]
    assert found(engine, "acme", [Scope([c])], kind=MODEL) == [(c.pk, None, "verbose_name", "acme customer")]


def test_search_scores_and_orders_each_candidates_rows(engine, ct):
    c = ct[Customer]
    engine.upsert([obj(c, 1, "name", "acme trading"), obj(c, 1, "email", "acmee@x.io")])
    engine.flush()
    hits = engine.search(SearchQuery("acme", OBJECT, [Scope([c], ("name", "email"))]))
    assert [h.field for h in hits] == ["name", "email"]
    assert 0 < hits[1].engine_score < hits[0].engine_score <= 1


def test_flush_raises_on_a_failed_task_once(engine, ct):
    engine.upsert([obj(ct[Customer], 1, "name", "acme")])
    engine.flush()
    engine.flush()  # nothing queued
    index = engine.client.index(engine.index_uid)
    engine.client.wait_for_task(index.update_filterable_attributes([]).task_uid)
    engine.prune([ct[Customer]], older_than=datetime.datetime.now(datetime.timezone.utc))
    with pytest.raises(MeilisearchTaskError, match=r"^Meilisearch task \d+ \(documentDeletion\) failed: \{"):
        engine.flush()
    engine.upsert([obj(ct[Customer], 2, "name", "nile")])
    engine.flush()


def test_a_failed_setup_task_raises(engine):
    engine.prepare()
    with pytest.raises(MeilisearchTaskError, match="indexCreation"):  # a second creation fails
        engine._wait(engine.client.create_index(engine.index_uid).task_uid)


def test_prepare_raises_other_api_errors(server, settings):
    engine = MeilisearchEngine("meili", {**settings.MEILI_OPTIONS, "INDEX": "bad index uid!"})
    with pytest.raises(MeilisearchApiError, match="invalid_index_uid"):
        engine.prepare()


def test_options_and_identity():
    engine = MeilisearchEngine("meili", {"URL": "http://proxy/MEILI-X/", "API_KEY": "k", "INDEX": "i", "TIMEOUT_MS": 5})
    assert (engine.url, engine.index_uid, engine.timeout_ms) == ("http://proxy/MEILI-X", "i", 5)
    assert engine.client.config.api_key == "k"
    assert engine.identity() == "http://proxy/MEILI-X/i"
    engine.flush()  # nothing queued: no request to the unreachable URL
    defaults = MeilisearchEngine()
    assert (defaults.name, defaults.url, defaults.index_uid, defaults.timeout_ms) == (
        "meili",
        "http://127.0.0.1:7700",
        "admin_api_mcp",
        60000,
    )
    assert defaults.client.config.api_key is None


def test_check(engine):
    assert engine.check() == []
    down = MeilisearchEngine("meili", {"URL": "http://127.0.0.1:9"})
    [error] = down.check()
    assert (error.id, error.msg) == (
        "admin_api_mcp_meilisearch.E001",
        "Meilisearch at http://127.0.0.1:9 is not reachable.",
    )
    assert error.hint == "Start the server or fix ADMIN_API_SEARCH['ENGINES']['meili']['OPTIONS']['URL']."


def test_fingerprint_names_the_index(engine, settings):
    before = Indexer(sites=[mcp_site]).fingerprint(Customer)
    settings.ADMIN_API_SEARCH = meili_settings(INDEX=f"{engine.index_uid}_other")
    assert Indexer(sites=[mcp_site]).fingerprint(Customer) != before


def test_search_index_ensure_builds_a_fresh_index(indexer, engine):
    Customer.objects.create(name="Acme Trading")
    out = StringIO()
    call_command("search_index", "ensure", stdout=out)
    assert "rebuilt: testapp.customer, testapp.product" in out.getvalue()
    assert (OBJECT, ContentType.objects.get_for_model(Customer).pk, "1", "name", "acme trading") in stored(engine)
    out = StringIO()
    call_command("search_index", "ensure", stdout=out)
    assert "rebuilt: nothing" in out.getvalue()
