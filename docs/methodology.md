# Analytical methodology

## Publication share

For topic `t` and year `y`, publication share is `topic_count(t,y) / corpus_work_count(y)`. Fractional topic assignment is possible when the upstream assignment weights sum consistently. The denominator must describe the same defined reference population and publication-year coverage. Missing counts and zero denominators produce unknown (`None`), not zero.

Relative share growth across endpoints is `(share_end - share_start) / share_start`; a missing or zero baseline is unknown. This endpoint statistic does not control for partial years, taxonomy changes, or sampling changes. The helper in `pipelines/analytics/publication_share.py` exposes these rules. The current release builder uses its own bounded-release share calculation.

## Bounded-release analytics

The atlas release builder counts primary-topic assignments in the acquired release, then calculates each topic's share within that release. For year-level rows, it divides a topic's acquired-record count by all acquired records with a valid publication year in that year. It does not use the OpenAlex API's full population count as a denominator. The request is a bounded cursor retrieval, not a probability sample; its year-level share can be biased by result ordering and missing coverage. These measures describe that release only and are not global attention metrics.

The builder reports duplicate source IDs, year, topic, identifier, and citation-count coverage. Records without topic or year data remain unassigned or missing. The builder caps mapped topic categories and records the total and displayed counts in `coverage`.

## Display coordinates

Fixture positions are hand-set UI coordinates and are explicitly marked synthetic. They are not embeddings, UMAP output, or measured topic similarity. Bounded OpenAlex releases use field bands and alphabetical ordering within a field to make a taxonomy catalog navigable; those positions also do not encode topic similarity. Semantic coordinates are outside the current release format.
