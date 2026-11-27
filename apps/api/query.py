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

    parts = path.strip("/").split("/")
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
            return _page(found, query)
    return {"error": {"code": "not_found", "message": "No endpoint at this path"}}, 404
