# Release formats, deployment, and troubleshooting

## Generated artifacts

The acquisition command writes a compact UTF-8 JSON source release and a sidecar manifest:

```text
openalex-sample.json
openalex-sample.json.manifest.json
```

The source release contains a `release_id`, source/corpus description, retrieval time, requested and returned counts, the API population-count context, `synthetic`, and a `works` array. Each normalized work retains its source ID and source record, normalized DOI, selected bibliographic fields, topic and field labels, authorship metadata, reference IDs, citation count, and provenance. The sidecar records release ID, filename, byte count, SHA-256, record count, corpus description, and retrieval time.

The builder writes an atlas release and a corresponding sidecar using the same naming convention. The release has schema version `1.0.0`, source and corpus descriptions, a synthetic flag, position method, generated/retrieved times, year range, topics, works, coverage, quality, and a limitation notice. Topic objects include an ID, name, field, display color, work count, release share, growth, layout coordinates, and yearly history. The atlas manifest records the release ID, schema version, path, byte count, SHA-256, work count, synthetic flag, corpus, and generation time. The field definitions are documented by the JSON files in `datasets/schemas/`.

Generated releases are written to `datasets/releases/`, which is git-ignored. The builder refuses to overwrite either an existing release or its manifest; choose a new output path for each run. `validate_release.py` checks required values, IDs, ranges, ordering, coverage consistency, work records, and an adjacent manifest when present. It is an invariant checker, not a JSON Schema engine. CI verifies schema JSON syntax separately.

## Local research workflow

Install workspace dependencies with `pnpm install`, then acquire, build, and validate an OpenAlex release:

```sh
mkdir -p datasets/releases
python3 pipelines/ingestion/openalex.py --limit 100 --output datasets/releases/openalex-sample.json
python3 pipelines/analytics/build_atlas_release.py \
  --input datasets/releases/openalex-sample.json \
  --output datasets/releases/openalex-atlas.json
python3 pipelines/validation/validate_release.py datasets/releases/openalex-atlas.json
```

The included CLI defaults to 100 records, which fit in one OpenAlex API page. It has no API-key option and should not be used for a multi-page acquisition against current cursor authentication rules. Keep the limit within one page until authenticated cursor support is available. For an interrupted run, rerun the same command: the CLI resumes from the atomic `<output>.checkpoint.json` file. Use `--checkpoint PATH` to choose another checkpoint location. Checkpoints are bound to the requested limit and preserve the accumulated normalized records and next cursor; invalid or incompatible checkpoint files fail before a request is made. Successful completion removes the checkpoint.

### Optional SPECTER2 similarity index

This separate pipeline downloads pinned public model weights on first use. Install its optional requirements and pass a normalized source release, which retains title and abstract inputs:

```sh
python3 -m pip install -r requirements-embeddings.txt
python3 -m pipelines.analytics.embed_papers \
  --input datasets/releases/openalex-sample.json \
  --output-dir datasets/releases/openalex-specter2 \
  --batch-size 16 --checkpoint-every 256 --device cpu
python3 -m pipelines.analytics.query_embeddings \
  --index-dir datasets/releases/openalex-specter2 --paper-id https://openalex.org/W123 --top-k 10
```

The encoder uses pinned base and proximity-adapter revisions, a maximum of 10,000 works, a maximum batch size of 64, and a maximum sequence length of 512. A checkpoint is bound to the source-file SHA-256, release ID, model revisions, device, software versions, and title/abstract hashes. Rerunning with matching inputs resumes completed records; incompatible checkpoints fail. The output includes `embeddings.jsonl`, `papers.hnsw`, `topics.hnsw`, label maps, and `manifest.json`. Quality checks verify finite, unit-length vectors and self-retrieval from both indexes. Model inference is optional and is not part of the standard build or CI.

Discover communities from the matching atlas and embedding artifacts. For later releases, pass the previous run's communities artifact to calculate lineage:

