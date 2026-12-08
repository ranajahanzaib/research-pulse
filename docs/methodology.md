# Research measures and methodological limits

This document describes measures implemented by the current release builder and helper functions. It distinguishes those measures from methods that are planned or not implemented. Values computed from a bounded API acquisition describe that acquisition, not the global research system.

## Corpus and unit of analysis

The ingestion adapters request OpenAlex Works or Semantic Scholar records with a caller-selected cap from 1 to 10,000, or stream one pinned peS2o V3 shard up to the same cap. Each returned work is the counting unit. An API's reported query count is context only; a bounded result count is not used as the denominator for release metrics.

The release builder removes exact duplicate `work_id` values, keeps the first occurrence, and counts later duplicates and record conflicts. Records without a valid publication year remain in the release-level topic counts when they have a primary topic, but they are excluded from year-specific totals. Publication years outside 1000–2100 are treated as unavailable. A work can have at most one primary topic in this model; it is not fractionally assigned among topics.

Before building an atlas, `resolve_publications` can combine multi-source records by normalized DOI. A DOI group is merged only when its non-empty normalized titles and years agree. Conflicting records remain separate and appear in the identity audit. Records without DOI remain separate, and source identifiers are namespaced by source; title similarity alone never merges works. The canonical record retains the original source records and their identifiers. This conservative policy can leave true duplicates unmatched, but avoids silently joining ambiguous records.

The `corpus` field is a human-readable scope statement, not a machine-enforced filter. A reproducible release should record the source, query/filter definition, retrieval time, requested limit, actual record count, and source revision where available. The current CLI records the request limit and time but does not expose arbitrary query filters or an OpenAlex snapshot revision.

## Publication shares

For the general helper in `pipelines/analytics/publication_share.py`, a topic's share in year `y` is:

```text
topic_count(topic, y) / corpus_total(y)
```

The helper accepts an explicitly defined denominator for each year. A missing or non-positive denominator, or a missing count, yields `None` rather than zero. Relative endpoint change is:

```text
(share(end_year) - share(start_year)) / share(start_year)
```

A missing share or zero baseline yields `None`. This is relative change between two endpoints, not a per-year compound growth rate.

The current release builder uses a different, bounded-release denominator. For each year, it divides the number of retained works assigned to a topic by the number of retained works with a valid year. The overall `share` divides the topic's assigned works by all retained works with a primary topic. The API population count is not used in either denominator. As the acquisition is not a probability sample, these are within-release summaries and may reflect API ordering, query boundaries, missing metadata, and uneven coverage.

## Release growth and frontier ranking

For each topic with valid yearly rows, the builder reports:

```text
last_observed_year_share / first_observed_year_share - 1
```

It reports `null` when there are fewer than two observed years or the first observed share is zero. It uses each topic's first and last complete years with data, which need not be the same pair across topics. The current UTC publication year is excluded from annual metrics because acquisition may be incomplete. `field_history` reports each year's topic share within its assigned field. `field_normalized_share` is the unweighted mean of that field share over available years in the five-year cohort. `age_matched_share` is the topic's share across the last five complete publication-year cohorts and is `null` when fewer than two works are available. These cohort-normalized measures control for publication-year cohort size; they do not adjust citation impact for age.

The builder reports a one-year temporal holdout evaluation when enough observations exist: Spearman rank correlation between earlier share growth and subsequent share growth, and positive-growth precision among topics ranked as growing. The metrics are descriptive diagnostics, not proof of predictive performance. Reliable empirical conclusions require multiple non-synthetic, versioned releases with comparable scope and coverage. The local `/api/v1/frontiers` endpoint sorts topics with non-null `growth` descending; “frontier” remains a release-relative ranking, not a forecast guarantee.

## Topic and field assignment

The pipeline copies OpenAlex's `primary_topic` label and field into the normalized work record. The release builder groups by the topic label, chooses the most frequent non-unknown field for that label, and reports field conflicts. This does not resolve topic identity across releases or taxonomy revisions. The generated topic ID is a hash of the normalized label, so a renamed label produces a different ID.

## Coordinates, embeddings, and clustering

The atlas map's coordinates are layout coordinates. Synthetic fixture positions are hand-set. In generated releases, fields occupy deterministic horizontal bands and topic labels are alphabetically ordered within each field. Neither layout is a semantic map.

The separate optional SPECTER2 pipeline produces L2-normalized title-and-abstract vectors using immutable base-model and proximity-adapter revisions. It writes input and model fingerprints, bounded checkpoints, paper HNSW indexes, and normalized topic-centroid HNSW indexes. Its query command returns similar papers and related taxonomy topics for an indexed paper. It does not change atlas coordinates, which remain taxonomy layout coordinates. No map distance should be interpreted as measured similarity or community membership.

