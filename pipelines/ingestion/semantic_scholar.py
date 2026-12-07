#!/usr/bin/env python3
"""Acquire a bounded, resumable Semantic Scholar paper search release."""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from pipelines.ingestion.openalex import normalize_doi
from pipelines.ingestion.release_io import _atomic_write, ensure_new_output, metadata_coverage, write_source_release

API = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"
MAX_LIMIT = 10_000
PAGE_SIZE = 1000
CHECKPOINT_VERSION = 1
FIELDS = ",".join((
    "title", "abstract", "year", "publicationDate", "venue", "authors",
    "externalIds", "fieldsOfStudy", "s2FieldsOfStudy", "citationCount",
    "referenceCount", "openAccessPdf", "publicationTypes",
))


def normalize_paper(paper):
    """Normalize a Semantic Scholar response while retaining source identifiers."""
    if not isinstance(paper, dict) or not isinstance(paper.get("paperId"), str) or not paper["paperId"]:
        raise ValueError("paper must contain a non-empty paperId")
    authors = paper.get("authors") or []
    if not isinstance(authors, list) or not all(isinstance(item, dict) for item in authors):
        raise ValueError("authors must be an array of objects")
    fields = paper.get("fieldsOfStudy") or []
    if not isinstance(fields, list) or not all(isinstance(item, str) for item in fields):
        raise ValueError("fieldsOfStudy must be an array of strings")
    external_ids = paper.get("externalIds") or {}
    if not isinstance(external_ids, dict):
        raise ValueError("externalIds must be an object")
    for key in ("title", "venue", "publicationDate"):
        if paper.get(key) is not None and not isinstance(paper[key], str):
            raise ValueError(f"{key} must be a string or null")
    paper_id = paper["paperId"]
    year = paper.get("year")
    if year is not None and (not isinstance(year, int) or isinstance(year, bool)):
        raise ValueError("year must be an integer or null")
    if year is not None and not 1000 <= year <= 2100:
        year = None
    abstract = paper.get("abstract")
    if abstract is not None and not isinstance(abstract, str):
        raise ValueError("abstract must be a string or null")
    open_access = paper.get("openAccessPdf")
    if open_access is not None and not isinstance(open_access, dict):
        raise ValueError("openAccessPdf must be an object or null")
    publication_types = paper.get("publicationTypes") or []
    if not isinstance(publication_types, list) or not all(isinstance(item, str) for item in publication_types):
        raise ValueError("publicationTypes must be an array of strings")
    for key in ("citationCount", "referenceCount"):
        value = paper.get(key)
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
            raise ValueError(f"{key} must be a non-negative integer or null")
    return {
        "work_id": f"S2:{paper_id}",
        "doi": normalize_doi(external_ids.get("DOI")),
        "source_doi": external_ids.get("DOI"),
        "title": paper.get("title"),
        "abstract": abstract,
        "publication_date": paper.get("publicationDate"),
        "publication_year": year,
        "type": publication_types[0] if publication_types else None,
        "language": None,
        "abstract_inverted_index": None,
        "primary_topic": None,
        "field": None,
        "fields_of_study": fields,
        "authors": [{"author_id": item.get("authorId"), "name": item.get("name"), "institutions": []}
                    for item in authors],
        "referenced_works": None,
        "cited_by_count": paper.get("citationCount"),
        "reference_count": paper.get("referenceCount"),
        "venue": paper.get("venue"),
        "is_open_access": bool((open_access or {}).get("url")),
        "source_record": {key: paper.get(key) for key in (
            "paperId", "corpusId", "title", "abstract", "year", "publicationDate", "venue",
            "authors", "externalIds", "fieldsOfStudy", "s2FieldsOfStudy", "citationCount",
            "referenceCount", "openAccessPdf", "publicationTypes",
        ) if key in paper},
        "provenance": {"source": "Semantic Scholar", "source_id": paper_id},
    }


def _read_checkpoint(path, query, limit):
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"checkpoint is unreadable: {path}") from exc
    if (not isinstance(state, dict) or state.get("version") != CHECKPOINT_VERSION
            or state.get("query") != query or state.get("requested_limit") != limit
            or not isinstance(state.get("records"), list) or len(state["records"]) > limit
            or not isinstance(state.get("started_at"), str)
            or (state.get("total") is not None and (not isinstance(state["total"], int) or state["total"] < 0))
            or (state.get("next_token") is not None and not isinstance(state.get("next_token"), str))):
        raise ValueError("checkpoint data, query, or requested limit is invalid")
    return state


def _save_checkpoint(path, query, limit, records, token, started_at, total):
    _atomic_write(path, (json.dumps({
        "version": CHECKPOINT_VERSION, "query": query, "requested_limit": limit,
        "records": records, "next_token": token, "started_at": started_at, "total": total,
    }, ensure_ascii=False, separators=(",", ":")) + "\n").encode())


