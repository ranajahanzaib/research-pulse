#!/usr/bin/env python3
"""Read a bounded, resumable metadata sample from a pinned peS2o V3 shard."""
import argparse
import hashlib
import importlib
import io
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from pipelines.ingestion.release_io import _atomic_write, ensure_new_output, metadata_coverage, write_source_release

MAX_LIMIT = 10_000
CHECKPOINT_VERSION = 1
REVISION_RE = re.compile(r"^[0-9a-f]{7,40}$")
VERSION_RE = re.compile(r"^(?:pes2o[ _-]*)?v?3(?:\.0)?$", re.IGNORECASE)


def _open_zstd(path):
    try:
        zstd = importlib.import_module("zstandard")
    except ImportError:
        try:
            zstd = importlib.import_module("compression.zstd")
        except ImportError as exc:
            raise RuntimeError("Zstandard input requires Python 3.14+ or the zstandard package") from exc
        return zstd.open(path, "rb")
    source = Path(path).open("rb")
    reader = zstd.ZstdDecompressor().stream_reader(source, read_across_frames=True)
    return io.BufferedReader(reader)


def _year(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if re.fullmatch(r"\d{4}", value):
        pass
    elif re.fullmatch(r"\d{4}-\d{2}", value):
        datetime.strptime(value, "%Y-%m")
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        date.fromisoformat(value)
    else:
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("record.created must be an ISO year, month, date, or timestamp") from exc
    match = re.match(r"^(\d{4})", value)
    if not match:
        return None
    year = int(match.group(1))
    return year if 1000 <= year <= 2100 else None


def normalize_record(record):
    """Normalize peS2o's documented id/date/source/version fields without text."""
    if not isinstance(record, dict):
        raise ValueError("record must be an object")
    paper_id = record.get("id")
    if not isinstance(paper_id, str) or not paper_id.strip():
        raise ValueError("record.id must be a non-empty Semantic Scholar corpus ID")
    version = record.get("version")
    if not (isinstance(version, str) and VERSION_RE.fullmatch(version.strip())
            or isinstance(version, int) and not isinstance(version, bool) and version == 3):
        raise ValueError("record.version must identify peS2o V3")
    created = record.get("created")
    added = record.get("added")
    source_kind = record.get("source")
    if created is not None and not isinstance(created, str):
        raise ValueError("record.created must be a string or null")
    if added is not None and not isinstance(added, str):
        raise ValueError("record.added must be a string or null")
    if added is not None:
        try:
            date.fromisoformat(added.strip())
        except ValueError:
            try:
                datetime.fromisoformat(added.strip().replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError("record.added must be an ISO date or timestamp") from exc
    if record.get("text") is not None and not isinstance(record["text"], str):
        raise ValueError("record.text must be a string or null")
    if source_kind is not None and source_kind not in {"s2orc", "s2ag"}:
        raise ValueError("record.source must be s2orc, s2ag, or null")
    return {
        "work_id": f"S2:{paper_id.strip()}", "doi": None, "source_doi": None,
        "title": None, "abstract": None, "publication_date": created,
        "publication_year": _year(created), "type": None, "language": None,
        "abstract_inverted_index": None, "primary_topic": None, "field": None,
        "authors": [], "referenced_works": None, "cited_by_count": None,
        "source_record": {"id": paper_id.strip(), "created": created, "added": added,
                          "source": source_kind, "version": version},
        "provenance": {"source": "peS2o V3", "source_id": paper_id.strip(),
                       "dataset_revision": None, "record_source": source_kind},
    }


def _load_checkpoint(path, source_path, revision, limit, file_stat):
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"checkpoint is unreadable: {path}") from exc
    expected = {"version": CHECKPOINT_VERSION, "input_name": source_path.name,
                "input_size": file_stat.st_size, "input_mtime_ns": file_stat.st_mtime_ns,
                "dataset_revision": revision, "requested_limit": limit}
    if (not isinstance(state, dict) or any(state.get(key) != value for key, value in expected.items())
            or not isinstance(state.get("records"), list) or len(state["records"]) > limit
            or not isinstance(state.get("processed_lines"), int) or state["processed_lines"] < 0):
        raise ValueError("checkpoint does not match the input shard, revision, or requested limit")
    return state


def _save_checkpoint(path, source_path, revision, limit, file_stat, records, processed_lines):
    state = {"version": CHECKPOINT_VERSION, "input_name": source_path.name,
             "input_size": file_stat.st_size, "input_mtime_ns": file_stat.st_mtime_ns,
             "dataset_revision": revision, "requested_limit": limit,
             "records": records, "processed_lines": processed_lines}
    _atomic_write(path, (json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n").encode())


def read_shard(path, revision, limit, checkpoint_path=None, checkpoint_every=100):
    """Stream JSONL records from a .zst shard, resume safely, and hash acquired bytes."""
    path = Path(path)
    if not REVISION_RE.fullmatch(revision):
        raise ValueError("revision must be a pinned 7–40 character lowercase hexadecimal commit")
    if not path.is_file() or path.suffix != ".zst":
        raise ValueError("input must be an existing .zst shard")
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    if checkpoint_every < 1:
        raise ValueError("checkpoint_every must be positive")
    file_stat = path.stat()
    checkpoint_path = Path(checkpoint_path) if checkpoint_path else None
    if checkpoint_path and checkpoint_path.exists():
        state = _load_checkpoint(checkpoint_path, path, revision, limit, file_stat)
        records, skip_lines = state["records"], state["processed_lines"]
    else:
        records, skip_lines = [], 0
        if checkpoint_path:
            _save_checkpoint(checkpoint_path, path, revision, limit, file_stat, records, skip_lines)

    digest = hashlib.sha256()
    processed_lines = 0
    try:
        with _open_zstd(path) as stream:
            while True:
                raw_line = stream.readline()
                if not raw_line:
                    break
                processed_lines += 1
                digest.update(raw_line)
                if processed_lines <= skip_lines:
                    continue
                if not raw_line.strip():
                    continue
                try:
                    record = json.loads(raw_line)
                    normalized = normalize_record(record)
                except (json.JSONDecodeError, ValueError) as exc:
                    raise RuntimeError(f"invalid peS2o record at line {processed_lines}: {exc}") from exc
                normalized["provenance"]["dataset_revision"] = revision
                records.append(normalized)
                if checkpoint_path and len(records) % checkpoint_every == 0:
                    _save_checkpoint(checkpoint_path, path, revision, limit, file_stat, records, processed_lines)
                if len(records) >= limit:
                    break
    except OSError as exc:
        raise RuntimeError(f"could not read peS2o Zstandard shard: {exc}") from exc
    if checkpoint_path and checkpoint_path.exists():
        checkpoint_path.unlink()
    return records, digest.hexdigest(), processed_lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Downloaded peS2o V3 JSONL .zst shard")
    parser.add_argument("--revision", required=True, help="Pinned 7–40 character Hugging Face commit SHA")
    parser.add_argument("--limit", type=int, default=100, help=f"Maximum records (1–{MAX_LIMIT}; default 100)")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, help="Resume path (defaults to <output>.checkpoint.json)")
    parser.add_argument("--checkpoint-every", type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.limit <= MAX_LIMIT:
        parser.error(f"--limit must be between 1 and {MAX_LIMIT}")
    try:
        ensure_new_output(args.output)
        checkpoint = args.checkpoint or args.output.with_suffix(args.output.suffix + ".checkpoint.json")
        records, input_checksum, lines_read = read_shard(
            args.input, args.revision, args.limit, checkpoint, args.checkpoint_every)
        retrieved_at = datetime.now(timezone.utc).isoformat()
        release = {
            "release_id": "pes2o-v3-" + retrieved_at.replace(":", "").replace("-", "").split(".")[0],
            "source": "peS2o V3", "source_url": f"https://huggingface.co/datasets/allenai/peS2o/tree/{args.revision}/data/v3",
            "source_revision": args.revision,
            "corpus": "Bounded metadata-only prefix from one pinned peS2o V3 shard; not a corpus-wide sample.",
            "synthetic": False, "retrieved_at": retrieved_at,
            "requested_limit": args.limit, "records_returned": len(records),
            "source_lines_read": lines_read, "source_shard": args.input.name,
            "source_checksum_scope": "SHA-256 of the decompressed JSONL prefix consumed for this bounded release.",
            "license": "ODC-BY; attribution to the dataset is required. Underlying paper rights remain separate.",
            "license_url": "https://huggingface.co/datasets/allenai/peS2o",
            "attribution": "peS2o dataset by Luca Soldaini and Kyle Lo; cite the dataset card.",
            "content_policy": "Full-text text is not copied into the release; only identifiers and dated source metadata are retained.",
            "coverage": metadata_coverage(records),
            "topics": [], "works": records,
        }
        write_source_release(args.output, release, source_checksum=input_checksum)
    except (RuntimeError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
