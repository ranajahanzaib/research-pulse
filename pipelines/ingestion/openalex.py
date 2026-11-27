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
    primary = work.get("primary_topic") or {}
    authorships = work.get("authorships") or []
    return {
        "work_id": work.get("id"), "doi": normalize_doi(work.get("doi")), "source_doi": work.get("doi"),
        "title": work.get("title"), "publication_date": work.get("publication_date"),
        "publication_year": work.get("publication_year"), "type": work.get("type"),
        "language": work.get("language"), "abstract_inverted_index": work.get("abstract_inverted_index"),
        "primary_topic": primary.get("display_name"),
        "field": ((primary.get("field") or {}).get("display_name")),
        "authors": [{"author_id": (a.get("author") or {}).get("id"), "name": (a.get("author") or {}).get("display_name"),
                     "institutions": [i.get("display_name") for i in a.get("institutions", []) if i.get("display_name")]} for a in authorships],
        "referenced_works": work.get("referenced_works"), "cited_by_count": work.get("cited_by_count"),
        "is_open_access": (work.get("open_access") or {}).get("is_oa"), "source_record": work,
        "provenance": {"source": "OpenAlex", "source_id": work.get("id")},
    }


def fetch(limit, mailto=None, retries=3, pause=0.8):
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    if retries < 0 or pause < 0:
        raise ValueError("retries and pause must be non-negative")
    records, cursor, total = [], "*", None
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
        meta = page.get("meta") or {}
        total = meta.get("count")
        cursor = meta.get("next_cursor")
        works = page.get("results") or []
        if not works:
            break
        records.extend(normalize_work(w) for w in works[:limit - len(records)])
        if not cursor:
            break
    return records, total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100, help=f"Maximum records (1–{MAX_LIMIT}; default 100)")
    parser.add_argument("--output", type=Path, required=True)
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
        records, population = fetch(args.limit, args.mailto)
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
