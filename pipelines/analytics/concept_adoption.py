"""Extract auditable lexical concepts and release-relative adoption measures."""
from collections import Counter, defaultdict
import hashlib
import re


MIN_DOCUMENTS = 2
MIN_FIELDS = 2
MIN_YEARS = 2
MAX_CONCEPTS = 500
MAX_REPRESENTATIVE_WORKS = 6
STOPWORDS = frozenset("""
a an and are as at be been being by can could did do does for from had has have he her hers him his how i if in into is it its may might more most no nor not of on or our out over she should so than that the their them then there these they this those through to too under until up us was we were what when where which while who why will with would you your
abstract across based between both each few further including introduction methods method paper papers result results results show shown study using use used via within without
""".split())
TOKEN_RE = re.compile(r"[a-z][a-z0-9-]{1,}")


def reconstruct_abstract(index):
    """Reconstruct the ordered text from an OpenAlex inverted abstract index."""
    if not isinstance(index, dict):
        return None
    words = {}
    for token, positions in index.items():
        if not isinstance(token, str) or not isinstance(positions, list):
            continue
        for position in positions:
            if isinstance(position, int) and position >= 0:
                words.setdefault(position, token)
    return " ".join(words[position] for position in sorted(words)) or None


def _candidate_terms(text):
    tokens = [token for token in TOKEN_RE.findall(text.casefold())]
    terms = set()
    for size in (1, 2):
        for offset in range(len(tokens) - size + 1):
            phrase = tokens[offset:offset + size]
            if any(len(word) < 3 or word in STOPWORDS for word in phrase):
                continue
            terms.add(" ".join(phrase))
    return terms


