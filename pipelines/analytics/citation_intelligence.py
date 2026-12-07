"""Release-bounded citation graph and windowed impact measures."""
from collections import Counter, defaultdict


def compute_citation_intelligence(works, as_of_year):
    """Return observed in-release edges and conservative citation measures.

    A window is complete only when its final citation year precedes as_of_year.
    Window counts use citing publication years in (target year, target year + N].
    """
    by_id = {w.get("work_id") or w.get("canonical_id"): w for w in works
             if isinstance(w, dict) and (w.get("work_id") or w.get("canonical_id"))}
    edges = set()
    outside = 0
    reference_works = 0
    raw_references = 0
    for source_id, source in by_id.items():
        refs = source.get("referenced_works") or []
        if refs:
            reference_works += 1
        for target_id in refs:
            raw_references += 1
            if target_id in by_id and source_id != target_id:
                edges.add((source_id, target_id))
            elif target_id not in by_id:
                outside += 1

    incoming = Counter(target for _, target in edges)
    windows = (1, 3, 5)
    counts = {window: Counter() for window in windows}
    eligible = {window: set() for window in windows}
    for target_id, target in by_id.items():
        year = target.get("publication_year")
        if not isinstance(year, int):
            continue
        for window in windows:
            if year + window < as_of_year:
                eligible[window].add(target_id)
    for source_id, target_id in edges:
        source, target = by_id[source_id], by_id[target_id]
        sy, ty = source.get("publication_year"), target.get("publication_year")
        if not isinstance(sy, int) or not isinstance(ty, int):
            continue
        for window in windows:
            if target_id in eligible[window] and ty < sy <= ty + window:
                counts[window][target_id] += 1

    normalized = {}
    for window in windows:
        cohorts = defaultdict(list)
        for work_id in eligible[window]:
            work = by_id[work_id]
            field, year = work.get("field"), work.get("publication_year")
            if field:
                cohorts[(field, year)].append(counts[window][work_id])
        means = {key: sum(values) / len(values) for key, values in cohorts.items() if values}
        for work_id in by_id:
            work = by_id[work_id]
            key = (work.get("field"), work.get("publication_year"))
            mean = means.get(key)
            normalized[(window, work_id)] = (counts[window][work_id] / mean
                if work_id in eligible[window] and mean is not None and mean > 0 else None)

    # Annual publication volume uses the topic of the published work. Citation
    # activity uses the cited topic and the citing work's publication year.
    topic_year_publications = Counter()
    topic_year_citations = Counter()
    for work in by_id.values():
        year, topic = work.get("publication_year"), work.get("primary_topic")
        if isinstance(year, int) and topic:
            topic_year_publications[(topic, year)] += 1
    for source_id, target_id in edges:
        source, target = by_id[source_id], by_id[target_id]
        year, target_year, topic = source.get("publication_year"), target.get("publication_year"), target.get("primary_topic")
        if isinstance(year, int) and isinstance(target_year, int) and year >= target_year and topic:
            topic_year_citations[(topic, year)] += 1
    attention = []
    for topic in sorted({key[0] for key in topic_year_publications}, key=str.casefold):
        years = sorted({year for name, year in topic_year_publications if name == topic and year < as_of_year}
                       | {year for name, year in topic_year_citations if name == topic and year < as_of_year})
        previous = None
        for year in years:
            publications = topic_year_publications[(topic, year)]
            citations = topic_year_citations[(topic, year)]
            publication_growth = ((publications - previous[1]) / previous[1]
                                  if previous and year == previous[0] + 1 and previous[1] else None)
            citation_growth = ((citations - previous[2]) / previous[2]
                               if previous and year == previous[0] + 1 and previous[2] else None)
            attention.append({"topic": topic, "year": year,
                "publications": publications, "observed_incoming_citations": citations,
                "publication_growth": publication_growth, "citation_activity_growth": citation_growth,
                "growth_gap": publication_growth - citation_growth
                    if publication_growth is not None and citation_growth is not None else None})
            previous = (year, publications, citations)

    field_flows = Counter()
    for source_id, target_id in edges:
        source_field = by_id[source_id].get("field") or "Unknown"
        target_field = by_id[target_id].get("field") or "Unknown"
        field_flows[(source_field, target_field)] += 1
    citation_flows = [{"source_field": source, "target_field": target, "observed_reference_edges": n}
                      for (source, target), n in sorted(field_flows.items())]
    metrics = {}
    for work_id in by_id:
        metrics[work_id] = {"observed_incoming_edges": incoming[work_id], "window_citations": {
            str(window): {"eligible": work_id in eligible[window], "count": counts[window][work_id] if work_id in eligible[window] else None,
                          "field_year_normalized": normalized[(window, work_id)]}
            for window in windows}}
    return {"works": metrics, "edges": [{"source_id": s, "target_id": t} for s, t in sorted(edges)],
        "citation_flows": citation_flows, "attention_gap": attention,
        "coverage": {"release_works": len(by_id), "works_with_references": reference_works,
            "reference_lists_known": sum(w.get("referenced_works") is not None for w in by_id.values()),
            "raw_reference_ids": raw_references, "observed_within_release_edges": len(edges),
            "references_outside_release": outside,
            "windows": {str(window): {"eligible_works": len(eligible[window]),
                "works_with_field_and_year": sum(bool(by_id[i].get("field")) and isinstance(by_id[i].get("publication_year"), int) for i in eligible[window]),
                "works_with_observed_citations": sum(counts[window][i] > 0 for i in eligible[window])}
                for window in windows}},
        "method": {"edge_scope": "deduplicated direct reference-list links with both works in this release",
            "window_years": "citing publication year is after target publication year and no later than target year plus window",
            "window_eligibility": "target publication year plus window is earlier than as_of_year; current and incomplete windows are excluded",
            "normalization": "window citations divided by the release mean for the same publication year and field; null when ineligible or cohort mean is zero",
            "historical_activity": "derived only from observed within-release reference edges; lifetime citation counts are not used"}}