```sh
python3 -m pipelines.analytics.discover_communities \
  --atlas datasets/releases/openalex-atlas.json \
  --index-dir datasets/releases/openalex-specter2 \
  --output datasets/releases/openalex-communities.json

python3 -m pipelines.analytics.discover_communities \
  --atlas datasets/releases/openalex-atlas-next.json \
  --index-dir datasets/releases/openalex-specter2-next \
  --previous-communities datasets/releases/openalex-communities.json \
  --output datasets/releases/openalex-communities-next.json
```

The command verifies matching release IDs and the vector artifact digest, then writes a separate `communities.json`-style artifact. Defaults use 12 approximate neighbors, a 0.68 cosine threshold, 0.72 citation-edge weight, and a 100-work cluster-size cap. CLI flags can change these parameters; the selected values and lineage threshold are recorded in the artifact. Taxonomy topic labels are included as member metadata but are not changed.

### Additional source adapters

Install the Python dependency used to read Zstandard shards:

```sh
python3 -m pip install -r requirements-ingestion.txt
```

Semantic Scholar uses a query-scoped bulk API search and resumes with its continuation token. A key is optional and should be supplied through the environment:

```sh
export SEMANTIC_SCHOLAR_API_KEY  # optional; omit for keyless access
python3 pipelines/ingestion/semantic_scholar.py \
  --query 'climate science' --limit 100 --output datasets/releases/semantic-climate.json
```

For peS2o V3, select a shard under `data/v3` and a pinned repository commit. The command scans only one shard, stops at the requested cap, and never writes full-text content into the release:

```sh
python3 pipelines/ingestion/pes2o_v3.py \
  --input datasets/source/train-0000-of-0136.zst --revision COMMIT_SHA \
  --limit 100 --output datasets/releases/pes2o-sample.json
```

