# Research Frontier Atlas

An exploratory research intelligence interface and bounded data pipeline for examining scientific publication topics, trajectories, and cross-field momentum over time—built with transparent data provenance, release integrity checks, and methodological safeguards.

![Research Frontier Atlas Workspace](docs/screenshots/overview.png)

---

## Overview

Modern bibliometrics and scientific literature analysis often obscure critical boundaries: bounded search results are mistaken for global denominators, transient API samples are assumed to represent global trends, and semantic embeddings flatten domain-specific nuances.

**Research Frontier Atlas** is designed from first principles around data provenance, reproducibility, and transparent boundaries:

- **Bounded, Reproducible Ingestion:** Retrieves bounded record sets from the OpenAlex Works API, recording exact query boundaries, timestamps, and SHA-256 sidecar manifests.
- **Deterministic Analytics Engine:** Aggregates primary topic trajectories, computes release-relative publication shares and momentum metrics, and flags coverage gaps and duplicate conflicts rather than silently coercing them.
- **Interactive Cartographic Workspace:** A modern dark-mode exploratory interface powered by Next.js, React, deck.gl, D3, Apache ECharts, and TanStack Table.
- **Local Read-Only JSON API:** A reference microservice providing cursor-paginated endpoints for topics, papers, frontiers, and coverage metadata.

---

## Visual Showcase

### Primary Topic Landscape

The core workspace features a 2D Cartesian topic map rendered with deck.gl. Research topics are arranged in deterministic field bands across four quadrants (_Computing & Methods_, _Physical Sciences_, _Life Sciences_, and _Society & Systems_), with node size proportional to total publication volume and colored by discipline.

![Atlas Map Overview](docs/screenshots/overview.png)

---

### Topic Deep-Dive Profile

Selecting any topic opens a comprehensive profile panel highlighting paper volume, release-relative share, multi-year growth momentum, first indexed year, and an interactive annual publication trajectory bar chart.

![Topic Profile](docs/screenshots/topic-profile.png)

---

### Longitudinal Volume Trends

A multi-series longitudinal timeline built with D3 illustrates annual publication volumes across indexed topics from 2018 through 2025, enabling quick comparative trajectory analysis.

![Topic Trends](docs/screenshots/topic-trends.png)

---

### Corpus Field Composition

An interactive ECharts donut breakdown displays total indexed papers across disciplines (Computer Science, Biology, Medicine, Physics, Chemistry, Earth Sciences, and Social Sciences).

![Field Mix](docs/screenshots/field-mix.png)

---

### Growth Signals & Momentum

Ranks fastest-growing research areas by their annualized relative growth rate within the release boundary, highlighting emerging frontiers such as language models, protein design, and quantum computing.

![Growth Signals](docs/screenshots/growth-signals.png)

---

### Topic Table Browser

A high-performance tabular view built with TanStack Table featuring sortable headers, volume formatting, growth rate badges, and interactive row selection directly connected to the topic profile inspector.

![Topic Browser](docs/screenshots/topic-browser.png)

---

### Real-Time Keyword & Field Filtering

Instantaneous client-side filtering by topic title, field, or taxonomy keyword, updating the spatial map, active topic counts, and summary statistics in real time.

![Search and Filter](docs/screenshots/search-filter.png)

---

### Verified Local REST API & CLI Pipeline

A validated release can be served locally via a lightweight Python REST API with cursor-based pagination and queried via standard HTTP clients or terminal scripts.

![CLI and REST API Demonstration](docs/screenshots/api-terminal.png)

---

## Architecture & Data Flow

```text
OpenAlex Works API
        │
        ▼ Bounded cursor retrieval (100–10,000 records)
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
| **Release Analytics**  | `pipelines/analytics/build_atlas_release.py` | Topic aggregation, release-relative shares, and quality/coverage scoring.                    |
| **Release Validation** | `pipelines/validation/validate_release.py`   | JSON Schema invariant verification and cryptographic checksum validation.                    |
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

Open [http://localhost:4173](http://localhost:4173) in your browser. The application includes a bundled synthetic fixture (`datasets/fixtures/atlas.json`) for immediate evaluation.

The **Live OpenAlex** view uses the Worker proxy when deployed. In local Next.js development, `/api/openalex/works` is not served by Next.js, so live search is available after running the Worker locally or deploying it. Atlas charts continue to use the clearly labeled synthetic fixture.

To build and run the optimized production bundle:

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

# 1. Acquire bounded OpenAlex works (capped at 100 records by default)
python3 pipelines/ingestion/openalex.py --limit 100 --output datasets/releases/openalex-sample.json

# 2. Build the analytical atlas release and cryptographic manifest
python3 pipelines/analytics/build_atlas_release.py \
  --input datasets/releases/openalex-sample.json \
  --output datasets/releases/openalex-atlas.json

# 3. Validate the release against the official JSON schema and manifest digest
python3 pipelines/validation/validate_release.py datasets/releases/openalex-atlas.json
```

