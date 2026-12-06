# System architecture

Research Frontier Atlas has a local research pipeline and a Cloudflare demo path. The demo exports the Next.js interface as static assets and uses a small Worker only for bounded, same-origin OpenAlex search requests. The local acquisition pipeline and Python read-only API remain separate and optional.

```text
OpenAlex Works API
        │ bounded cursor retrieval
        ▼
normalized source release + provenance manifest
        │
        ▼
atlas release builder ──► release JSON + integrity manifest
        │                           │
        ▼                           ▼
local read-only API          static web assets on Workers
                              │
                              └── Worker proxy → OpenAlex Works API
```

## Components

- `pipelines/ingestion/openalex.py` retrieves a caller-limited number of records, preserves source records and provenance, and writes a checksum manifest.
- `pipelines/analytics/build_atlas_release.py` creates topic counts, release-relative shares, coverage metadata, and a navigable taxonomy layout.
- `pipelines/validation/validate_release.py` checks release invariants and verifies an adjacent manifest when present.
- `apps/api` serves a local release through read-only JSON endpoints with bounded pagination.
- `apps/web` is a statically exported Next.js/React application. The atlas charts load the bundled synthetic fixture; a separate Live OpenAlex view uses TanStack Query to call `/api/openalex/works`.
- `worker/index.ts` serves `apps/web/out` through the `ASSETS` binding and proxies a validated, length-bounded search query to the fixed OpenAlex Works endpoint. It caps results at 25, selects only displayed fields, limits request frequency, caches responses, and returns a usable error when OpenAlex is unavailable.
- `wrangler.jsonc` configures the Worker asset binding, `/api/*` routing, rate limit binding, and observability. No database or API secret is required for the demo deployment.

The browser provides a topic map, publication timeline, field mix, growth ranking, and topic table. Citation network and field-flow views are not yet implemented. The checked-in fixture contains no works or observed citation links.

## Data boundaries

Acquisition is explicit and capped at 10,000 records per invocation. Release generation and validation operate locally. The API listens on the loopback interface by default and reads one configured release. The browser does not upload a selected release.

The checked-in fixture is synthetic. A generated release contains only the records returned by its acquisition; it is not a probability sample or a complete global corpus. Live OpenAlex search returns only a bounded first page and is not used to calculate the atlas charts, so it must not be treated as a representative sample or a global denominator. Topic coordinates use field bands and alphabetical ordering and do not encode semantic similarity. The system does not currently generate embeddings, resolve identities across sources, normalize citations, or claim a semantic or 3D embedding space.
