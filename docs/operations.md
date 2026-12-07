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

Install workspace dependencies with `pnpm install`, then acquire, build, and validate a release:

```sh
mkdir -p datasets/releases
python3 pipelines/ingestion/openalex.py --limit 100 --output datasets/releases/openalex-sample.json
python3 pipelines/analytics/build_atlas_release.py \
  --input datasets/releases/openalex-sample.json \
  --output datasets/releases/openalex-atlas.json
python3 pipelines/validation/validate_release.py datasets/releases/openalex-atlas.json
```

The included CLI defaults to 100 records, which fit in one OpenAlex API page. The current CLI has no API-key option and should not be used for a multi-page acquisition against current cursor authentication rules. Use only a first-page-sized limit until the CLI supports a key, or implement and verify that support before increasing the limit.

To serve the checked-in fixture through the local Python API, run `python3 apps/api/server.py`. To serve a generated release, set `ATLAS_RELEASE_PATH` to its path before starting the server. The API binds to `127.0.0.1` by default and reads/parses the configured release for each request.

## Cloudflare demo deployment

The Cloudflare path publishes the Next.js static export and a small Worker. It does not publish generated releases or provide the Python API. Connect the repository through Workers Builds and use the root directory, build command, deploy command, project name, and preview-branch settings in the [README deployment guide](../README.md#cloudflare-workers-deployment). `pnpm preview` builds the static export and runs it with Wrangler locally; `pnpm deploy` builds and deploys from a terminal authenticated to the target account.

For live search, add `OPENALEX_API_KEY` as a Worker secret in Cloudflare. The Worker sends the secret only to OpenAlex; it is not a build-time public environment variable. Local Worker development can use keyless access if the secret is absent. The atlas visuals still use the checked-in synthetic fixture in both modes.

The Worker route is intentionally bounded and read-only. It proxies only `/api/openalex/works`, requires a 2–120 character query, returns at most 25 works, limits requests per IP, and caches successful responses. Static assets are served by the `ASSETS` binding. R2 publication, immutable release promotion, rollback, and database-backed search are separate capabilities and are not configured here.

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
python3 -m py_compile pipelines/ingestion/openalex.py pipelines/ingestion/resolve_publications.py pipelines/analytics/publication_share.py pipelines/analytics/trend_metrics.py pipelines/analytics/build_atlas_release.py pipelines/validation/validate_release.py apps/api/query.py apps/api/server.py
python3 pipelines/validation/validate_release.py datasets/fixtures/atlas.json
python3 -m json.tool datasets/schemas/atlas-release.schema.json >/dev/null
python3 -m json.tool datasets/schemas/openalex-source-release.schema.json >/dev/null
```

The Python suite currently contains 20 unit tests. CI does not run browser end-to-end tests, visual regression tests, accessibility automation, live OpenAlex calls, generated-release performance benchmarks, or a Cloudflare deployment. The static build does not verify an account's Git integration, secrets, rate-limit namespace, or remote runtime behavior.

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
| Git-connected deployment uses an unexpected Worker name | Make the Cloudflare project name and `name` in `wrangler.jsonc` match the repository deployment. |
