# Data sources, corpus definitions, and licensing

## OpenAlex Works

`pipelines/ingestion/openalex.py` requests works from `https://api.openalex.org/works`. A run is bounded by `--limit` (1–10,000; default 100) and page size (at most 100). The request selects bibliographic metadata, primary topic, authorships, references, citation count, open-access status, and an abstract inverted index. It does not download full text or publication PDFs.

OpenAlex's [API reference](https://help.openalex.org/api/) documents that the Works API defaults to its curated core corpus; an expanded corpus is opt-in upstream. This adapter does not expose a corpus selector or general filter arguments, so the default Works API scope applies. The source release records its retrieval time, requested and returned record counts, the API's total-count context, source label, and a caller-readable corpus description. That total-count context is not a denominator for release metrics.

The adapter follows a cursor and retries transient network/JSON errors, but it currently sends no API key. [OpenAlex authentication docs](https://help.openalex.org/api/authentication/) state that a key is required for cursor paging beyond the first page. Therefore the checked-in ingestion command is reliable only for a first-page-sized acquisition (up to 100 results) unless key support is added to the CLI. Do not assume that `--limit` values above 100 work against current upstream authentication behavior. The Cloudflare Worker has separate optional `OPENALEX_API_KEY` secret support for the interactive search; that secret is not read by the Python ingestion script.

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

Missing values remain missing where the format permits. The release reports work-ID, year, topic, DOI, field, abstract, author, and citation-count coverage. It does not impute missing fields, infer identities, create a semantic representation, or normalize citation counts. Bounded results and missing recent years can materially change topic shares and endpoint growth.