Community discovery is a separate release artifact. It takes the HNSW paper neighbors and direct reference-list links whose endpoints both occur in the same atlas release, sorts candidate edges by weight with stable work-ID tie-breaks, and uses capped union-find to form communities. Embedding edges must pass the configured cosine threshold; citation edges receive a documented fixed weight. The maximum community size prevents a citation chain from joining the entire corpus. Communities smaller than two works remain unassigned. The label is the title of the member nearest the normalized community centroid; member taxonomy topics remain listed as independent fields and are never rewritten.

Each community reports its member publication-year counts, fields, cohesion, and internal graph/citation edges. With a previous community artifact, lineage matching uses Jaccard overlap of stable work IDs. A best-overlap predecessor continues a lineage, and split, merge, new, and retired events are recorded. The community stability measure is the best predecessor Jaccard score; it is `null` on an initial release. Coverage includes indexed and matched works, unclustered works, reference edges, and community shares. These are bounded-release diagnostics, not global topic claims.

## Identity resolution and concept migration

The OpenAlex adapter preserves source work IDs and normalizes DOI strings by removing common URL/prefix forms and lowercasing them. The release builder deduplicates by exact work ID only. DOI normalization is not cross-source identity resolution, and records with different source IDs are not merged based on DOI or title. Conflicts are reported rather than adjudicated.

The release builder uses current primary-topic labels as provided by the acquisition. It does not map deprecated or renamed concepts/topics across taxonomy versions or build topic ancestry. The web comparison view offers exact-label matching and browser-local analyst-reviewed mappings between unmatched topic labels; these are not part of the immutable release and do not claim semantic equivalence. Separately, concept adoption is extracted from abstracts included in the same bounded release. It lowercases tokens, removes a documented stopword list, and retains unigrams and adjacent bigrams appearing in at least two works, two known fields, and two complete publication years. At most 500 terms are retained, ordered by document frequency and then label. This is lexical extraction, not a taxonomy migration map or a semantic model.

For each retained term, the annual field adoption share is the number of abstract-covered works containing that term divided by all abstract-covered works with a known field in that same field and year. Only years before the current UTC year qualify. The release reports abstract, year, field, and retained-concept coverage so missing abstracts and metadata are visible. These shares describe only the acquired release and must not be interpreted as global prevalence.

Concept relationship evidence has two distinct meanings. A citation flow is an observed direct `referenced_works` edge whose source and target are both present in the release; it is grouped by the fields of works that contain the concept. Related concepts are inferred from terms co-occurring in the same abstract. Co-mentions are not citations, proof of influence, or synonym relationships. Representative publications are selected from the works in which the term occurs.

## Citation data

The acquisition preserves each work's `referenced_works` list and `cited_by_count`. The release contains those fields and the local API can return references or find citing works that are present in the same release. This is not a complete citation graph: references outside the bounded release cannot be returned by the local citation endpoint. `cited_by_count` is the upstream count at retrieval time and is not reconstructed as a time series.

Citation intelligence deduplicates direct reference-list links whose source and target both occur in the release. Citation windows of one, three, and five years count target-to-citer links where the citing work's publication year is after the target year and at most the window length later. A target is eligible only when `target year + window < current UTC year`, so the current incomplete year and unfinished windows are excluded. Window counts are release observations, not global citation totals.

Field and age normalization divides each eligible work's window count by the mean for works in the same release, publication year, and field. The normalized value is `null` when the window is ineligible, field or year is unavailable, or the cohort mean is zero. Citation coverage reports known reference lists, raw reference IDs, deduplicated in-release edges, outside-release references, and eligible window cohorts. Field flows group observed edges by source and target work field.

The attention-gap series pairs topic-year publication counts with incoming citations observed from reference lists in this release, assigning each citation to the citing work's publication year and the cited work's topic. It then calculates year-over-year growth only for adjacent years with nonzero prior values. Its growth gap is publication growth minus observed citation-activity growth and remains `null` where either rate cannot be calculated. No historical activity is inferred from current lifetime `cited_by_count` values. All these analyses describe the bounded acquired release, not global research activity.

## Coverage and statistical limitations

- A bounded cursor retrieval is selected API output, not a probability sample. Results must not be presented as estimates of global publication volume or attention without a defined sampling design and denominator.
- The current UTC year is excluded from annual trend calculations to avoid treating a partial year as complete. Historical release revisions or source backfills can still change past counts.
- Missing publication years and primary topics affect year-level shares and topic assignment coverage. The release reports coverage; it does not impute missing values.
- The builder counts one primary-topic assignment per work. It does not measure all secondary topic associations.
- Taxonomy changes, source coverage changes, duplicate IDs, and conflicting metadata can affect comparisons between releases. The current tools report some quality indicators but do not harmonize those changes.
- A small or query-specific release can have unstable shares and endpoint growth. The UI fixture is synthetic and cannot support scientific conclusions.

See [data sources and release meaning](data-sources.md) for source scope and licensing, and [system architecture](architecture.md) for the boundary between implemented and planned services.
