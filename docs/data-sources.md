# Data sources, corpus definitions, and licensing

## OpenAlex Works

`pipelines/ingestion/openalex.py` requests works from `https://api.openalex.org/works`. A run is bounded by `--limit` (1–10,000; default 100) and page size (at most 100). The request selects bibliographic metadata, primary topic, authorships, references, citation count, open-access status, and an abstract inverted index. It does not download full text or publication PDFs.

OpenAlex's [API reference](https://help.openalex.org/api/) documents that the Works API defaults to its curated core corpus; an expanded corpus is opt-in upstream. This adapter does not expose a corpus selector or general filter arguments, so the default Works API scope applies. The source release records its retrieval time, requested and returned record counts, the API's total-count context, source label, and a caller-readable corpus description. That total-count context is not a denominator for release metrics.

The adapter follows a cursor and retries transient network/JSON errors, but it currently sends no API key. [OpenAlex authentication docs](https://help.openalex.org/api/authentication/) state that a key is required for cursor paging beyond the first page. Therefore the checked-in ingestion command is reliable only for a first-page-sized acquisition (up to 100 results) unless key support is added to the CLI. Do not assume that `--limit` values above 100 work against current upstream authentication behavior. The Cloudflare Worker has separate optional `OPENALEX_API_KEY` secret support for the interactive search; that secret is not read by the Python ingestion script.

## Semantic Scholar Academic Graph API

`pipelines/ingestion/semantic_scholar.py` uses the documented [bulk paper search endpoint](https://api.semanticscholar.org/api-docs/graph) for a caller-supplied text query. Each request is capped at 1,000 records, the complete release is capped at 10,000, selected bibliographic fields are requested, and the continuation token plus normalized records are checkpointed atomically. Retries honor `Retry-After` for rate limits. `SEMANTIC_SCHOLAR_API_KEY` is optional and is read only from the process environment; it is never written to the release or checkpoint. The endpoint's estimated query match count is contextual metadata, not the denominator for analysis. Its subject classifications are preserved as a list; the adapter does not invent a single primary field from them.

The API returns no immutable corpus snapshot identifier. The release therefore records `graph/v1`, the retrieval timestamp, query, requested limit, source metadata, and a SHA-256 sidecar without claiming that later results are the same dataset revision. Abstracts are included only when returned by the API. Semantic Scholar response data is governed by the [API license](https://api.semanticscholar.org/license/), not a blanket open-data license. The API key is read only from `SEMANTIC_SCHOLAR_API_KEY` in the process environment and is not written to the release or checkpoint. The sidecar records the license boundary and attribution guidance; verify the applicable terms before public release or commercial use. Rights in underlying publications remain separate.

## peS2o V3

`pipelines/ingestion/pes2o_v3.py` reads one local Zstandard-compressed JSONL shard from the [peS2o V3 file collection](https://huggingface.co/datasets/allenai/peS2o/tree/main/data/v3). A pinned 7–40 character repository commit is required with `--revision`; the checkpoint is tied to that revision, shard name, file size, modification time, and requested record limit. The reader streams the decompressed file, stops at 10,000 records, checkpoints progress atomically, and records the SHA-256 of the decompressed prefix consumed. Pin a repository commit rather than `main` when reproducibility matters.

The adapter validates each JSONL record's ID, V3 marker, dates, and source collection. It retains the Semantic Scholar corpus ID, publication date/year, source collection, version, and provenance, but discards the full-text `text` field. The dataset page identifies the collection as [ODC-BY](https://opendatacommons.org/licenses/by/1-0/) and provides attribution guidance; the release records that license and attribution. This does not change the rights that may apply to an individual underlying paper.

The repository page currently labels V2 as the latest version in its dataset card while exposing a V3 file directory. The adapter targets that V3 directory explicitly and requires an immutable commit so the selected files can be audited.

## Corpus meaning and coverage

A release is exactly the set of works returned by its recorded acquisition. It is not a random sample or a complete global corpus. The builder retains work records, counts exact duplicate source IDs, computes metadata coverage, and stores a warning in the release. Records without a valid publication year are not used in year-specific denominators; records without a primary topic do not contribute to topic summaries.

For comparisons, record the endpoint, query and filters, corpus option, retrieval date, record limit, source revision if available, and software version. The current acquisition CLI captures only a subset of this provenance; it has no first-class query/filter or source-snapshot arguments. Treat any missing query definition as a limitation, not as evidence that the whole source was retrieved.

## Licensing and attribution

The project's code is released under the MIT License; see [`LICENSE`](../LICENSE). OpenAlex states that its catalog metadata is released under CC0. See the [OpenAlex data access and license information](https://help.openalex.org/api/) and [OpenAlex transparency page](https://openalex.org/transparency).

This does not change the rights for a publication or file indexed by OpenAlex. The license shown on a work location describes that copy, and different locations may have different licenses. OpenAlex's [license reference](https://help.openalex.org/data/licenses/) explains those location-level values. This project stores metadata and reference identifiers; it does not retrieve or redistribute publication PDFs. Anyone adding full text or files must assess the source copy's terms separately and retain applicable attribution.

## Identifiers and identity resolution

The adapter preserves OpenAlex work IDs, original DOI strings, and normalized DOI values. DOI normalization removes common resolver URL or `doi:` prefixes, URL-decodes, trims punctuation, and lowercases. It does not establish that two records from different sources describe the same work.

The release builder deduplicates by exact work ID. It keeps the first record and reports duplicate count and conflicting duplicate records. It does not merge by DOI, title, authors, or year, and does not resolve authors, institutions, or sources across providers. See [identity resolution limits](methodology.md#identity-resolution-and-concept-migration).

## Missing data and current exclusions

Missing values remain missing where the format permits. The release reports work-ID, year, topic, DOI, field, abstract, author, citation-count, and reference-list coverage. It does not impute missing fields, infer identities, create a semantic representation, or normalize lifetime citation counts. Window citation counts are normalized only against same-year, same-field works observed in the release. Bounded results and missing recent years can materially change topic shares and endpoint growth.
