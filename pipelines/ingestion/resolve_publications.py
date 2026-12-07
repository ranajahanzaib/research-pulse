"""Conservatively merge publication records from heterogeneous sources."""
from collections import defaultdict
from pipelines.ingestion.openalex import normalize_doi


def resolve_publications(records):
    """Return canonical works and an audit; only normalized DOI causes cross-source merge.

    Source IDs are namespaced, so identical IDs from different providers never
    collide. DOI collisions are merged only when normalized titles and years do
    not conflict. Conflicting DOI records remain separate and are flagged.
    """
    groups = []
    doi_groups = defaultdict(list)
    missing_doi = 0
    for record in records:
        if not isinstance(record, dict):
            continue
        provenance = record.get("provenance") or {}
        source = str(provenance.get("source") or record.get("source") or "unknown").strip().casefold()
        source_id = provenance.get("source_id") or record.get("work_id") or record.get("id")
        doi = normalize_doi(record.get("doi") or record.get("source_doi"))
        item = {"record": record, "source": source, "source_id": source_id, "doi": doi}
        if doi:
            doi_groups[doi].append(item)
        else:
            missing_doi += 1
            groups.append([item])

    conflicts = []
    for doi, items in doi_groups.items():
        # Partition records whose high-confidence metadata is incompatible.
        partitions = []
        for item in items:
            record = item["record"]
            title = " ".join(str(record.get("title") or "").casefold().split()) or None
            year = record.get("publication_year")
            compatible = next((group for group in partitions if all(
                (not title or not member["title"] or title == member["title"])
                and (not year or not member["year"] or year == member["year"])
                for member in group)), None)
            if compatible is None:
                partitions.append([])
                compatible = partitions[-1]
            compatible.append({**item, "title": title, "year": year})
        if len(partitions) > 1:
            conflicts.append({"doi": doi, "source_ids": [f"{i['source']}:{i['source_id']}" for i in items]})
        groups.extend([[{k: v for k, v in member.items() if k in ("record", "source", "source_id", "doi")} for member in part] for part in partitions])

    canonical, unmatched, value_conflicts = [], 0, []
    for index, group in enumerate(groups):
        # Deterministic source order and source ID for stable canonical IDs.
        group.sort(key=lambda item: (item["source"], str(item["source_id"] or "")))
        sources = []
        for item in group:
            if item["source"] not in sources:
                sources.append(item["source"])
        if len(sources) < 2:
            unmatched += 1
        merged = {}
        conflicting_fields = {}
        for key in {key for item in group for key in item["record"]}:
            values = []
            for item in group:
                value = item["record"].get(key)
                if value not in (None, "", []):
                    encoded = repr(value)
                    if all(existing["value"] != encoded for existing in values):
                        values.append({"source": item["source"], "source_id": item["source_id"], "value": encoded})
            if len(values) > 1:
                conflicting_fields[key] = values
        if conflicting_fields:
            value_conflicts.append({"canonical_id": group[0]["doi"] or f"{group[0]['source']}:{group[0]['source_id']}",
                                    "fields": conflicting_fields})
        for item in group:
            for key, value in item["record"].items():
                if key not in merged or merged[key] is None or merged[key] == "" or merged[key] == []:
                    merged[key] = value
        merged["canonical_id"] = ("doi:" + group[0]["doi"] if group[0]["doi"] and len(group) > 1
                                  else f"{group[0]['source']}:{group[0]['source_id'] or index}")
        merged["source_records"] = [{"source": i["source"], "source_id": i["source_id"],
                                      "record": i["record"]} for i in group]
        merged["provenance"] = {"sources": sources, "source_records": merged["source_records"]}
        canonical.append(merged)
    source_id_count = sum(bool((r.get("provenance") or {}).get("source_id") or r.get("work_id") or r.get("id"))
                          for r in records if isinstance(r, dict))
    audit = {"input_records": len(records), "canonical_records": len(canonical),
             "merged_records": len(records) - len(canonical), "records_without_doi": missing_doi,
             "unmatched_records": unmatched, "doi_conflicts": conflicts,
             "value_conflicts": value_conflicts,
             "doi_coverage": (len(records) - missing_doi) / len(records) if records else None,
             "source_id_coverage": source_id_count / len(records) if records else None}
    return canonical, audit
