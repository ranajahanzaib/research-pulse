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
- **Exploration workspace:** Shows a synthetic fixture through a topic map, charts, table, and topic detail panel, plus a separate live OpenAlex works search. Only the search results are live; the atlas charts remain illustrative fixture data.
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
| **Release Analytics**  | `pipelines/analytics/build_atlas_release.py` | Conservative identity resolution, complete-year topic shares, normalized trends, holdout diagnostics, and quality/coverage scoring. |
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

The web app is exported as static files to `apps/web/out`; the Worker serves those assets and handles `/api/openalex/works`. No D1 database, Axum service, or Postgres instance is needed for this demo.

Connect this repository from **Cloudflare Dashboard → Workers & Pages → Create → Connect to Git**. Set the project name to match `name` in `wrangler.jsonc` (`research-pulse` for a repository with that name), then configure:

| Setting           | Value                                  |
| ----------------- | -------------------------------------- |
| Root directory    | `.`                                    |
| Build command     | `pnpm cf:build`                        |
| Deploy command    | `pnpm cf:deploy`                       |
| Production branch | `main` (or the branch you deploy from) |

Workers Builds uses the repository's `pnpm-lock.yaml` and `packageManager` field to install dependencies, exports the Next.js site, then runs Wrangler to publish the Worker and `apps/web/out` assets. If the setup flow asks you for an install command, use `pnpm install --frozen-lockfile`. Pull-request preview builds can be enabled in the Cloudflare Git connection settings. For local use, `pnpm preview` builds and starts Wrangler's local Worker; `pnpm deploy` builds and deploys from an authenticated terminal.

Before using live search, add a Worker secret named `OPENALEX_API_KEY` under the Worker's **Settings → Variables and Secrets** in Cloudflare. The Worker reads it only on the server and sends it to OpenAlex as the `api_key` query parameter; it is not included in browser code or returned responses. The secret is optional for local development, where the route can still use OpenAlex keyless access.

The Wrangler configuration includes a per-IP search limit and request caching. Its numeric rate-limit namespace ID is not a secret; change it only if that ID is already used in the target account. The rate limit is approximate and local to each Cloudflare location. Static asset requests are free and unlimited; Worker-invoking requests (the `/api/*` calls) share the Workers Free allowance of 100,000 requests per day. This is intended for a low-traffic preview, not an uncapped public API. The demo asks OpenAlex for at most 25 results on the first page. OpenAlex may still return a rate-limit or service error; the UI then leaves the bundled synthetic atlas available.

### 2. Local REST API

Start the standalone read-only JSON API using Python 3 (no external dependencies required):

```sh
# Serve the included fixture on http://127.0.0.1:8000
python3 apps/api/server.py
```

To serve a custom generated release:

```sh
ATLAS_RELEASE_PATH=datasets/releases/openalex-atlas.json python3 apps/api/server.py
```

Test the API:

```sh
# Service health and active release ID
curl -s http://127.0.0.1:8000/api/v1/health

# Top frontier topics ranked by growth
curl -s "http://127.0.0.1:8000/api/v1/frontiers?limit=5"

# Search topics by keyword
curl -s "http://127.0.0.1:8000/api/v1/topics?q=quantum"
```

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

_Note: Generated releases in `datasets/releases/` are git-ignored so source-derived snapshots do not get committed with the code. They can be regenerated from the acquisition pipeline._

---

## REST API Reference

The local API loads the configured release JSON for each request and serves read-only responses. List endpoints use a base64-encoded numeric offset cursor (not a database cursor); `limit` is 1–100. Search is a case-insensitive substring match over topic names and work titles.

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

The current CI workflow runs the checks below. The Python suite contains 20 unit tests; the frontend has typecheck, lint, and production-build checks but no browser end-to-end, visual, or automated accessibility suite.

```sh
# Run all Python unit and integration tests (20 tests)
python3 -m unittest discover -s tests -v

# Run TypeScript typecheck
pnpm typecheck

# Run ESLint validation
pnpm lint

# Build the static web export
pnpm build

# Compile the Python modules
python3 -m py_compile pipelines/ingestion/openalex.py pipelines/ingestion/resolve_publications.py pipelines/analytics/publication_share.py pipelines/analytics/trend_metrics.py pipelines/analytics/build_atlas_release.py pipelines/validation/validate_release.py apps/api/query.py apps/api/server.py

# Check release invariants and the bundled fixture manifest, if present
python3 pipelines/validation/validate_release.py datasets/fixtures/atlas.json

# Check schema files are valid JSON (not full JSON Schema validation)
python3 -m json.tool datasets/schemas/atlas-release.schema.json >/dev/null
python3 -m json.tool datasets/schemas/openalex-source-release.schema.json >/dev/null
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
