# System architecture and implementation status

The repository currently supports two separate workflows: a local bounded release pipeline and a Cloudflare demo workspace. The web workspace does not read the local Python API or generated releases; its charts use the checked-in synthetic fixture, while a separate screen queries live works metadata through a same-origin Worker route.

```text
Local research workflow
OpenAlex Works API → bounded source JSON + manifest → atlas JSON + manifest → local Python API

Cloudflare delivery workflow
Static Next.js export → Worker assets binding
Live search screen → /api/openalex/works → Worker → OpenAlex Works API
Local/CI release job → validated immutable atlas + manifest → R2
GET current pointer and artifact → Worker streams from R2
```

## Components

- `pipelines/ingestion/openalex.py` retrieves a caller-limited set of works, normalizes selected fields, preserves source records and provenance, and writes a SHA-256 sidecar manifest. Its cursor requests currently have no API-key support; see [source scope and limits](data-sources.md#openalex-works).
- `pipelines/ingestion/semantic_scholar.py` and `pipelines/ingestion/pes2o_v3.py` provide resumable, bounded source acquisitions. The first uses a query-scoped continuation API; the second streams one locally downloaded, revision-pinned Zstandard shard and omits its full-text payload. Both write license and attribution notices, metadata coverage, and checksum sidecars.
- `pipelines/ingestion/resolve_publications.py` conservatively merges cross-source records by normalized DOI when titles and years do not conflict, preserving source records and emitting an identity audit. `pipelines/analytics/build_atlas_release.py` computes complete-year topic shares, field and cohort-normalized measures, forward holdout diagnostics, coverage/quality, deterministic field-band coordinates, and writes a release plus manifest.
- `pipelines/validation/validate_release.py` checks release invariants in Python and verifies the adjacent manifest's size, digest, and release ID when present. It does not load or execute the JSON Schema files; CI separately checks those schema files parse as JSON.
- `apps/api` is a local, read-only Python HTTP server. It loads a JSON release file and dispatches bounded in-memory queries. It has no database adapter.
- `apps/web` is a statically exported Next.js application. It defaults to `datasets/fixtures/atlas.json`, can select the currently promoted R2 release through the Worker, persists saved views in browser local storage, and exports bounded attributed datasets and SVG views. It does not load a generated release from the local Python API.
- `worker/index.ts` serves the exported assets, proxies a length-bounded search request to OpenAlex, and streams immutable release artifacts from R2. Authenticated promotion checks the candidate manifest and object size, compares the expected active release, and writes the small pointer conditionally using the current R2 ETag. The Worker does not parse or compute on atlas data.
- `pipelines/deployment/publish_release.py` validates an atlas release and manifest outside the Worker, uploads it under its release ID and SHA-256, verifies the remote bytes, and can request promotion or rollback.
- `wrangler.jsonc` routes `/api/*` through the Worker, connects the static output through `ASSETS`, and binds the R2 release bucket. It does not configure D1.

## Implemented interface

The interface includes a taxonomy-style topic map, topic trend chart, field composition chart, growth ranking, topic table, topic detail panel, concept adoption workbench, citation intelligence workbench, release comparisons, a reviewed topic migration mapping, observed cross-field citation flows, live OpenAlex works search, browser-local collections, JSON/CSV metrics exports, and SVG visualization exports. The concept workbench reports bounded-release abstract coverage, field/year adoption, representative works, observed within-release citation edges, and inferred same-abstract co-mentions. Citation intelligence compares topic-year publication and observed citation activity, reports release coverage, and summarizes field-to-field flows. Community discovery and cross-release lineage are generated as a separate offline analytics artifact from the SPECTER2 index and within-release citation links. The workspace can display the bundled synthetic fixture or the currently promoted published release. Topic mappings between releases require analyst review; no automated taxonomy ancestry is inferred. The optional similarity indexes are separate retrieval artifacts.

The Worker search is an online metadata lookup, not a research release. It is bounded to one API page and is not used to compute the atlas charts or their denominators. The web client reads the current release pointer, fetches the referenced manifest and immutable atlas artifact, checks the artifact byte count and SHA-256 digest, then validates release identity and coverage. The pointer's recorded predecessor is loaded only for the comparison view and passes the same checks. If no release has been promoted, the synthetic atlas remains available.

## Optional research services

Axum and PostgreSQL are not present in the current repository or required by either workflow. The Python API is intended as a local read-only reference service. The edge-only mode serves the static synthetic atlas and live search. Full research mode runs data acquisition, analytics, and checksum validation locally or in CI, then publishes immutable artifacts to R2. The Worker handles static assets, search, release metadata, and streamed artifact delivery; it does not run scientific processing.

For formulas and interpretation limits, see [research measures](methodology.md). For artifact contents, operating steps, and troubleshooting, see [operations](operations.md).
