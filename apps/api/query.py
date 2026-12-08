"""Bounded, read-only query functions for versioned atlas releases."""
import base64
import binascii
from urllib.parse import unquote


def _page(items, query):
    try:
        limit = int(query.get("limit", ["50"])[0])
        cursor = query.get("cursor", [None])[0]
        offset = int(base64.urlsafe_b64decode(cursor.encode()).decode()) if cursor else 0
    except (ValueError, UnicodeError, binascii.Error):
        return {"error": {"code": "invalid_pagination", "message": "Invalid limit or cursor"}}, 400
    if not 1 <= limit <= 100 or offset < 0:
        return {"error": {"code": "invalid_pagination", "message": "Limit must be 1–100 and cursor offset non-negative"}}, 400
    page = items[offset:offset + limit]
    next_offset = offset + len(page)
    next_cursor = base64.urlsafe_b64encode(str(next_offset).encode()).decode() if next_offset < len(items) else None
    return {"items": page, "total": len(items), "next_cursor": next_cursor}, 200


def dispatch(path, query, data):
    release_id = data.get("release_id")
    if path == "/api/v1/health":
        return {"status": "ok", "service": "Research Frontier Atlas API", "release_id": release_id}, 200
    if path in ("/api/v1/releases", "/api/v1/releases/current"):
        return {"release_id": release_id, "source": data.get("source"), "corpus": data.get("corpus"),
                "synthetic": data.get("synthetic", False), "coverage": data.get("coverage"),
                "quality": data.get("quality")}, 200
    if path == "/api/v1/atlas/manifest":
        return {key: data.get(key) for key in ("schema_version", "release_id", "source", "corpus", "synthetic", "position_method", "year_range", "coverage", "quality")}, 200
    if path == "/api/v1/coverage":
        return {"release_id": release_id, "synthetic": data.get("synthetic", False), "coverage": data.get("coverage")}, 200
    if path == "/api/v1/quality":
        return {"release_id": release_id, "synthetic": data.get("synthetic", False), "quality": data.get("quality")}, 200
    if path == "/api/v1/datasets":
        return {"items": [{"release_id": release_id, "source": data.get("source"), "corpus": data.get("corpus"), "synthetic": data.get("synthetic", False)}]}, 200

    topics = data.get("topics") or []
    papers = data.get("works") or []
    concepts = data.get("concepts") or []
    citation_intelligence = data.get("citation_intelligence") or {}
    citation_meta = {"release_id": release_id, "synthetic": data.get("synthetic", False),
                     "scope": "observed within-release reference-list edges"}
    for name, values in query.items():
        if len(values) != 1 or len(values[0]) > 500:
            return {"error": {"code": "invalid_parameter", "message": f"Invalid {name} parameter"}}, 400
    if path == "/api/v1/compare":
        return {"error": {"code": "invalid_request", "message": "Comparison requires two release documents"}}, 400
    if path == "/api/v1/export":
        return {"error": {"code": "invalid_request", "message": "Export requires a format and collection"}}, 400
    if path == "/api/v1/graphs/neighborhood":
        node_id = query.get("id", [""])[0]
        try:
            depth = int(query.get("depth", ["1"])[0])
            limit = int(query.get("limit", ["100"])[0])
        except ValueError:
            return {"error": {"code": "invalid_parameter", "message": "depth and limit must be integers"}}, 400
        if not node_id or not 1 <= depth <= 3 or not 1 <= limit <= 500:
            return {"error": {"code": "invalid_parameter", "message": "id is required, depth must be 1–3, and limit must be 1–500"}}, 400
        edges = citation_intelligence.get("edges", [])
        seen, frontier, selected = {node_id}, {node_id}, []
        for _ in range(depth):
            next_frontier = set()
            for edge in edges:
                source, target = edge.get("source_id"), edge.get("target_id")
                if source in frontier and target not in seen or target in frontier and source not in seen:
                    selected.append(edge)
                    paper_ids = {paper.get("id") for paper in papers}
                    next_frontier.update(({source, target} & paper_ids) - seen)
            seen.update(next_frontier)
            frontier = next_frontier
            if not frontier or len(selected) >= limit:
                break
        selected = selected[:limit]
        return {**citation_meta, "root_id": node_id, "depth": depth, "nodes": sorted(seen), "edges": selected}, 200
    if path == "/api/v1/citations/coverage":
        return {**citation_meta, "coverage": citation_intelligence.get("coverage")}, 200
    if path == "/api/v1/citations/flows":
        result, status = _page(citation_intelligence.get("citation_flows", []), query)
        result.update(citation_meta)
        return result, status
    if path == "/api/v1/citations/attention-gap":
        result, status = _page(citation_intelligence.get("attention_gap", []), query)
        result.update(citation_meta)
        return result, status
    if path == "/api/v1/citations/edges":
        result, status = _page(citation_intelligence.get("edges", []), query)
        result.update(citation_meta)
        return result, status
    if path == "/api/v1/concepts":
        search = query.get("q", [""])[0].casefold()
        field = query.get("field", [""])[0].casefold()
        found = [concept for concept in concepts
                 if search in concept.get("label", "").casefold()
                 and (not field or any(value.casefold() == field for value in concept.get("fields", [])))]
        found.sort(key=lambda concept: (-int(concept.get("documents") or 0), concept.get("label", "").casefold()))
        result, status = _page(found, query)
        result.update({"release_id": release_id, "synthetic": data.get("synthetic", False),
                       "source": data.get("source"), "corpus": data.get("corpus"),
                       "coverage": data.get("concept_coverage"),
                       "method": data.get("metric_method", {}).get("concept_extraction")})
        return result, status
    if path == "/api/v1/topics":
        search = query.get("q", [""])[0].casefold()
        field = query.get("field", [""])[0].casefold()
        found = [t for t in topics if search in t.get("name", "").casefold() and (not field or t.get("field", "").casefold() == field)]
        found.sort(key=lambda t: (-int(t.get("papers") or 0), t.get("name", "").casefold()))
        result, status = _page(found, query)
        result.update({"release_id": release_id, "synthetic": data.get("synthetic", False)})
        return result, status
    if path == "/api/v1/frontiers":
        found = [t for t in topics if t.get("growth") is not None]
        found.sort(key=lambda t: (-float(t["growth"]), t.get("name", "").casefold()))
        result, status = _page(found, query)
        result.update({"release_id": release_id, "synthetic": data.get("synthetic", False),
                       "notice": data.get("notice", "Frontier order is derived from release-relative measures.")})
        return result, status
    if path == "/api/v1/search":
        search = query.get("q", [""])[0].casefold()
        found_topics = [t for t in topics if search and search in t.get("name", "").casefold()]
        found_papers = [p for p in papers if search and search in (p.get("title") or "").casefold()]
        results = [{"type": "topic", "id": t.get("id"), "label": t.get("name"), "field": t.get("field")} for t in found_topics]
        results += [{"type": "paper", "id": p.get("id"), "label": p.get("title"), "publication_year": p.get("publication_year")} for p in found_papers]
        return _page(results, query)
    if path == "/api/v1/papers":
        search = query.get("q", [""])[0].casefold()
        field = query.get("field", [""])[0].casefold()
        found = [paper for paper in papers
                 if search in (paper.get("title") or "").casefold()
                 and (not field or str(paper.get("field") or "").casefold() == field)]
        found.sort(key=lambda paper: (-(paper.get("publication_year") or 0), paper.get("id", "")))
        return _page(found, query)

    parts = path.strip("/").split("/")
    if len(parts) >= 4 and parts[:3] == ["api", "v1", "concepts"]:
        concept_id = unquote(parts[3])
        concept = next((item for item in concepts if item.get("id") == concept_id), None)
        if concept is None:
            return {"error": {"code": "not_found", "message": "Concept not found in this release"}}, 404
        metadata = {"release_id": release_id, "synthetic": data.get("synthetic", False),
                    "source": data.get("source"), "corpus": data.get("corpus"),
                    "coverage": data.get("concept_coverage")}
        if len(parts) == 4:
            return {**metadata, "concept": concept}, 200
        if len(parts) == 5 and parts[4] == "adoption":
            result, status = _page(concept.get("adoption", []), query)
            result.update({**metadata, "concept_id": concept_id,
                           "denominator": "abstract-covered works in the same field and publication year"})
            return result, status
        if len(parts) == 5 and parts[4] == "citations":
            result, status = _page(concept.get("citation_flows", []), query)
            result.update({**metadata, "concept_id": concept_id,
                           "relation_type": "observed_reference_list_edges_within_release"})
            return result, status
        if len(parts) == 5 and parts[4] == "related":
            result, status = _page(concept.get("related_concepts", []), query)
            result.update({**metadata, "concept_id": concept_id,
                           "relation_type": "inferred_same_abstract_co-mention"})
            return result, status
        if len(parts) == 5 and parts[4] == "works":
            result, status = _page(concept.get("representative_works", []), query)
            result.update({**metadata, "concept_id": concept_id})
            return result, status
    if len(parts) >= 4 and parts[:3] == ["api", "v1", "topics"]:
        topic_id = unquote(parts[3])
        topic = next((t for t in topics if t.get("id") == topic_id), None)
        if topic is None:
            return {"error": {"code": "not_found", "message": "Topic not found in this release"}}, 404
        if len(parts) == 4:
            return {"release_id": release_id, "synthetic": data.get("synthetic", False), "topic": topic}, 200
        if len(parts) == 5 and parts[4] == "history":
            return {"release_id": release_id, "topic_id": topic_id, "items": topic.get("history", []),
                    "notice": data.get("notice")}, 200
        if len(parts) == 5 and parts[4] == "papers":
            found = [p for p in papers if p.get("primary_topic") == topic.get("name")]
            return _page(found, query)
    if len(parts) >= 4 and parts[:3] == ["api", "v1", "papers"]:
        paper_id = unquote(parts[3])
        paper = next((p for p in papers if p.get("id") == paper_id), None)
        if paper is None:
            return {"error": {"code": "not_found", "message": "Paper not found in this release"}}, 404
        if len(parts) == 4:
            return {"release_id": release_id, "synthetic": data.get("synthetic", False), "paper": paper}, 200
        if len(parts) == 5 and parts[4] == "references":
            result, status = _page(paper.get("referenced_works") or [], query)
            result.update({"release_id": release_id, "paper_id": paper_id})
            return result, status
        if len(parts) == 5 and parts[4] == "citations":
            found = [p for p in papers if paper_id in (p.get("referenced_works") or [])]
            result, status = _page(found, query)
            result.update(citation_meta)
            return result, status
        if len(parts) == 5 and parts[4] == "neighborhood":
            connected = [edge for edge in citation_intelligence.get("edges", [])
                         if edge.get("source_id") == paper_id or edge.get("target_id") == paper_id]
            result, status = _page(connected, query)
            result.update({**citation_meta, "paper_id": paper_id})
            return result, status
    return {"error": {"code": "not_found", "message": "No endpoint at this path"}}, 404