def extract_concept_adoption(works, as_of_year, min_documents=MIN_DOCUMENTS,
                             min_fields=MIN_FIELDS, min_years=MIN_YEARS,
                             max_concepts=MAX_CONCEPTS):
    """Build cross-field lexical concepts from eligible abstracts.

    A concept is retained when it occurs in at least ``min_documents`` works,
    ``min_fields`` known fields, and ``min_years`` complete publication years.
    Adoption shares use abstract-covered works in the same field and year as
    their denominator. Citation flows count only direct reference-list edges
    between works inside this release. Co-mentions are separately identified as
    inferred relationships.
    """
    if min_documents < 1 or min_fields < 1 or min_years < 1:
        raise ValueError("concept thresholds must be positive integers")
    if not 1 <= max_concepts <= 5000:
        raise ValueError("max_concepts must be between 1 and 5000")

    indexed = []
    abstract_count = 0
    field_year_totals = Counter()
    known_year_count = 0
    known_field_count = 0
    release_work_by_id = {}
    for ordinal, work in enumerate(works):
        if not isinstance(work, dict):
            continue
        work_id = work.get("work_id") or work.get("id") or work.get("canonical_id") or f"anonymous-{ordinal}"
        field_value = work.get("field")
        field_value = field_value.strip() if isinstance(field_value, str) else ""
        release_work_by_id[str(work_id)] = field_value if field_value and field_value.casefold() != "unknown" else None
    release_ids = {
        str(work.get("work_id") or work.get("id") or work.get("canonical_id"))
        for work in works if isinstance(work, dict)
        and (work.get("work_id") or work.get("id") or work.get("canonical_id"))
    }
    observed_edges = {
        (str(work.get("work_id") or work.get("id") or work.get("canonical_id")), str(target_id))
        for work in works if isinstance(work, dict)
        for target_id in (work.get("referenced_works") if isinstance(work.get("referenced_works"), list) else [])
        if str(target_id) in release_ids
    }
    for ordinal, work in enumerate(works):
        if not isinstance(work, dict):
            continue
        abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
        if abstract:
            abstract_count += 1
        year = work.get("publication_year")
        year = year if isinstance(year, int) and 1000 <= year <= 2100 and year < as_of_year else None
        field = work.get("field")
        field = field.strip() if isinstance(field, str) else ""
        field = field if field and field.casefold() != "unknown" else None
        known_year_count += year is not None
        known_field_count += field is not None
        work_id = work.get("work_id") or work.get("id") or work.get("canonical_id") or f"anonymous-{ordinal}"
        item = {"id": str(work_id), "title": work.get("title"), "year": year,
                "field": field, "doi": work.get("doi"),
                "cited_by_count": work.get("cited_by_count"),
                "references": work.get("referenced_works") if isinstance(work.get("referenced_works"), list) else [],
                "terms": _candidate_terms(abstract) if abstract and year is not None and field else set()}
        if item["terms"]:
            field_year_totals[(field, year)] += 1
            indexed.append(item)
        elif abstract and year is not None and field:
            field_year_totals[(field, year)] += 1
            indexed.append(item)

    term_works = defaultdict(list)
    for item in indexed:
        for term in item["terms"]:
            term_works[term].append(item)
    eligible = []
    for term, evidence in term_works.items():
        fields = {item["field"] for item in evidence}
        years = {item["year"] for item in evidence}
        if len(evidence) >= min_documents and len(fields) >= min_fields and len(years) >= min_years:
            eligible.append((term, evidence))
    eligible.sort(key=lambda pair: (-len(pair[1]), pair[0]))
    eligible = eligible[:max_concepts]
    retained_terms = {term for term, _ in eligible}

    # Count within-release reference edges once, independently of lexical co-mentions.
    concepts = []
    for term, evidence in eligible:
        by_field_year = Counter((item["field"], item["year"]) for item in evidence)
        adoption = [{"field": field, "year": year, "works": count,
                    "cohort_works": field_year_totals[(field, year)],
                    "share": count / field_year_totals[(field, year)]}
                   for (field, year), count in sorted(by_field_year.items(), key=lambda row: (row[0][1], row[0][0].casefold()))]

        flow_counts = Counter()
        flow_sources = defaultdict(set)
        flow_targets = defaultdict(set)
        for source in evidence:
            if not source["field"]:
                continue
            for cited_id in source["references"]:
                target_field = release_work_by_id.get(str(cited_id))
                if target_field:
                    edge = (source["field"], target_field)
                    flow_counts[edge] += 1
                    flow_sources[edge].add(source["id"])
                    flow_targets[edge].add(str(cited_id))

        selected_ids = {item["id"] for item in evidence}
        co_mentions = Counter()
        for item in indexed:
            if item["id"] in selected_ids:
                for related in item["terms"] & retained_terms:
                    if related != term:
                        co_mentions[related] += 1
        related_concepts = [{"concept": related, "shared_abstracts": count,
                             "relationship_type": "inferred_abstract_co-mention"}
                            for related, count in sorted(co_mentions.items(), key=lambda row: (-row[1], row[0]))[:5]]

        representatives = []
        by_field = defaultdict(list)
        for item in sorted(evidence, key=lambda row: (row["year"], row["field"].casefold(), (row["title"] or "").casefold(), row["id"])):
            by_field[item["field"]].append(item)
        for field in sorted(by_field, key=str.casefold):
            item = by_field[field][0]
            representatives.append(item)
        used = {item["id"] for item in representatives}
        representatives.extend(item for item in sorted(evidence, key=lambda row: (row["year"], row["field"].casefold(), (row["title"] or "").casefold(), row["id"]))
                               if item["id"] not in used)
        concept_id = "concept-" + hashlib.sha1(term.encode()).hexdigest()[:12]
        concepts.append({
            "id": concept_id,
            "label": term,
            "documents": len(evidence),
            "fields": sorted({item["field"] for item in evidence}, key=str.casefold),
            "year_range": [min(item["year"] for item in evidence), max(item["year"] for item in evidence)],
            "adoption": adoption,
            "citation_flows": [{"source_field": source, "target_field": target,
                                "observed_reference_edges": count,
                                "source_works": len(flow_sources[(source, target)]),
                                "target_works": len(flow_targets[(source, target)])}
                               for (source, target), count in sorted(flow_counts.items(), key=lambda row: (-row[1], row[0]))],
            "related_concepts": related_concepts,
            "representative_works": [{key: item[key] for key in ("id", "title", "year", "field", "doi", "cited_by_count")}
                                      for item in representatives[:MAX_REPRESENTATIVE_WORKS]],
        })

    release_works = len(works)
    return concepts, {
        "release_works": release_works,
        "abstracts_available": abstract_count,
        "eligible_abstracts": len(indexed),
        "publication_year_known": known_year_count,
        "field_known": known_field_count,
        "concepts_retained": len(concepts),
        "observed_within_release_reference_edges": len(observed_edges),
        "thresholds": {"minimum_documents": min_documents, "minimum_fields": min_fields,
                       "minimum_complete_years": min_years, "maximum_concepts": max_concepts},
        "method": "Lowercase unigrams and adjacent bigrams from reconstructed abstracts; only complete-year works with known fields qualify.",
    }
