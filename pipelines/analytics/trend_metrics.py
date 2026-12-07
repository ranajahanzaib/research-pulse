"""Normalized release-relative trend metrics and temporal holdout evaluation."""
from collections import Counter, defaultdict


def compute_trend_metrics(works, as_of_year, partial_year=True, minimum_cohort=2):
    """Compute topic shares, field shares and age-matched (cohort) trends.

    A year equal to as_of_year is excluded by default because its coverage may
    be incomplete. Cohort comparisons use a fixed five publication-year window
    ending at the last complete year. Missing years stay absent, never zero.
    """
    complete = [w for w in works if isinstance(w, dict)
                and isinstance(w.get("publication_year"), int)
                and (not partial_year or w["publication_year"] < as_of_year)]
    topics_by_year = defaultdict(Counter)
    fields_by_year = defaultdict(Counter)
    topic_field_year = defaultdict(Counter)
    topic_fields = defaultdict(Counter)
    works_by_year = Counter()
    for work in complete:
        topic, field, year = work.get("primary_topic"), work.get("field") or "Unknown", work["publication_year"]
        works_by_year[year] += 1
        fields_by_year[year][field] += 1
        if isinstance(topic, str) and topic.strip():
            topic = topic.strip()
            topics_by_year[year][topic] += 1
            topic_field_year[(year, field)][topic] += 1
            topic_fields[topic][field] += 1
    result = {}
    years = sorted(topics_by_year)
    if not years:
        return result
    end = years[-1]
    cohort_years = [year for year in years if end - 4 <= year <= end]
    for topic in {name for counts in topics_by_year.values() for name in counts}:
        history = []
        field_history = []
        field_counts = Counter()
        for year in years:
            count = topics_by_year[year][topic]
            total = works_by_year[year]
            field_candidates = [(count, field) for field, count in topic_fields[topic].items() if field != "Unknown"]
            field = sorted(field_candidates, key=lambda x: (-x[0], x[1].casefold()))[0][1] if field_candidates else "Unknown"
            field_total = fields_by_year[year][field]
            field_share = topic_field_year[(year, field)][topic] / field_total if field_total else None
            history.append({"year": year, "papers": count, "release_share": count / total if total else None})
            field_history.append({"year": year, "field": field, "field_share": field_share})
            field_counts[field] += count
        selected = [row for row in history if row["year"] in cohort_years]
        cohort_count = sum(row["papers"] for row in selected)
        cohort_total = sum(works_by_year[row["year"]] for row in selected)
        age_matched_share = cohort_count / cohort_total if cohort_total >= minimum_cohort else None
        first, last = history[0], history[-1]
        growth = ((last["release_share"] / first["release_share"] - 1)
                  if len(history) > 1 and first["release_share"] else None)
        selected_field_shares = [row for row in field_history if row["year"] in cohort_years]
        field_shares = [row["field_share"] for row in selected_field_shares if row["field_share"] is not None]
        result[topic] = {"history": history, "growth": growth,
                         "field_history": field_history,
                         "field": sorted(field_counts, key=lambda f: (-field_counts[f], f.casefold()))[0],
                         "field_normalized_share": (sum(field_shares) / len(field_shares) if field_shares else None),
                         "age_matched_share": age_matched_share,
                         "cohort_year_range": [cohort_years[0], cohort_years[-1]] if cohort_years else None}
    return result


def evaluate_forward_signal(works, topic_trends, horizon=1):
    """Measure whether earlier topic-share growth ranks predict later gains.

    This is descriptive temporal holdout evaluation; callers must supply real,
    versioned releases for empirical conclusions. Returns null metrics when
    there are too few comparable topic/year observations.
    """
    pairs = []
    for topic, trend in topic_trends.items():
        history = trend.get("history", [])
        for i in range(1, len(history) - horizon):
            start, prior = history[i - 1], history[i]
            future = next((r for r in history if r["year"] == prior["year"] + horizon), None)
            if not future or not start.get("release_share") or not prior.get("release_share"):
                continue
            predicted = prior["release_share"] / start["release_share"] - 1
            observed = future["release_share"] / prior["release_share"] - 1 if prior["release_share"] else None
            if observed is not None:
                pairs.append((predicted, observed))
    if len(pairs) < 2:
        return {"horizon_years": horizon, "observations": len(pairs), "rank_correlation": None,
                "positive_growth_precision": None, "note": "insufficient temporal holdout observations"}
    pred_rank = _ranks([p[0] for p in pairs]); obs_rank = _ranks([p[1] for p in pairs])
    pmean, omean = sum(pred_rank) / len(pairs), sum(obs_rank) / len(pairs)
    numerator = sum((a - pmean) * (b - omean) for a, b in zip(pred_rank, obs_rank))
    denominator = (sum((a - pmean) ** 2 for a in pred_rank) * sum((b - omean) ** 2 for b in obs_rank)) ** .5
    positives = [actual for predicted, actual in pairs if predicted > 0]
    return {"horizon_years": horizon, "observations": len(pairs),
            "rank_correlation": numerator / denominator if denominator else None,
            "positive_growth_precision": (sum(value > 0 for value in positives) / len(positives) if positives else None),
            "note": "temporal holdout on supplied release; not a forecast guarantee"}


def _ranks(values):
    ordered = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    index = 0
    while index < len(ordered):
        end = index + 1
        while end < len(ordered) and ordered[end][1] == ordered[index][1]:
            end += 1
        rank = (index + end - 1) / 2 + 1
        for position in range(index, end):
            ranks[ordered[position][0]] = rank
        index = end
    return ranks
