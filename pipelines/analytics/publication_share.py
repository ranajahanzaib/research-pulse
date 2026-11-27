"""Corpus-aware yearly publication share and relative growth helpers."""


def publication_shares(counts_by_topic, corpus_totals):
    """Return per-topic per-year shares; missing/zero denominators remain None.

    counts_by_topic maps topic -> {year: fractional or whole work count}.
    corpus_totals maps year -> count for the explicitly defined reference corpus.
    """
    result = {}
    for topic, yearly in counts_by_topic.items():
        result[topic] = {}
        for year, count in yearly.items():
            denominator = corpus_totals.get(year)
            if denominator is None or denominator <= 0 or count is None:
                result[topic][year] = None
            else:
                result[topic][year] = count / denominator
    return result


def relative_growth(share_by_year, start_year, end_year):
    """Relative change between endpoint shares; zero/missing baseline is unknown."""
    start, end = share_by_year.get(start_year), share_by_year.get(end_year)
    if start is None or end is None or start <= 0:
        return None
    return (end - start) / start