Both adapters write a source release and SHA-256 sidecar, preserve metadata coverage and source attribution, refuse to overwrite existing outputs, and retain checkpoints when acquisition fails. See [source terms and dataset revision limits](data-sources.md#semantic-scholar-academic-graph-api).

Browser checks use a six-work synthetic release generated from `tests/e2e/prepare_release.py`. After building the static site and installing Chromium with `pnpm --filter @research-frontier-atlas/web exec playwright install chromium`, run `pnpm --filter @research-frontier-atlas/web e2e`. The browser suite covers each workspace view in both themes, collection restore and export, the generated release path, and a narrow viewport. Screenshots are written under `test-results/visual/`.

To serve the checked-in fixture through the local Python API, run `python3 apps/api/server.py`. To serve a generated release, set `ATLAS_RELEASE_PATH` to its path before starting the server. The API binds to `127.0.0.1` by default and reads/parses the configured release for each request.

## Cloudflare deployment modes

The Cloudflare path publishes the Next.js static export and Worker. Connect the repository through Workers Builds and use the root directory, build command, deploy command, project name, and preview-branch settings in the [README deployment guide](../README.md#cloudflare-workers-deployment). Create the `research-pulse-releases` R2 bucket configured in `wrangler.jsonc` before deploying. `pnpm preview` builds the static export and runs it with Wrangler locally; `pnpm deploy` builds and deploys from a terminal authenticated to the target account.

For live search, add `OPENALEX_API_KEY` as a Worker secret in Cloudflare. The Worker sends the secret only to OpenAlex; it is not a build-time public environment variable. Local Worker development can use keyless access if the secret is absent. The web workspace starts with the checked-in synthetic fixture; in full research mode it can select the release currently promoted in R2.

## Browser collections and exports

Collections are browser-local. Each saved view records its release ID and digest, current workspace view, topic IDs, filters, and search. A saved view opens only when that same published release is still active; this prevents applying old topic IDs to a different release. Storage is limited to 20 collections, 50 views per collection, and 2 MiB total. Clearing this browser's local storage removes these collections.

JSON and CSV exports contain the visible topics and their matching works; SVG exports cover the map, trends, field mix, and growth views. Each export carries source attribution, corpus, release ID, metric units, normalization notes, and any release notice. Exports are capped at 10 MiB and 50,000 rows. Redistribution is enabled for synthetic fixture data and documented OpenAlex CC0 metadata. The interface disables dataset exports when it cannot identify redistribution terms. Visuals export from the current values as a standalone SVG rather than copying browser chrome or interactive controls.

### Edge-only mode

Edge-only mode serves static assets, the bundled synthetic atlas, and the bounded `/api/openalex/works` proxy. It does not require a populated R2 bucket, perform data acquisition, or run scientific analysis. Add `OPENALEX_API_KEY` as a Worker secret for live search where needed.

For local Worker preview, keep `RELEASE_ADMIN_TOKEN` in the ignored `.dev.vars` file and set the matching `ATLAS_RELEASE_ADMIN_TOKEN` only in the publisher's shell. For a deployed Worker, configure it with `pnpm exec wrangler secret put RELEASE_ADMIN_TOKEN`.

Use `--r2-mode local` when publishing artifacts into Wrangler's local R2 emulator for preview. The publisher defaults to `--r2-mode remote` for actual Cloudflare R2.

### Full research mode

Acquire, analyze, and validate the release outside Workers using the local research workflow above. The publication command validates the release and sidecar, uploads immutable content-addressed keys, reads the objects back, and checks the remote atlas digest:

```sh
pnpm release:publish -- --release datasets/releases/openalex-atlas.json
```

Promotion requires a Worker URL, the `RELEASE_ADMIN_TOKEN` Worker secret, and the operator's expected active release ID and SHA-256. Store the same token in the local environment as `ATLAS_RELEASE_ADMIN_TOKEN`; do not put it in source or Wrangler vars. For the first promotion use `--expected-current none`. For later promotions, read `GET /api/releases/current` and pass both `release_id` and `sha256`. The Worker returns `409` when the active pointer no longer matches those expected values, so reload before retrying.

```sh
# Initial promotion
ATLAS_WORKER_URL=https://research-pulse.example.workers.dev \
ATLAS_RELEASE_ADMIN_TOKEN="$RELEASE_ADMIN_TOKEN" \
pnpm release:publish -- --action promote --release datasets/releases/openalex-atlas.json \
  --expected-current none
```

For subsequent promotions, pass the current pointer's `release_id` and `sha256` as `--expected-current` and `--expected-current-sha256`. Roll back one promotion by passing those same two active values to `pnpm release:publish -- --action rollback`. The rollback restores the previous immutable artifact; it does not delete data. `GET /api/releases/current` reports the active pointer. `GET /api/releases/{release_id}/{sha256}/manifest.json` returns its manifest, and the matching `/atlas.json` route streams the large artifact from R2 with immutable cache headers. Public routes are read-only; only authenticated promotion and rollback routes can change the pointer.

The Worker checks manifest identity and byte size and uses an R2 conditional write to prevent stale concurrent promotion. The expected release ID and SHA-256 must both match the currently active pointer. The local publisher checks the release SHA-256 before upload and verifies the uploaded artifact by downloading it from R2. No scientific computation runs at the edge.

Before using a published release, the browser verifies the manifest identity, record count, byte length, and SHA-256 digest. The comparison view loads and verifies the pointer's previous release on demand. It matches topics by exact label, then lets analysts save reviewed old-to-new label matches in browser storage for that release pair. A reviewed match is a comparison aid, not proof of semantic equivalence. The synthetic fixture is not compared with published research data.

Workspace views cover topic trends and growth, abstract concept adoption, citation intelligence, observed cross-field citation flows, and release comparisons. Views are linkable with the `view` query parameter, for example `/?view=comparison` or `/?view=interdisciplinarity`; browser back/forward follows view changes. Each release summary identifies its corpus, work and topic counts, topic assignment coverage, and year range. Cross-release deltas are release-relative and should be interpreted only when corpus scope and coverage align.

## Performance characteristics

- Ingestion requests at most 100 records per page and stops at the caller's limit (maximum 10,000). Runtime is primarily network latency and retry time; there is no throughput benchmark in this repository.
- Release generation retains source works and output work objects in memory. The main passes are linear in the acquired work count, plus sorting topic labels; generated atlas topics are capped at 1,000 by default. Memory therefore grows with source/output size.
- The local API reads and parses the full JSON release on every request, then scans in-memory arrays for search, filtering, and reference lookups. It is suitable for small local releases, not a large indexed corpus or multi-tenant service.
- The browser loads the fixture and performs its filters client-side. A Web Worker prepares chart aggregates, but this is not a benchmark or a guarantee for large releases.
- Cloudflare static asset traffic is separate from Worker-invoking search requests. Search requests consume the account's Worker request allowance; upstream error responses are surfaced so operators can see when the source is unavailable.

## Verification commands

These are the checks currently implemented in CI:

```sh
pnpm install --frozen-lockfile
pnpm typecheck
pnpm lint
pnpm build
python3 -m unittest discover -s tests -v
python3 -m py_compile pipelines/ingestion/openalex.py pipelines/ingestion/resolve_publications.py pipelines/ingestion/release_io.py pipelines/ingestion/semantic_scholar.py pipelines/ingestion/pes2o_v3.py pipelines/analytics/publication_share.py pipelines/analytics/trend_metrics.py pipelines/analytics/concept_adoption.py pipelines/analytics/citation_intelligence.py pipelines/analytics/embed_papers.py pipelines/analytics/query_embeddings.py pipelines/analytics/discover_communities.py pipelines/analytics/build_atlas_release.py pipelines/deployment/publish_release.py pipelines/validation/validate_release.py apps/api/query.py apps/api/server.py
pnpm exec wrangler types --check worker-env.d.ts
pnpm --filter @research-frontier-atlas/web exec tsc --ignoreConfig --noEmit --target ES2022 --lib DOM,ES2022 --moduleResolution bundler --module esnext --skipLibCheck --strict ../../worker/index.ts ../../worker-env.d.ts
pnpm exec wrangler deploy --dry-run
python3 pipelines/validation/validate_release.py datasets/fixtures/atlas.json
python3 -m json.tool datasets/schemas/atlas-release.schema.json >/dev/null
python3 -m json.tool datasets/schemas/openalex-source-release.schema.json >/dev/null
python3 -m json.tool datasets/schemas/research-source-release.schema.json >/dev/null
```

The Python suite covers source pagination, checkpoint recovery, schema validation, and analytics. CI does not run live source API calls, process a full peS2o shard, run generated-release performance benchmarks, or deploy to a live Cloudflare account. The static build and Wrangler dry run do not verify an account's Git integration, secrets, rate-limit namespace, or remote runtime behavior.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Live search returns 404 in `next dev` | The proxy route is in `worker/index.ts`, not a Next.js route. Run `pnpm preview` or deploy the Worker. |
| OpenAlex search returns 429 or 502 | Check the Worker's rate limit and OpenAlex status/limits. Retry after the response's `Retry-After` window; the synthetic atlas remains usable. |
| Worker starts but search fails with authentication | Add `OPENALEX_API_KEY` as a Worker secret, then deploy a new Worker version. Do not put the key in `NEXT_PUBLIC_*`, source files, or Wrangler plaintext variables. |
| Ingestion stops after its first page | The current Python adapter has no API-key support. Keep its limit at 100 or less until key handling is implemented. |
| Release validation reports a manifest mismatch | Validate the release and adjacent `.manifest.json` from the same build. Do not edit either file after generation. |
| Builder refuses an output path | It intentionally protects existing release artifacts. Choose a new filename. |
| Local API reports `release_unavailable` | Check `ATLAS_RELEASE_PATH`; without it, the service expects `datasets/fixtures/atlas.json`. |
| Cloudflare cannot find the exported site | Confirm the build completed before `wrangler deploy` and that `assets.directory` in `wrangler.jsonc` points to `apps/web/out`. |
| Release routes return 404 | Confirm the R2 bucket exists and that the release was published and promoted. The current route returns 404 before the first promotion. |
| Promotion returns 401 | Confirm `RELEASE_ADMIN_TOKEN` is set as a Worker secret and `ATLAS_RELEASE_ADMIN_TOKEN` is set locally to the matching value. |
| Promotion returns 409 | The candidate artifacts may be missing or invalid, or another promotion changed the active pointer. Re-publish if needed, read `/api/releases/current`, and retry with the newly returned release ID. |
| Git-connected deployment uses an unexpected Worker name | Make the Cloudflare project name and `name` in `wrangler.jsonc` match the repository deployment. |
