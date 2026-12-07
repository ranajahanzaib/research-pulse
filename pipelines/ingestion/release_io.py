"""Atomic JSON release and checksum sidecar helpers."""
import hashlib
import json
import os
import tempfile
from pathlib import Path


def _atomic_write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}-", delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def write_source_release(output, release, source_checksum=None):
    """Write a source release and immutable checksum manifest without overwriting."""
    output = Path(output)
    manifest_path = ensure_new_output(output)
    payload = (json.dumps(release, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    manifest = {
        "release_id": release["release_id"],
        "path": output.name,
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "source": release["source"],
        "source_revision": release.get("source_revision"),
        "source_checksum": source_checksum,
        "source_checksum_scope": release.get("source_checksum_scope"),
        "record_count": len(release["works"]),
        "requested_limit": release["requested_limit"],
        "retrieved_at": release["retrieved_at"],
        "license": release["license"],
    }
    _atomic_write(output, payload)
    _atomic_write(manifest_path, (json.dumps(manifest, indent=2) + "\n").encode())
    return manifest


def ensure_new_output(output):
    output = Path(output)
    manifest_path = output.with_suffix(output.suffix + ".manifest.json")
    if output.exists() or manifest_path.exists():
        raise ValueError(f"refusing to overwrite existing release or manifest: {output}")
    return manifest_path


def metadata_coverage(records):
    """Count present metadata values without treating missing values as zero."""
    total = len(records)
    fields = ("work_id", "title", "abstract", "publication_year", "doi", "field", "authors",
              "referenced_works", "cited_by_count")
    return {"works": total, **{
        key: {"available": sum(record.get(key) not in (None, "", []) for record in records),
              "missing": sum(record.get(key) in (None, "", []) for record in records)}
        for key in fields
    }}
