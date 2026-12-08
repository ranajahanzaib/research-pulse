# Research Frontier Atlas

A research publication catalog and bounded release pipeline with provenance checks, release-relative summaries, a synthetic exploration workspace, and a live works-search screen.

## Live Demo / Preview

[Open the Research Pulse live preview](https://research-pulse.r4na.workers.dev).

![Research Frontier Atlas Workspace](docs/screenshots/overview.png)

---

## Overview

Research literature tools need clear boundaries between a bounded retrieval, a defined corpus, and claims about the global literature. Research Frontier Atlas makes those limits visible in its release metadata and documentation.

**Research Frontier Atlas** is designed from first principles around data provenance, reproducibility, and transparent boundaries:

- **Bounded ingestion:** Retrieves up to 10,000 OpenAlex works per invocation and writes source provenance plus a SHA-256 sidecar. The current CLI does not send an API key, so current upstream cursor authentication limits it to a first-page-sized run (up to 100 records); see [data-source limits](docs/data-sources.md#openalex-works) and [OpenAlex authentication](https://help.openalex.org/api/authentication/).
- **Release-relative analytics:** Counts primary-topic assignments, computes within-release shares and endpoint share change, and reports missingness, duplicate IDs, and coverage. These are not global estimates or validated forecasts.
- **Exploration workspace:** Shows the bundled synthetic fixture or selects the currently published R2 release. Published release manifests, byte counts, and SHA-256 digests are checked before use. Workbenches cover topic frontiers and trends, abstract concept adoption, observed citation activity, cross-field citation flows, and comparisons with the previous promoted release. Topic rename review mappings are local to this browser and release pair. Metrics identify the release corpus and coverage; comparisons warn when release scopes differ.
- **Local read-only API:** Serves one JSON release through bounded, in-memory endpoints. It is a local reference service, not a database-backed search service.

---

## Visual Showcase

### Primary Topic Landscape

The workspace includes a 2D Cartesian topic map rendered with deck.gl. In the current demo, fixture topics are arranged in illustrative field bands across four quadrants (_Computing & Methods_, _Physical Sciences_, _Life Sciences_, and _Society & Systems_); node size and color are fixture display values, not measured distances or a semantic layout.

![Atlas Map Overview](docs/screenshots/overview.png)

---

### Topic Deep-Dive Profile

Selecting any topic opens a profile panel showing fixture paper volume, release-relative share, endpoint share change, first indexed year, and annual publication counts.

![Topic Profile](docs/screenshots/topic-profile.png)

---

### Longitudinal Volume Trends

A multi-series D3 timeline displays the fixture's annual publication counts by topic. Its dates and values are illustrative, not a live query or a full-corpus trend.

![Topic Trends](docs/screenshots/topic-trends.png)

---

### Corpus Field Composition

An interactive ECharts donut groups the fixture's illustrative paper counts by field (Computer Science, Biology, Medicine, Physics, Chemistry, Earth Sciences, and Social Sciences).

![Field Mix](docs/screenshots/field-mix.png)

---

### Growth Signals (Synthetic Fixture)

Shows the fixture's endpoint changes in release-relative shares. These illustrative values do not measure real research growth or predict future frontiers.

![Growth Signals](docs/screenshots/growth-signals.png)

---

### Topic Table Browser

A sortable TanStack Table view with volume formatting, growth badges from the synthetic fixture, and row selection connected to the topic profile inspector.

![Topic Browser](docs/screenshots/topic-browser.png)

---

### Real-Time Keyword & Field Filtering

Client-side filtering by topic title and field updates the spatial map, active topic counts, and summary statistics.

![Search and Filter](docs/screenshots/search-filter.png)

---

### Verified Local REST API & CLI Pipeline

A locally validated release can be served via the lightweight Python API and queried with standard HTTP clients. The API reads one release file and paginates in memory.

![CLI and REST API Demonstration](docs/screenshots/api-terminal.png)

---

## Architecture & Data Flow

```text
OpenAlex Works API
        │
        ▼ Bounded cursor retrieval (CLI default 100; limit 1–10,000)
Normalized Source JSON + SHA-256 Provenance Manifest
        │
        ▼ Deterministic analytics & field-band layout
Atlas Release JSON + Verification Manifest
        │                           │
        ▼                           ▼
Local Read-Only JSON API      Web Application
(Python ThreadingHTTPServer)  (Next.js · deck.gl · D3 · ECharts)
```

| Component              | Path                                         | Description                                                                                  |
| ---------------------- | -------------------------------------------- | -------------------------------------------------------------------------------------------- |
| **Data Ingestion**     | `pipelines/ingestion/openalex.py`            | Bounded cursor ingestion with DOI normalization and SHA-256 manifest generation.             |
|                        | `pipelines/ingestion/semantic_scholar.py`, `pipelines/ingestion/pes2o_v3.py` | Resumable Semantic Scholar search and pinned peS2o V3 shard ingestion with source-specific terms and checksums. |
| **Release Analytics**  | `pipelines/analytics/build_atlas_release.py` | Conservative identity resolution, complete-year topic shares, normalized trends, holdout diagnostics, and quality/coverage scoring. |
| **Paper Retrieval**   | `pipelines/analytics/embed_papers.py`, `pipelines/analytics/query_embeddings.py` | Optional pinned SPECTER2 title/abstract vectors, resumable HNSW paper and topic indexes, and similar-paper/topic queries. |
| **Community Lineage** | `pipelines/analytics/discover_communities.py` | Deterministic embedding/citation communities, representative-paper labels, annual membership summaries, and cross-release Jaccard lineage. |
| **Release Validation** | `pipelines/validation/validate_release.py`   | Python release-invariant checks and optional sidecar size, digest, and ID verification.        |
| **Reference API**      | `apps/api/server.py`                         | Standalone read-only HTTP service with cursor pagination and search.                         |
| **Interactive Web UI** | `apps/web/`                                  | Static-exported Next.js workspace with fixture-based atlas views and a live OpenAlex search. |
| **Cloudflare Worker**  | `worker/index.ts`                            | Serves exported assets and proxies bounded OpenAlex works searches.                          |

---

## Quick Start

### 1. Web Application

Prerequisites: Node.js 20+ and pnpm (or npm).

```sh
# Install workspace dependencies
pnpm install

# Start the Next.js development server
pnpm dev
```

Open [http://localhost:4173](http://localhost:4173) in your browser. The charts use the bundled synthetic fixture (`datasets/fixtures/atlas.json`). The Live OpenAlex view requires the Worker proxy, so run `pnpm preview` to try it locally.

The **Live OpenAlex** view uses the Worker proxy when deployed. In local Next.js development, `/api/openalex/works` is not served by Next.js, so live search is available after running the Worker locally or deploying it. Atlas charts continue to use the clearly labeled synthetic fixture.

To create the static export and serve it without the Worker proxy:

```sh
pnpm build
pnpm --filter @research-frontier-atlas/web start
```

### Cloudflare Workers deployment

The web app is exported as static files to `apps/web/out`; the Worker serves those assets, handles `/api/openalex/works`, and streams validated atlas artifacts from R2. No D1 database, Axum service, or Postgres instance is needed for this deployment.

Connect this repository from **Cloudflare Dashboard → Workers & Pages → Create → Connect to Git**. Set the project name to match `name` in `wrangler.jsonc` (`research-pulse` for a repository with that name), then configure:

| Setting           | Value                                  |
| ----------------- | -------------------------------------- |
| Root directory    | `.`                                    |
| Build command     | `pnpm cf:build`                        |
| Deploy command    | `pnpm cf:deploy`                       |
| Production branch | `main` (or the branch you deploy from) |

Workers Builds uses the repository's `pnpm-lock.yaml` and `packageManager` field to install dependencies, exports the Next.js site, then runs Wrangler to publish the Worker and `apps/web/out` assets. If the setup flow asks you for an install command, use `pnpm install --frozen-lockfile`. Pull-request preview builds can be enabled in the Cloudflare Git connection settings. For local use, `pnpm preview` builds and starts Wrangler's local Worker; `pnpm deploy` builds and deploys from an authenticated terminal.

Create the configured R2 bucket before deploying (`pnpm exec wrangler r2 bucket create research-pulse-releases`). Set a high-entropy `RELEASE_ADMIN_TOKEN` Worker secret with `pnpm exec wrangler secret put RELEASE_ADMIN_TOKEN`. The secret authorizes only active-release promotion and rollback. R2 object delivery is read-only to public requests.

For local Worker preview, put `RELEASE_ADMIN_TOKEN=<local-token>` in the ignored `.dev.vars` file. Set `ATLAS_RELEASE_ADMIN_TOKEN=<local-token>` in the shell running the publication command. Keep both files and environment values out of commits and build-time public variables.

Before using live search, add a Worker secret named `OPENALEX_API_KEY` under the Worker's **Settings → Variables and Secrets** in Cloudflare. The Worker reads it only on the server and sends it to OpenAlex as the `api_key` query parameter; it is not included in browser code or returned responses. The secret is optional for local development, where the route can still use OpenAlex keyless access.

The Wrangler configuration includes a per-IP search limit and request caching. Its numeric rate-limit namespace ID is not a secret; change it only if that ID is already used in the target account. The rate limit is approximate and local to each Cloudflare location. Static asset requests are free and unlimited; Worker-invoking requests (the `/api/*` calls) share the Workers Free allowance of 100,000 requests per day. This is intended for a low-traffic preview, not an uncapped public API. The demo asks OpenAlex for at most 25 results on the first page. OpenAlex may still return a rate-limit or service error; the UI then leaves the bundled synthetic atlas available.

#### Research release delivery

The **edge-only mode** serves the static interface, synthetic fixture, and bounded live search. It does not acquire data or run scientific analysis. The R2 bucket can remain empty.

To populate Wrangler's local R2 emulator for preview, pass `--r2-mode local` to `release:publish`. Remote publication defaults to `--r2-mode remote`.

The **full research mode** keeps acquisition, analytics, and validation in local tooling or CI. After generating and validating an atlas release, publish its immutable content-addressed objects:

```sh
pnpm release:publish -- --release datasets/releases/openalex-atlas.json
```

Then promote it as the initial active release (`none`) or compare-and-swap from the currently active release ID:

```sh
ATLAS_WORKER_URL=https://research-pulse.example.workers.dev \
ATLAS_RELEASE_ADMIN_TOKEN="$RELEASE_ADMIN_TOKEN" \
pnpm release:publish -- --action promote --release datasets/releases/openalex-atlas.json \
  --expected-current none
```

For later releases, replace `none` with both the `release_id` and `sha256` returned by `GET /api/releases/current`, using `--expected-current` and `--expected-current-sha256`. To roll back the latest promotion, pass those same active values to `pnpm release:publish -- --action rollback`. The current pointer records the previous release; rollback revalidates its stored manifest and leaves every immutable artifact in place. If two operators promote concurrently, the one with stale expected values receives `409` and must reload the pointer.

The Worker exposes `GET /api/releases/current`, `GET /api/releases/{release_id}/{sha256}/manifest.json`, and `GET /api/releases/{release_id}/{sha256}/atlas.json`. Immutable artifact URLs are cacheable; the current pointer is not. Promotion and rollback are authenticated `POST` routes. Publishing reads the release locally, validates its manifest, uploads through Wrangler, downloads it again, and verifies its SHA-256 before it can be promoted. The Worker checks manifest identity and size and atomically updates only the small current pointer; it never parses or computes on the scientific release body. The web workspace defaults to its bundled fixture and lets users select the currently promoted release.

Research collections are stored only in the current browser (up to 20 collections, 50 saved views each, and 2 MiB total). Dataset JSON/CSV and visualization SVG exports are limited to 10 MiB and 50,000 records. Exports include source attribution, release ID, units, normalization notes, and scope notices. Redistribution is enabled only for the synthetic fixture and documented OpenAlex CC0 metadata; releases without recognized redistribution terms cannot be exported.

### 2. REST API

The API can serve a local release JSON file, or immutable releases stored in PostgreSQL. The JSON mode needs only Python 3:

```sh
# Serve the included fixture on http://127.0.0.1:8000
python3 apps/api/server.py
```

To serve a custom generated release:

```sh
ATLAS_RELEASE_PATH=datasets/releases/openalex-atlas.json python3 apps/api/server.py
```

For PostgreSQL-backed serving, install the API adapter, set `ATLAS_DATABASE_URL`, and import validated releases. Each release ID is immutable; importing different content under an existing ID is rejected.

```sh
python3 -m pip install -r requirements-api.txt
export ATLAS_DATABASE_URL='postgresql://atlas:password@localhost:5432/atlas'
python3 apps/api/import_release.py datasets/releases/openalex-atlas.json
python3 apps/api/server.py
```

The importer creates the table on first use. PostgreSQL requests have a three-second statement timeout. Set `ATLAS_API_PORT` to change the listen port.

Test the API:

```sh
# Service health and active release ID
curl -s http://127.0.0.1:8000/api/v1/health

# Top frontier topics ranked by growth
curl -s "http://127.0.0.1:8000/api/v1/frontiers?limit=5"

# Search topics by keyword
curl -s "http://127.0.0.1:8000/api/v1/topics?q=quantum"

# Select a stored immutable release
curl -s "http://127.0.0.1:8000/api/v1/releases/openalex-2026-12/topics?limit=20"

# Compare releases or export a bounded collection (maximum 5,000 records)
curl -s -X POST http://127.0.0.1:8000/api/v1/compare -H 'Content-Type: application/json' \
  -d '{"base_release_id":"release-a","target_release_id":"release-b"}'
curl -s -X POST http://127.0.0.1:8000/api/v1/export -H 'Content-Type: application/json' \
  -d '{"base_release_id":"release-a","collection":"topics"}'
```

The OpenAPI document is [apps/api/openapi.json](apps/api/openapi.json). Generated web contracts are checked with `python3 apps/api/generate_typescript.py --check` and can be refreshed by running the script without `--check`.

### 3. Build a Custom Release from OpenAlex

You can acquire real publication data and compile a verified atlas release in three commands:

```sh
mkdir -p datasets/releases

# 1. Acquire a first-page-sized OpenAlex set (100 records by default)
python3 pipelines/ingestion/openalex.py --limit 100 --output datasets/releases/openalex-sample.json

# 2. Build the analytical atlas release and cryptographic manifest
python3 pipelines/analytics/build_atlas_release.py \
  --input datasets/releases/openalex-sample.json \
  --output datasets/releases/openalex-atlas.json

# 3. Check release invariants and the sidecar manifest digest
python3 pipelines/validation/validate_release.py datasets/releases/openalex-atlas.json
```

For optional title-and-abstract similarity retrieval, install the embedding dependencies and build a resumable SPECTER2 HNSW index:

```sh
python3 -m pip install -r requirements-embeddings.txt
python3 -m pipelines.analytics.embed_papers \
  --input datasets/releases/openalex-sample.json \
  --output-dir datasets/releases/openalex-specter2 \
  --batch-size 16 --checkpoint-every 256 --device cpu
python3 -m pipelines.analytics.query_embeddings \
  --index-dir datasets/releases/openalex-specter2 \
  --paper-id https://openalex.org/W123 --top-k 10
```

_Note: Generated releases in `datasets/releases/` are git-ignored so source-derived snapshots do not get committed with the code. They can be regenerated from the acquisition pipeline._

Other sources use the same bounded JSON release envelope and a SHA-256 sidecar. Install the Zstandard reader dependency before reading a peS2o shard:

```sh
python3 -m pip install -r requirements-ingestion.txt
export SEMANTIC_SCHOLAR_API_KEY  # optional; omit for keyless access
python3 pipelines/ingestion/semantic_scholar.py \
  --query 'climate science' --limit 100 --output datasets/releases/semantic-climate.json
python3 pipelines/ingestion/pes2o_v3.py \
  --input datasets/source/train-0000-of-0136.zst --revision COMMIT_SHA \
  --limit 100 --output datasets/releases/pes2o-sample.json
```

The peS2o command reads a local shard and retains only paper identifiers and dated source metadata, not the shard's full text. Semantic Scholar's API does not provide an immutable dataset revision; releases record the API version and retrieval timestamp instead. Review the [source licensing and acquisition boundaries](docs/data-sources.md) before publishing or redistributing any source-derived release.

---

## REST API Reference

The local API loads the configured release JSON for each request, or reads immutable release documents from PostgreSQL when `ATLAS_DATABASE_URL` is set. Release-scoped routes use `/api/v1/releases/{release_id}/...`; legacy paths select the latest stored release or the configured JSON release. List endpoints use a base64-encoded numeric offset cursor; `limit` is 1–100. Search is a case-insensitive substring match over topic names and work titles. Graph neighborhoods cap depth at 3 and 500 edges; exports cap records at 5,000.

| Method | Endpoint                      | Query Parameters                        | Description                                                            |
| ------ | ----------------------------- | --------------------------------------- | ---------------------------------------------------------------------- |
| `GET`  | `/api/v1/health`              | —                                       | Service status, name, and active `release_id`.                         |
| `GET`  | `/api/v1/releases` or `/api/v1/releases/current` | —                    | Metadata for the single configured release.                            |
| `GET`  | `/api/v1/datasets`             | —                                       | One-item description of the configured release.                       |
| `GET`  | `/api/v1/atlas/manifest`      | —                                       | Release metadata, schema version, year range, and coverage statistics. |
| `GET`  | `/api/v1/topics`              | `q`, `field`, `limit` (1–100), `cursor` | Bounded topic listing sorted by volume with cursor pagination.         |
| `GET`  | `/api/v1/frontiers`           | `limit` (1–100), `cursor`               | Topics sorted by endpoint change in release-relative share.            |
| `GET`  | `/api/v1/search`              | `q`, `limit`, `cursor`                  | Cross-entity search over topics and indexed works.                     |
| `GET`  | `/api/v1/topics/{id}`         | —                                       | Single topic metadata, coordinates, and summary stats.                 |
| `GET`  | `/api/v1/topics/{id}/history` | —                                       | Annual publication volume and release-relative shares.                 |
| `GET`  | `/api/v1/topics/{id}/papers`  | `limit`, `cursor`                       | Works assigned to the specified topic.                                 |
| `GET`  | `/api/v1/papers/{id}`         | —                                       | Work details, authors, DOI, and referenced works.                      |
| `GET`  | `/api/v1/papers/{id}/references` | `limit`, `cursor`                     | Page through the work's referenced IDs.                                |
| `GET`  | `/api/v1/papers/{id}/citations` | `limit`, `cursor`                      | Citing works present in this same release only.                        |
| `GET`  | `/api/v1/papers/{id}/neighborhood` | `limit`, `cursor`                    | Observed incoming and outgoing citation edges for one in-release work. |
| `GET`  | `/api/v1/citations/coverage`    | —                                       | Reference-list, in-release edge, outside-release, and window eligibility coverage. |
| `GET`  | `/api/v1/citations/edges`       | `limit`, `cursor`                       | Deduplicated direct reference edges wholly within the release.         |
| `GET`  | `/api/v1/citations/flows`       | `limit`, `cursor`                       | Observed reference edges grouped by source and target field.            |
| `GET`  | `/api/v1/citations/attention-gap` | `limit`, `cursor`                     | Topic-year publication and observed citation activity with adjacent-year growth and gap. |
| `GET`  | `/api/v1/graphs/neighborhood` | `id`, `depth` (1–3), `limit` (1–500) | Bounded citation graph neighborhood for a paper. |
| `POST` | `/api/v1/compare` | JSON `base_release_id`, `target_release_id` | Per-topic publication count changes between two stored releases. |
| `POST` | `/api/v1/export` | JSON `base_release_id`, `collection` (`topics`, `works`, `concepts`) | Bounded JSON export of a stored release collection. |
| `GET`  | `/api/v1/coverage`            | —                                       | Corpus coverage metrics and unassigned record counts.                  |
| `GET`  | `/api/v1/quality`             | —                                       | Duplicate counts, conflict metrics, and year coverage percentages.     |

---

## Methodology & Safeguards

Detailed methodological and analytical documentation is provided in [`docs/`](docs/):

- **[Research Measures](docs/methodology.md):** Implemented share and endpoint-growth formulas, identity and citation behavior, and statistical limits.
- **[Data Sources, Corpus & Licensing](docs/data-sources.md):** Source scope, provenance, identifiers, licensing, and coverage limits.
- **[System Architecture](docs/architecture.md):** Current local and Cloudflare paths, implemented interface, and optional services.
- **[Operations & Troubleshooting](docs/operations.md):** Artifact formats, performance characteristics, deployment modes, checks, and common failures.

---

## Verification & Testing

The current CI workflow runs the checks below, including scientific and API unit tests plus browser interaction and visual checks across workspace views, themes, releases, and a mobile viewport.

```sh
# Run all Python unit and integration tests
python3 -m unittest discover -s tests -v

# Run TypeScript typecheck
pnpm typecheck

# Run ESLint validation
pnpm lint

# Build the static web export
pnpm build

# Install the browser once, then run generated-release and visual checks
pnpm --filter @research-frontier-atlas/web exec playwright install chromium
pnpm --filter @research-frontier-atlas/web e2e

# Compile the Python modules
python3 -m py_compile pipelines/ingestion/openalex.py pipelines/ingestion/resolve_publications.py pipelines/ingestion/release_io.py pipelines/ingestion/semantic_scholar.py pipelines/ingestion/pes2o_v3.py pipelines/analytics/publication_share.py pipelines/analytics/trend_metrics.py pipelines/analytics/concept_adoption.py pipelines/analytics/citation_intelligence.py pipelines/analytics/embed_papers.py pipelines/analytics/query_embeddings.py pipelines/analytics/build_atlas_release.py pipelines/deployment/publish_release.py pipelines/validation/validate_release.py apps/api/query.py apps/api/server.py
pnpm exec wrangler types --check worker-env.d.ts
pnpm --filter @research-frontier-atlas/web exec tsc --ignoreConfig --noEmit --target ES2022 --lib DOM,ES2022 --moduleResolution bundler --module esnext --skipLibCheck --strict ../../worker/index.ts ../../worker-env.d.ts
pnpm exec wrangler deploy --dry-run

# Check release invariants and the bundled fixture manifest, if present
python3 pipelines/validation/validate_release.py datasets/fixtures/atlas.json

# Check schema files are valid JSON (not full JSON Schema validation)
python3 -m json.tool datasets/schemas/atlas-release.schema.json >/dev/null
python3 -m json.tool datasets/schemas/openalex-source-release.schema.json >/dev/null
python3 -m json.tool datasets/schemas/research-source-release.schema.json >/dev/null
```

These checks mirror [the CI workflow](.github/workflows/ci.yml). `validate_release.py` runs its own Python invariant checks; it does not execute the JSON Schema files.

---

## License & Custom Work

[![Hire me](https://img.shields.io/badge/Open%20to%20work-work%40withrana.com-brightgreen)](mailto:work@withrana.com) [![LinkedIn](https://img.shields.io/badge/LinkedIn-workwithrana-0A66C2?style=flat&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/workwithrana)
[![Upwork](https://img.shields.io/badge/Upwork-Hire%20Me-14A800?style=flat&logo=upwork&logoColor=white)](https://www.upwork.com/freelancers/~01bbcf6edb91a8df5f)
[![Contra](https://img.shields.io/badge/Contra-Hire%20Me-000000?style=flat)](https://contra.com/ranajahanzaib/)

**License:** MIT, see [LICENSE](LICENSE). Free for personal, academic, and commercial use. Data from external sources remain subject to their own terms.

**Author:** Rana Jahanzaib

**Need this built for your stack?** Email me what you're working on: work@withrana.com
