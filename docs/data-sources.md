# Data sources and release meaning

## OpenAlex Works API

`pipelines/ingestion/openalex.py` retrieves a caller-limited sequence of work records from the OpenAlex Works endpoint. It retains each API source record, records source IDs, stores the API population count as context, and writes a SHA-256 sidecar manifest. The population count is not a valid denominator for a trend derived from a bounded API subset. The adapter requests metadata fields and abstract inverted indices only; it does not retrieve full text.

`pipelines/analytics/build_atlas_release.py` derives primary-topic counts, release-relative yearly shares, coverage measures, citation-count coverage, and a bounded topic catalog from the acquisition JSON. Coordinates place fields in separate bands and sort topic labels alphabetically within each band. They are a browseable taxonomy layout, not a semantic map. The output notice explicitly warns that an API cursor acquisition is not representative of the global literature.

The generated release conforms to `datasets/schemas/atlas-release.schema.json`; source acquisition output is described by `datasets/schemas/openalex-source-release.schema.json`. `pipelines/validation/validate_release.py` validates key release invariants and, when the sidecar manifest exists, verifies its byte count, SHA-256 checksum, and release ID. Quality metadata preserves duplicate ID conflicts and primary-topic field conflicts instead of silently treating them as resolved.

Acquisition requires outbound network access. The adapter caps one invocation at 10,000 works and paginates in bounded pages. The checked-in fixture is synthetic and cannot be used for scientific conclusions.

## Coverage and missingness

Unavailable attributes remain `null`. The current adapter does not resolve cross-source identities, calculate citation windows, normalize by field/year, or establish a complete global corpus. These require additional source coverage and explicit methods. OpenAlex API results are a selected bounded acquisition unless a reproducible sampling procedure and denominator are defined.

## Licensing

OpenAlex metadata can have field-level provenance and reuse conditions. Review current upstream terms before redistributing a release. This project does not include abstracts or source records from any real dataset.
