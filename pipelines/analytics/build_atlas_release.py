"""Build bounded, release-relative atlas data from normalized OpenAlex JSON.

This does not claim global coverage: metrics describe only the input release.
Coordinates form field bands with alphabetical topic ordering, not embeddings.
"""
import argparse
import hashlib
import json
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from pipelines.analytics.trend_metrics import compute_trend_metrics, evaluate_forward_signal
from pipelines.analytics.concept_adoption import extract_concept_adoption
from pipelines.analytics.citation_intelligence import compute_citation_intelligence
from pipelines.ingestion.resolve_publications import resolve_publications

MAX_ATLAS_TOPICS = 1000
FIELD_PALETTE = {
    "computer science": "#66d9cc", "physics": "#a88aff", "mathematics": "#b7a1fa",
    "engineering": "#72a7ff", "chemistry": "#f3aa66", "biology": "#79d78e",
    "medicine": "#ff897f", "earth sciences": "#55c9b1", "environmental science": "#b1d96b",
    "materials science": "#edbd61", "social sciences": "#e985bb", "economics": "#e6d36f",
    "humanities": "#d98a9f", "unknown": "#8793a3",
}


def _year(value):
    return value if isinstance(value, int) and 1000 <= value <= 2100 else None


def build_atlas_release(source_release, max_topics=MAX_ATLAS_TOPICS):
    if not 1 <= max_topics <= MAX_ATLAS_TOPICS:
        raise ValueError(f"max_topics must be between 1 and {MAX_ATLAS_TOPICS}")
    if not isinstance(source_release, dict):
        raise TypeError("source release must be a JSON object")
    works = source_release.get("works", [])
    if not isinstance(works, list):
        raise ValueError("source release works must be a JSON array")
    canonical_works, identity_audit = resolve_publications(works)
    unique = {}
    duplicate_ids = 0
    duplicate_conflicts = 0
    for work in canonical_works:
        if not isinstance(work, dict):
            continue
        work_id = work.get("work_id") or work.get("canonical_id")
        if work_id and work_id in unique:
            duplicate_ids += 1
            duplicate_conflicts += work != unique[work_id]
            continue
        key = work_id or f"anonymous-{len(unique)}"
        unique[key] = work

    by_topic = defaultdict(list)
    year_counts = Counter()
    field_by_topic = defaultdict(Counter)
    assignment_count = 0
    valid_year_count = 0
    for work in unique.values():
        year = _year(work.get("publication_year"))
        if year is not None and year >= datetime.now(timezone.utc).year:
            year = None
        if year is not None:
            year_counts[year] += 1
            valid_year_count += 1
        name = work.get("primary_topic")
        if isinstance(name, str) and name.strip():
            name = name.strip()
            by_topic[name].append((work, year))
            assignment_count += 1
            field_by_topic[name][work.get("field") or "Unknown"] += 1

    ranked_names = sorted(by_topic, key=lambda name: (-len(by_topic[name]), name.casefold()))[:max_topics]
    grouped = defaultdict(list)
    for name in ranked_names:
        candidates = [(count, field) for field, count in field_by_topic[name].items() if field != "Unknown"]
        field = sorted(candidates, key=lambda item: (-item[0], item[1].casefold()))[0][1] if candidates else "Unknown"
        grouped[field].append(name)
    fields = sorted(grouped, key=str.casefold)
    as_of_year = datetime.now(timezone.utc).year
    trend_metrics = compute_trend_metrics(list(unique.values()), as_of_year)
    concepts, concept_coverage = extract_concept_adoption(list(unique.values()), as_of_year)
    citation_intelligence = compute_citation_intelligence(list(unique.values()), as_of_year)
    topics = []
    for fi, field in enumerate(fields):
        names = sorted(grouped[field], key=str.casefold)
        x = 8 + 84 * (fi + 0.5) / max(len(fields), 1)
        for rank, name in enumerate(names):
            assigned = by_topic[name]
            metric = trend_metrics.get(name, {})
            yearly = metric.get("history", [])
            share = len(assigned) / assignment_count if assignment_count else None
            growth = metric.get("growth")
            topics.append({
                "id": "openalex-topic-" + hashlib.sha1(name.casefold().encode()).hexdigest()[:12],
                "name": name, "field": field,
                "color": FIELD_PALETTE.get(field.casefold(), FIELD_PALETTE["unknown"]),
                "papers": len(assigned), "share": share, "growth": growth,
                "field_normalized_share": metric.get("field_normalized_share"),
                "field_history": metric.get("field_history", []),
                "age_matched_share": metric.get("age_matched_share"),
                "cohort_year_range": metric.get("cohort_year_range"),
                "x": x, "y": 8 + 84 * (rank + 0.5) / max(len(names), 1), "size": 1,
                "history": yearly,
            })

    papers = []
    for work_id, work in unique.items():
        citation_metrics = citation_intelligence["works"].get(work_id, {})
        papers.append({"id": work_id, "canonical_id": work.get("canonical_id"), "title": work.get("title"),
                       "publication_year": _year(work.get("publication_year")), "doi": work.get("doi"),
                       "primary_topic": work.get("primary_topic"), "field": work.get("field"),
                       "citation_count": work.get("cited_by_count"),
                       "type": work.get("type"), "language": work.get("language"),
                       "authors": work.get("authors"), "is_open_access": work.get("is_open_access"),
                       "referenced_works": work.get("referenced_works"),
                       "citation_metrics": citation_metrics,
                       "provenance": work.get("provenance"), "source_records": work.get("source_records")})
    total = len(unique)
    valid_ids = sum(bool(w.get("work_id")) for w in unique.values())
    years = sorted(year_counts)
    corpus = source_release.get("corpus") or "Bounded OpenAlex API acquisition; not a representative global corpus"
    return {
        "schema_version": "1.0.0",
        "release_id": source_release.get("release_id", "openalex-derived"),
        "source": source_release.get("source", "OpenAlex Works API"),
        "corpus": corpus,
        "synthetic": bool(source_release.get("synthetic", False)),
        "position_method": "Field bands; topics ordered alphabetically within field. Not semantic coordinates.",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_retrieved_at": source_release.get("retrieved_at"),
        "source_population_count_context": source_release.get("api_population_count"),
        "year_range": [years[0], years[-1]] if years else None,
        "topics": topics,
        "works": papers,
        "concepts": concepts,
        "concept_coverage": concept_coverage,
        "citation_intelligence": {key: value for key, value in citation_intelligence.items() if key != "works"},
        "coverage": {"works": total, "primary_topic_assigned": assignment_count,
                     "publication_year_known": valid_year_count, "years": years,
                     "topics_total": len(by_topic), "topics_in_atlas": len(topics),
                     "topic_cap": max_topics},
        "quality": {"duplicate_work_ids_skipped": duplicate_ids,
                    "duplicate_record_conflicts": duplicate_conflicts,
                    "topic_field_conflicts": sum(sum(field != "Unknown" for field in counts) > 1 for counts in field_by_topic.values()),
                    "work_id_coverage": valid_ids / total if total else None,
                    "publication_year_coverage": valid_year_count / total if total else None,
                    "primary_topic_coverage": assignment_count / total if total else None,
                    "doi_coverage": sum(bool(w.get("doi")) for w in unique.values()) / total if total else None,
                    "field_coverage": sum(bool(w.get("field")) for w in unique.values()) / total if total else None,
                    "abstract_coverage": sum(w.get("abstract_inverted_index") is not None for w in unique.values()) / total if total else None,
                    "author_coverage": sum(bool(w.get("authors")) for w in unique.values()) / total if total else None,
                    "citation_count_coverage": sum(w.get("cited_by_count") is not None for w in unique.values()) / total if total else None,
                    "identity_resolution": identity_audit},
        "trend_evaluation": evaluate_forward_signal(list(unique.values()), trend_metrics),
        "metric_method": {"partial_year_excluded": as_of_year,
                          "field_normalization": "Mean of annual topic share within its assigned field over the available five-year cohort.",
                          "age_normalization": "Topic share across the last five complete publication-year cohorts; cohort is unavailable with fewer than two works.",
                          "frontier_evaluation": "One-year temporal holdout with Spearman rank correlation and positive-growth precision; descriptive, not predictive certainty.",
                          "concept_extraction": concept_coverage["method"],
                          "concept_relationships": "Within-release reference-list edges are observed citations. Same-abstract term co-mentions are inferred relationships, not citation edges.",
                          "citation_intelligence": citation_intelligence["method"]},
        "notice": ("Synthetic fixture-derived release; all records and metrics are test data." if source_release.get("synthetic") else
                   "Metrics and yearly shares describe only this bounded acquired release. The API acquisition is not a representative sample; do not interpret its trend as global academic attention. The current UTC year is excluded from annual metrics."),
    }