def _request_page(query, limit, token, api_key, retries, pause):
    params = {"query": query, "limit": min(PAGE_SIZE, limit), "fields": FIELDS}
    if token:
        params["token"] = token
    request = urllib.request.Request(
        API + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": "ResearchFrontierAtlas/0.1 (bounded metadata client)",
                 **({"x-api-key": api_key} if api_key else {})},
    )
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                page = json.load(response)
            break
        except urllib.error.HTTPError as exc:
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            if attempt == retries or exc.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"Semantic Scholar request failed with HTTP {exc.code}") from exc
            try:
                delay = min(float(retry_after), 60) if retry_after else min(2 ** attempt + pause, 30)
            except ValueError:
                delay = min(2 ** attempt + pause, 30)
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            if attempt == retries:
                raise RuntimeError(f"Semantic Scholar request failed after {retries + 1} attempts: {exc}") from exc
            time.sleep(min(2 ** attempt + pause, 30))
    if not isinstance(page, dict) or not isinstance(page.get("data"), list):
        raise RuntimeError("Semantic Scholar returned a malformed page: expected a data array")
    if page.get("token") is not None and (not isinstance(page["token"], str) or not page["token"]):
        raise RuntimeError("Semantic Scholar returned a malformed continuation token")
    if page.get("total") is not None and (not isinstance(page["total"], int)
                                           or isinstance(page["total"], bool) or page["total"] < 0):
        raise RuntimeError("Semantic Scholar returned a malformed total count")
    return page


def fetch(query, limit, api_key=None, retries=3, pause=1.0, checkpoint_path=None):
    query = query.strip() if isinstance(query, str) else ""
    if not query:
        raise ValueError("query must be a non-empty string")
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    if retries < 0 or pause < 0:
        raise ValueError("retries and pause must be non-negative")
    checkpoint_path = Path(checkpoint_path) if checkpoint_path else None
    if checkpoint_path and checkpoint_path.exists():
        state = _read_checkpoint(checkpoint_path, query, limit)
        records, token, started_at, total = state["records"], state["next_token"], state["started_at"], state["total"]
    else:
        records, token, total = [], None, None
        started_at = datetime.now(timezone.utc).isoformat()
        if checkpoint_path:
            _save_checkpoint(checkpoint_path, query, limit, records, token, started_at, total)
    seen_tokens = set()
    while len(records) < limit:
        if token and token in seen_tokens:
            raise RuntimeError("Semantic Scholar repeated a continuation token")
        if token:
            seen_tokens.add(token)
        page = _request_page(query, limit - len(records), token, api_key, retries, pause)
        total = page.get("total") if page.get("total") is not None else total
        try:
            if not all(isinstance(paper, dict) for paper in page["data"]):
                raise ValueError("data must contain paper objects")
            normalized = [normalize_paper(paper) for paper in page["data"]]
        except ValueError as exc:
            raise RuntimeError(f"Semantic Scholar returned a malformed paper: {exc}") from exc
        records.extend(normalized[:limit - len(records)])
        next_token = page.get("token")
        if checkpoint_path:
            _save_checkpoint(checkpoint_path, query, limit, records, next_token, started_at, total)
        if not page["data"] or not next_token:
            break
        token = next_token
        if pause:
            time.sleep(pause)
    if checkpoint_path and checkpoint_path.exists():
        checkpoint_path.unlink()
    return records, total, started_at


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", required=True, help="Semantic Scholar title/abstract search query")
    parser.add_argument("--limit", type=int, default=100, help=f"Maximum records (1–{MAX_LIMIT}; default 100)")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, help="Resume path (defaults to <output>.checkpoint.json)")
    args = parser.parse_args()
    if not 1 <= args.limit <= MAX_LIMIT:
        parser.error(f"--limit must be between 1 and {MAX_LIMIT}")
    try:
        ensure_new_output(args.output)
        checkpoint = args.checkpoint or args.output.with_suffix(args.output.suffix + ".checkpoint.json")
        records, total, retrieved_at = fetch(
            args.query, args.limit, os.environ.get("SEMANTIC_SCHOLAR_API_KEY"), checkpoint_path=checkpoint)
        release = {
            "release_id": "semantic-scholar-" + datetime.fromisoformat(retrieved_at).strftime("%Y%m%dT%H%M%SZ"),
            "source": "Semantic Scholar Academic Graph API",
            "source_url": API,
            "source_api_version": "graph/v1",
            "source_revision": None,
            "source_revision_note": "The live search API does not return an immutable dataset snapshot identifier.",
            "corpus": f"Semantic Scholar bulk paper search for query: {args.query.strip()}",
            "synthetic": False, "retrieved_at": retrieved_at,
            "requested_limit": args.limit, "records_returned": len(records),
            "api_population_count": total, "query": args.query.strip(),
            "license": "Semantic Scholar API license; this is not a blanket open-data license.",
            "license_url": "https://api.semanticscholar.org/license/",
            "attribution": "Attribute Semantic Scholar for public display and follow the applicable API terms.",
            "license_boundary": "The API terms grant limited access/display rights, not blanket redistribution or commercial rights; underlying work rights also apply.",
            "coverage": metadata_coverage(records),
            "topics": [], "works": records,
        }
        write_source_release(args.output, release)
    except (RuntimeError, ValueError, urllib.error.URLError) as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
