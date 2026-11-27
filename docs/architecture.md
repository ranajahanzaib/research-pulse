# System architecture

Research Frontier Atlas has four parts: bounded source acquisition, deterministic release processing, a local read-only API, and a browser interface. The pipeline can be used without running the API; the browser can load a JSON release directly.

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
local read-only API          browser interface
```

## Components

- `pipelines/ingestion/openalex.py` retrieves a caller-limited number of records, preserves source records and provenance, and writes a checksum manifest.
- `pipelines/analytics/build_atlas_release.py` creates topic counts, release-relative shares, coverage metadata, and a navigable taxonomy layout.
- `pipelines/validation/validate_release.py` checks release invariants and verifies an adjacent manifest when present.
- `apps/api` serves a local release through read-only JSON endpoints with bounded pagination.
- `apps/web` is a Next.js/React application. TanStack Query loads a bundled release, Zod validates its shape, Zustand keeps exploration state, and a Web Worker prepares chart aggregates. deck.gl renders topic positions; D3 and ECharts render charts; TanStack Table presents topics.

The browser provides a topic map, publication timeline, field mix, growth ranking, and topic table. Citation network and field-flow views are not yet implemented. The checked-in fixture contains no works or observed citation links.

## Data boundaries

Acquisition is explicit and capped at 10,000 records per invocation. Release generation and validation operate locally. The API listens on the loopback interface by default and reads one configured release. The browser does not upload a selected release.

The checked-in fixture is synthetic. A generated release contains only the records returned by its acquisition; it is not a probability sample or a complete global corpus. Topic coordinates use field bands and alphabetical ordering and do not encode semantic similarity. The system does not currently generate embeddings, resolve identities across sources, normalize citations, or publish releases to a hosted service. As a result, the interface does not claim to provide a semantic or 3D embedding space.
