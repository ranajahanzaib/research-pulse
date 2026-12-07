#!/usr/bin/env python3
"""Bounded OpenAlex Works API snapshotter; preserves source data and provenance."""
import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://api.openalex.org/works"
MAX_LIMIT = 10_000
CHECKPOINT_VERSION = 1


def normalize_doi(value):
    """Normalize DOI URLs and prefixes while leaving unavailable DOI as None."""
    if not isinstance(value, str) or not value.strip():
        return None
    doi = urllib.parse.unquote(value.strip())
    lowered = doi.casefold()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/", "doi:"):
        if lowered.startswith(prefix):
            doi = doi[len(prefix):].strip()
            break
    return doi.rstrip(" .;,)").casefold() or None


def normalize_work(work):
    """Map documented work fields without coercing unavailable values."""
    primary = work.get("primary_topic")
    if primary is not None and not isinstance(primary, dict):
        raise ValueError("primary_topic must be an object or null")
    primary = primary or {}
    field = primary.get("field")
    if field is not None and not isinstance(field, dict):
        raise ValueError("primary_topic.field must be an object or null")
    authorships = work.get("authorships")
    if authorships is not None and (not isinstance(authorships, list)
                                    or not all(isinstance(item, dict) for item in authorships)):
        raise ValueError("authorships must be an array of objects")
    authorships = authorships or []
    open_access = work.get("open_access")
    if open_access is not None and not isinstance(open_access, dict):
        raise ValueError("open_access must be an object or null")
    for authorship in authorships:
        author = authorship.get("author")
        institutions = authorship.get("institutions")
        if author is not None and not isinstance(author, dict):
            raise ValueError("authorship.author must be an object or null")
        if institutions is not None and (not isinstance(institutions, list)
                                         or not all(isinstance(item, dict) for item in institutions)):
            raise ValueError("authorship.institutions must be an array of objects")
    return {
        "work_id": work.get("id"), "doi": normalize_doi(work.get("doi")), "source_doi": work.get("doi"),
        "title": work.get("title"), "publication_date": work.get("publication_date"),
        "publication_year": work.get("publication_year"), "type": work.get("type"),
        "language": work.get("language"), "abstract_inverted_index": work.get("abstract_inverted_index"),
        "primary_topic": primary.get("display_name"),
        "field": ((field or {}).get("display_name")),
        "authors": [{"author_id": (a.get("author") or {}).get("id"), "name": (a.get("author") or {}).get("display_name"),
                     "institutions": [i.get("display_name") for i in a.get("institutions", []) if i.get("display_name")]} for a in authorships],
        "referenced_works": work.get("referenced_works"), "cited_by_count": work.get("cited_by_count"),
        "is_open_access": (open_access or {}).get("is_oa"), "source_record": work,
        "provenance": {"source": "OpenAlex", "source_id": work.get("id")},
    }


def _write_checkpoint(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}-", delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def _read_checkpoint(path, limit):
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"checkpoint is unreadable: {path}") from exc
    records = state.get("records") if isinstance(state, dict) else None
    cursor = state.get("next_cursor") if isinstance(state, dict) else None
    total = state.get("population_count") if isinstance(state, dict) else None
    if (not isinstance(state, dict) or state.get("version") != CHECKPOINT_VERSION
            or state.get("requested_limit") != limit
            or not isinstance(records, list) or len(records) > limit
            or not all(isinstance(record, dict) for record in records)
            or not isinstance(cursor, str) or not cursor
            or (total is not None and (not isinstance(total, int) or total < 0))):
        raise ValueError("checkpoint data or requested limit is invalid")
    return records, cursor, total


