# django-admin-api-mcp-meilisearch

A [Meilisearch](https://www.meilisearch.com/) search engine for
[django-admin-api-mcp](https://github.com/RamezIssac/django-admin-api-mcp): its `resolve_entities` tool finds
candidates in a Meilisearch index, with typo tolerance and prefix search, and the core keeps every rule of the
built-in `db` engine. Each admin's `get_queryset(request)` scopes the candidates, redacted fields are never
indexed, and the tool's own match rules score the hits.

Requires Python 3.10+, Django 4.2+, django-admin-api-mcp 0.3+ (the release with the engine hooks) and a
Meilisearch server. Tested with Meilisearch v1.60.1 and the `meilisearch` Python SDK 0.43.0.

## Install

```bash
pip install django-admin-api-mcp-meilisearch
```

```python
INSTALLED_APPS = [
    # ...
    "admin_api_mcp",
    "admin_api_mcp.contrib.search",
]

ADMIN_API_SEARCH = {
    "DEFAULT_ENGINE": "meili",
    "ENGINES": {
        "meili": {
            "BACKEND": "admin_api_mcp_meilisearch.engine.MeilisearchEngine",
            "OPTIONS": {
                "URL": "http://127.0.0.1:7700",
                "API_KEY": os.environ["MEILI_API_KEY"],
                "INDEX": "admin_api_mcp",
                "TIMEOUT_MS": 60000,
            },
        },
    },
}
```

Then build the index, and run the same command after `migrate` on every deploy:

```bash
python manage.py search_index ensure
```

## Settings

| Option | Default | Meaning |
|---|---|---|
| `URL` | `http://127.0.0.1:7700` | The Meilisearch server. |
| `API_KEY` | `None` | A key with search, document, index, settings and task rights on `INDEX`. |
| `INDEX` | `admin_api_mcp` | The index that holds every row: object rows and model label rows. |
| `TIMEOUT_MS` | `60000` | How long `search_index ensure` and `rebuild_search_index` wait for a write task. |

Note: give each site its own `INDEX` on a shared server and not one index for several sites, because
each site's rebuild deletes the rows the other sites wrote.

## How it works

- **Writes are tasks.** Saves and deletes queue a task after the transaction commits. `search_index ensure` and
  `rebuild_search_index` wait for the tasks of each model and stop with an error when one failed. A failed task
  from a save shows in Meilisearch's task list and fails the next `ensure`.
- **The index is set up on first use.** `prepare()` creates `INDEX` with the primary key `id` and sets
  `searchableAttributes: ["norm"]` and `filterableAttributes: ["kind", "content_type", "field", "object_key",
  "indexed_at"]`. `ensure` and `rebuild_search_index` call it; each process also calls it once before its first
  read or write.
- **Search.** The engine queries the folded `norm` with the folded term (`matchingStrategy: "all"`): one request
  picks the best objects (`distinct` on `object_key`), a second returns their matching rows with
  `_rankingScore`. The core then post-filters the objects through the admin's `get_queryset(request)` and scores
  them: `exact`, `prefix` and `word` from the stored text, `fuzzy` from the ranking score for a typo.
- **Rebuild state.** `identity()` is `URL/INDEX`. A change of server or index changes every model's fingerprint
  and `search_index ensure` rebuilds them.
- **Check.** `admin_api_mcp_meilisearch.E001`: the server at `URL` does not answer its health check. It runs with
  `manage.py check --database default` and at the start of `search_index ensure`.

Meilisearch matches words, word prefixes and typos. A term inside a word (`cme` in `acme`) finds nothing; the
`db` engine matches it as `contains`.

## Development

The tests need a Meilisearch server:

```bash
docker run -d -p 7700:7700 getmeili/meilisearch:v1.60.1
uvx nox -s "tests(django=6.1)"     # or: uv venv && uv pip install -e . --group dev && .venv/bin/pytest
```

`MEILI_URL` and `MEILI_API_KEY` point the tests at another server. Until django-admin-api-mcp 0.3.0 is on PyPI,
uv installs the core from the commit pinned in `pyproject.toml` (`[tool.uv] override-dependencies`). Note:
install with uv and not pip, because pip ignores that table and looks for 0.3 on PyPI.

## License

MIT