def write_release(source_path, output_path, max_topics=MAX_ATLAS_TOPICS):
    source = json.loads(Path(source_path).read_text())
    release = build_atlas_release(source, max_topics)
    payload = (json.dumps(release, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    output_path = Path(output_path)
    manifest_path = output_path.with_suffix(output_path.suffix + ".manifest.json")
    if output_path.exists() or manifest_path.exists():
        raise FileExistsError("refusing to overwrite an existing atlas release or manifest")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output_path.parent, prefix=".atlas-", delete=False) as temp:
        temporary_path = Path(temp.name)
        temp.write(payload)
        temp.flush()
    temporary_path.replace(output_path)
    manifest = {"release_id": release["release_id"], "schema_version": release["schema_version"],
                "path": output_path.name, "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest(),
                "record_count": release["coverage"]["works"], "synthetic": release["synthetic"],
                "corpus": release["corpus"], "generated_at": release["generated_at"]}
    with tempfile.NamedTemporaryFile(dir=output_path.parent, prefix=".atlas-manifest-", mode="w", delete=False) as temp_manifest:
        temp_manifest.write(json.dumps(manifest, indent=2) + "\n")
        temp_manifest.flush()
        manifest_temp_path = Path(temp_manifest.name)
    manifest_temp_path.replace(manifest_path)
    return release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Normalized OpenAlex release JSON")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-topics", type=int, default=MAX_ATLAS_TOPICS)
    args = parser.parse_args()
    if not 1 <= args.max_topics <= MAX_ATLAS_TOPICS:
        parser.error(f"--max-topics must be between 1 and {MAX_ATLAS_TOPICS}")
    if args.output.exists() or args.output.with_suffix(args.output.suffix + ".manifest.json").exists():
        parser.error(f"refusing to overwrite existing release or manifest: {args.output}")
    release = write_release(args.input, args.output, args.max_topics)
    print(json.dumps({"release_id": release["release_id"], **release["coverage"]}, indent=2))


if __name__ == "__main__":
    main()