_Note: Generated releases in `datasets/releases/` are gitignored to comply with upstream data terms._

---

## REST API Reference

The local API serves read-only JSON responses with standard HTTP status codes and base64 cursor pagination:

| Method | Endpoint                      | Query Parameters                        | Description                                                            |
| ------ | ----------------------------- | --------------------------------------- | ---------------------------------------------------------------------- |
| `GET`  | `/api/v1/health`              | —                                       | Service status, name, and active `release_id`.                         |
| `GET`  | `/api/v1/atlas/manifest`      | —                                       | Release metadata, schema version, year range, and coverage statistics. |
| `GET`  | `/api/v1/topics`              | `q`, `field`, `limit` (1–100), `cursor` | Bounded topic listing sorted by volume with cursor pagination.         |
| `GET`  | `/api/v1/frontiers`           | `limit` (1–100), `cursor`               | Topics ranked by multi-year momentum and relative growth.              |
| `GET`  | `/api/v1/search`              | `q`, `limit`, `cursor`                  | Cross-entity search over topics and indexed works.                     |
| `GET`  | `/api/v1/topics/{id}`         | —                                       | Single topic metadata, coordinates, and summary stats.                 |
| `GET`  | `/api/v1/topics/{id}/history` | —                                       | Annual publication volume and release-relative shares.                 |
| `GET`  | `/api/v1/topics/{id}/papers`  | `limit`, `cursor`                       | Works assigned to the specified topic.                                 |
| `GET`  | `/api/v1/papers/{id}`         | —                                       | Work details, authors, DOI, and referenced works.                      |
| `GET`  | `/api/v1/coverage`            | —                                       | Corpus coverage metrics and unassigned record counts.                  |
| `GET`  | `/api/v1/quality`             | —                                       | Duplicate counts, conflict metrics, and year coverage percentages.     |

---

## Methodology & Safeguards

Detailed methodological and analytical documentation is provided in [`docs/`](docs/):

- **[Analytical Methodology](docs/methodology.md):** Formal definitions of publication shares, relative growth calculation, missing denominator handling, and deterministic display coordinates.
- **[Data Sources & Release Meaning](docs/data-sources.md):** OpenAlex API retrieval scope, coverage caveats, and why API subsets must not be treated as global denominators.
- **[System Architecture](docs/architecture.md):** Complete component specifications, boundary definitions, and worker concurrency design.

---

## Verification & Testing

The repository includes a comprehensive test suite across Python pipelines and the TypeScript frontend:

```sh
# Run all Python unit and integration tests (20 tests)
python3 -m unittest discover -s tests -v

# Run TypeScript typecheck
pnpm typecheck

# Run ESLint validation
pnpm lint

# Validate release schema against the bundled fixture
python3 pipelines/validation/validate_release.py datasets/fixtures/atlas.json
```

---

## License & Custom Work

[![Hire me](https://img.shields.io/badge/Open%20to%20work-work%40withrana.com-brightgreen)](mailto:work@withrana.com) [![LinkedIn](https://img.shields.io/badge/LinkedIn-workwithrana-0A66C2?style=flat&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/workwithrana)
[![Upwork](https://img.shields.io/badge/Upwork-Hire%20Me-14A800?style=flat&logo=upwork&logoColor=white)](https://www.upwork.com/freelancers/~01bbcf6edb91a8df5f)
[![Contra](https://img.shields.io/badge/Contra-Hire%20Me-000000?style=flat)](https://contra.com/ranajahanzaib/)

**License:** MIT, see [LICENSE](LICENSE). Free for personal, academic, and commercial use. Data from external sources remain subject to their own terms.

**Author:** Rana Jahanzaib

**Need this built for your stack?** Email me what you're working on: work@withrana.com
