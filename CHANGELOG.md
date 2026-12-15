# Changelog

## 0.1.0 (Unreleased)

### Added

- **`MeilisearchEngine`** (`admin_api_mcp_meilisearch.engine.MeilisearchEngine`), a search engine for
  `admin_api_mcp.contrib.search` configured under `ADMIN_API_SEARCH["ENGINES"]` with the options `URL`, `API_KEY`,
  `INDEX` and `TIMEOUT_MS`. It stores the object and model rows in one Meilisearch index and finds candidates with
  Meilisearch's prefix and typo matching; the core post-filters them through each admin's `get_queryset(request)`.
- The engine hooks of django-admin-api-mcp 0.3: `prepare()` creates the index and sets its searchable and
  filterable attributes, `flush()` waits for the queued write tasks and raises `MeilisearchTaskError` when one
  failed, `identity()` is `URL/INDEX`.
- Check `admin_api_mcp_meilisearch.E001`: the server does not answer its health check.
- Tested on Django 4.2, 5.2, 6.0 and 6.1, Python 3.10 to 3.14, against Meilisearch v1.60.1.
