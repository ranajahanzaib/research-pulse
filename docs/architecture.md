# System architecture and implementation status

The repository currently supports two separate workflows: a local bounded release pipeline and a Cloudflare demo workspace. The web workspace does not read the local Python API or generated releases; its charts use the checked-in synthetic fixture, while a separate screen queries live works metadata through a same-origin Worker route.

```text
Local research workflow
OpenAlex Works API → bounded source JSON + manifest → atlas JSON + manifest → local Python API

Cloudflare demo workflow
Static Next.js export → Worker assets binding
Live search screen → /api/openalex/works → Worker → OpenAlex Works API
```

## Components

- `pipelines/ingestion/openalex.py` retrieves a caller-limited set of works, normalizes selected fields, preserves source records and provenance, and writes a SHA-256 sidecar manifest. Its cursor requests currently have no API-key support; see [source scope and limits](data-sources.md#openalex-works).
- `pipelines/ingestion/resolve_publications.py` conservatively merges cross-source records by normalized DOI when titles and years do not conflict, preserving source records and emitting an identity audit. `pipelines/analytics/build_atlas_release.py` computes complete-year topic shares, field and cohort-normalized measures, forward holdout diagnostics, coverage/quality, deterministic field-band coordinates, and writes a release plus manifest.
- `pipelines/validation/validate_release.py` checks release invariants in Python and verifies the adjacent manifest's size, digest, and release ID when present. It does not load or execute the JSON Schema files; CI separately checks those schema files parse as JSON.
- `apps/api` is a local, read-only Python HTTP server. It loads a JSON release file and dispatches bounded in-memory queries. It has no database adapter.
- `apps/web` is a statically exported Next.js application. The workspace imports `datasets/fixtures/atlas.json` for its maps/charts/table and offers a separate Live OpenAlex works search. It does not load a generated atlas release from the local API.
- `worker/index.ts` serves the exported assets and proxies a length-bounded search request to the fixed OpenAlex Works endpoint. It caps the result count, selects response fields, applies a per-IP request limit and response cache, and returns errors without leaking upstream response bodies. It reads `OPENALEX_API_KEY` as an optional Worker secret and adds it only to the upstream request.
- `wrangler.jsonc` routes `/api/*` through the Worker and connects the static output through `ASSETS`. It does not configure D1 or R2.

## Implemented interface

The interface includes a taxonomy-style topic map, topic trend chart, field composition chart, synthetic growth ranking, topic table, topic detail panel, and live OpenAlex works search. The trend, field, and growth screens are backed by the synthetic fixture. There is no live atlas release selection, citation graph, field-flow view, embedding map, clustering, saved collection, export, or concept-migration workbench.

The Worker search is an online metadata lookup, not a research release. It is bounded to one API page and is not used to compute the atlas charts or their denominators. If that request fails, the synthetic atlas remains available.

## Optional research services

Axum and PostgreSQL are not present in the current repository or required by either workflow. The Python API is intended as a local read-only reference service. Persistent indexed search, hosted release metadata, immutable artifact publication to object storage, promotion/rollback, and scheduled research processing are not implemented. Scientific data acquisition and release generation remain local CLI jobs; the Cloudflare Worker should handle only the small interactive search proxy and static assets.

For formulas and interpretation limits, see [research measures](methodology.md). For artifact contents, operating steps, and troubleshooting, see [operations](operations.md).
