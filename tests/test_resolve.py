"""resolve_entities through AdminMcpSite.call_tool on the Meilisearch engine: match types, typos, Arabic, the
admin's scoping and redaction, and rows kept current by the signals."""

from io import StringIO

import pytest
from django.core.management import call_command

from tests.testapp.models import Customer, Product


def picks(listing, *keys):
    """The ``keys`` of each candidate in ``listing``."""
    return [tuple(c[k] for k in keys) for c in listing["candidates"]]


@pytest.fixture
def data(indexer):
    """Customers and products, indexed by ``rebuild_search_index``."""
    customers = {
        name: Customer.objects.create(name=name, email=email, tax_id=tax_id, region=region)
        for name, email, tax_id, region in [
            ("Acme Trading", "sales@acme.test", "TX-4471", "north"),
            ("Acme Logistics", "", "", "south"),
            ("Nile Foods", "", "", "north"),
            ("مكتبة النور", "", "", "north"),
        ]
    }
    products = {sku: Product.objects.create(sku=sku, name=name) for sku, name in [("AW-1", "Acme Widget")]}
    call_command("rebuild_search_index", stdout=StringIO())
    return {"customers": customers, "products": products}


def test_prefix_across_models_is_ambiguous(search_resolve, data):
    out = search_resolve("acme")
    assert out["objects"]["status"] == "ambiguous"
    assert sorted(picks(out["objects"], "label", "match", "confidence", "matched_field")) == [
        ("Acme Trading", "prefix", 0.85, "name"),
        ("Acme Widget", "prefix", 0.85, "name"),
    ]


def test_two_words_resolve_one_object(search_resolve, data):
    out = search_resolve("Acme  TRADING")
    assert out["objects"]["status"] == "unique"
    assert picks(out["objects"], "label", "match", "confidence") == [("Acme Trading", "exact", 1.0)]


def test_typo_is_fuzzy(search_resolve, data):
    out = search_resolve("tradng")
    assert picks(out["objects"], "label", "match") == [("Acme Trading", "fuzzy")]
    assert 0 < out["objects"]["candidates"][0]["confidence"] < 0.6


@pytest.mark.parametrize(
    "term, label, match",
    [("النور", "مكتبة النور", "word"), ("مكت", "مكتبة النور", "prefix"), ("nil", "Nile Foods", "prefix")],
)
def test_arabic_and_prefix_terms(search_resolve, data, term, label, match):
    out = search_resolve(term)
    assert out["objects"]["status"] == "unique"
    assert picks(out["objects"], "label", "match") == [(label, match)]


def test_code_field_matches_exact_code(search_resolve, data):
    out = search_resolve("aw-1")
    assert picks(out["objects"], "label", "match", "matched_field") == [("Acme Widget", "exact_code", "sku")]


def test_email_matches_its_field(search_resolve, data):
    out = search_resolve("sales@acme.test")
    assert picks(out["objects"], "label", "match", "matched_field") == [("Acme Trading", "exact", "email")]


def test_get_queryset_scopes_the_candidates(search_resolve, data):
    assert search_resolve("logistics")["objects"]["status"] == "none"


def test_redacted_field_is_never_stored_or_found(search_resolve, data, engine):
    assert search_resolve("TX-4471")["objects"]["status"] == "none"
    stored = engine.client.index(engine.index_uid).get_documents({"limit": 100}).results
    assert {doc.field for doc in stored if doc.kind == "object"} == {"name", "email", "sku"}


def test_model_labels(search_resolve, data):
    out = search_resolve("customers")
    assert picks(out["models"], "model", "match") == [("testapp.customer", "exact")]


def test_signals_keep_rows_current(search_resolve, data, indexed):
    with indexed():
        Customer.objects.create(name="Delta Freight")
    assert picks(search_resolve("delta")["objects"], "label") == [("Delta Freight",)]
    with indexed():
        customer = data["customers"]["Nile Foods"]
        customer.name = "Nile Fresh"
        customer.save()
    assert search_resolve("foods")["objects"]["status"] == "none"
    assert picks(search_resolve("fresh")["objects"], "label") == [("Nile Fresh",)]
    with indexed():
        data["products"]["AW-1"].delete()
    assert picks(search_resolve("widget")["objects"], "label") == []