def fetch(limit, mailto=None, retries=3, pause=0.8, checkpoint_path=None):
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    if retries < 0 or pause < 0:
        raise ValueError("retries and pause must be non-negative")
    checkpoint_path = Path(checkpoint_path) if checkpoint_path else None
    if checkpoint_path and checkpoint_path.exists():
        records, cursor, total = _read_checkpoint(checkpoint_path, limit)
    else:
        records, cursor, total = [], "*", None
        if checkpoint_path:
            _write_checkpoint(checkpoint_path, {
                "version": CHECKPOINT_VERSION, "requested_limit": limit,
                "records": records, "next_cursor": cursor, "population_count": total,
            })
    while len(records) < limit:
        batch = min(100, limit - len(records))
        params = {"per-page": batch, "cursor": cursor, "select": "id,doi,title,publication_date,publication_year,type,language,primary_topic,authorships,referenced_works,cited_by_count,open_access,abstract_inverted_index"}
        if mailto:
            params["mailto"] = mailto
        url = API + "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, headers={"User-Agent": "ResearchFrontierAtlas/0.1 (bounded metadata client)"})
        for attempt in range(retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    page = json.load(response)
                break
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                if attempt == retries:
                    raise RuntimeError(f"OpenAlex request failed after {retries + 1} attempts: {exc}") from exc
                time.sleep(min(2 ** attempt, 8) + pause)
        if not isinstance(page, dict) or not isinstance(page.get("meta"), dict) or not isinstance(page.get("results"), list):
            raise RuntimeError("OpenAlex returned a malformed page: expected an object with meta and results")
        meta, works = page["meta"], page["results"]
        page_total = meta.get("count")
        next_cursor = meta.get("next_cursor")
        if page_total is not None and (not isinstance(page_total, int) or page_total < 0):
            raise RuntimeError("OpenAlex returned a malformed page: meta.count must be a non-negative integer")
        if next_cursor is not None and (not isinstance(next_cursor, str) or not next_cursor):
            raise RuntimeError("OpenAlex returned a malformed page: meta.next_cursor must be a non-empty string")
        if not all(isinstance(work, dict) for work in works):
            raise RuntimeError("OpenAlex returned a malformed page: results must contain objects")
        total = page_total
        if not works:
            break
        try:
            normalized = [normalize_work(work) for work in works[:limit - len(records)]]
        except ValueError as exc:
            raise RuntimeError(f"OpenAlex returned a malformed work: {exc}") from exc
        records.extend(normalized)
        cursor = next_cursor
        if checkpoint_path:
            _write_checkpoint(checkpoint_path, {
                "version": CHECKPOINT_VERSION, "requested_limit": limit,
                "records": records, "next_cursor": cursor or "", "population_count": total,
            })
        if not cursor:
            break
    if checkpoint_path and checkpoint_path.exists():
        checkpoint_path.unlink()
    return records, total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100, help=f"Maximum records (1–{MAX_LIMIT}; default 100)")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, help="Resume state path (defaults to <output>.checkpoint.json)")
    parser.add_argument("--mailto", default=os.environ.get("OPENALEX_MAILTO"))
    args = parser.parse_args()
    if not 1 <= args.limit <= MAX_LIMIT:
        parser.error(f"--limit must be between 1 and {MAX_LIMIT}")
    if args.output.exists():
        parser.error(f"refusing to overwrite existing release: {args.output}")
    manifest_path = args.output.with_suffix(args.output.suffix + ".manifest.json")
    if manifest_path.exists():
        parser.error(f"refusing to overwrite existing manifest: {manifest_path}")
    try:
        checkpoint = args.checkpoint or args.output.with_suffix(args.output.suffix + ".checkpoint.json")
        records, population = fetch(args.limit, args.mailto, checkpoint_path=checkpoint)
    except (RuntimeError, ValueError) as exc:
        print(exc, file=sys.stderr); return 2
    release = {"release_id": "openalex-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
               "source": "OpenAlex Works API", "corpus": "Bounded API results; not a full-population denominator",
               "synthetic": False, "retrieved_at": datetime.now(timezone.utc).isoformat(),
               "requested_limit": args.limit, "records_returned": len(records), "api_population_count": population,
               "topics": [], "works": records}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(release, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=args.output.parent, prefix=".openalex-", delete=False) as f:
        temp = Path(f.name); f.write(payload); f.flush(); os.fsync(f.fileno())
    temp.replace(args.output)
    manifest = {"release_id": release["release_id"], "path": args.output.name, "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(), "record_count": len(records),
                "corpus_definition": release["corpus"], "retrieved_at": release["retrieved_at"]}
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
