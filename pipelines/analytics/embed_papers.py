"""Create resumable SPECTER2 paper vectors and cosine HNSW indexes."""
import argparse
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
import math
import os
import tempfile
from pathlib import Path

MODEL_ID = "allenai/specter2_base"
MODEL_REVISION = "3447645e1def9117997203454fa4495937bfbd83"
ADAPTER_ID = "allenai/specter2"
ADAPTER_REVISION = "2081559630a80fc5851d8f798a05ba81e9468089"
CHECKPOINT_VERSION = 1
MAX_BATCH_SIZE = 64
MAX_DOCUMENTS = 10_000
MAX_SEQUENCE_LENGTH = 512


def _abstract_text(work):
    value = work.get("abstract")
    if isinstance(value, str):
        return value.strip()
    inverted = work.get("abstract_inverted_index")
    if not isinstance(inverted, dict):
        for record in work.get("source_records") or []:
            if not isinstance(record, dict):
                continue
            value = (record.get("record") or {}).get("abstract")
            if isinstance(value, str):
                return value.strip()
            inverted = (record.get("record") or {}).get("abstract_inverted_index")
            if isinstance(inverted, dict):
                break
    if not isinstance(inverted, dict):
        return ""
    positioned = []
    for token, positions in inverted.items():
        if isinstance(token, str) and isinstance(positions, list):
            positioned.extend((position, token) for position in positions if isinstance(position, int) and position >= 0)
    positioned.sort()
    return " ".join(token for _, token in positioned)


def prepare_documents(source_release):
    if not isinstance(source_release, dict):
        raise ValueError("source release must be a JSON object")
    works = source_release.get("works")
    if not isinstance(works, list):
        raise ValueError("source release must contain a works array")
    documents, seen = [], set()
    for work in works:
        if not isinstance(work, dict):
            raise ValueError("every source work must be an object")
        work_id = work.get("work_id") or work.get("canonical_id") or work.get("id")
        title = work.get("title")
        if not isinstance(work_id, str) or not work_id.strip():
            raise ValueError("every embedded work must have a stable work ID")
        if work_id in seen:
            raise ValueError(f"duplicate work ID in source release: {work_id}")
        seen.add(work_id)
        if not isinstance(title, str) or not title.strip():
            continue
        abstract = _abstract_text(work)
        text = f"{title.strip()} [SEP] {abstract}"
        documents.append({"id": work_id, "text": text, "input_sha256": hashlib.sha256(text.encode()).hexdigest(),
                          "title": title.strip(), "publication_year": work.get("publication_year"),
                          "primary_topic": work.get("primary_topic"), "field": work.get("field"),
                          "doi": work.get("doi"), "has_abstract": bool(abstract)})
    if not documents:
        raise ValueError("source release contains no works with a title")
    return documents


def validate_embeddings(vectors, expected_count, dimension=None):
    if len(vectors) != expected_count or expected_count == 0:
        raise ValueError("embedding batch count does not match the requested documents")
    dimension = dimension or (len(vectors[0]) if vectors else 0)
    if dimension == 0:
        raise ValueError("embedding dimension must be positive")
    for vector in vectors:
        if len(vector) != dimension or any(not math.isfinite(float(value)) for value in vector):
            raise ValueError("embedding vectors must have one finite, consistent dimension")
        norm = math.sqrt(sum(float(value) ** 2 for value in vector))
        if not math.isclose(norm, 1.0, rel_tol=1e-3, abs_tol=1e-3):
            raise ValueError("embedding vectors must be L2 normalized")
    return dimension


def _source_fingerprint(source_path):
    digest = hashlib.sha256()
    with Path(source_path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _checkpoint_header(source_release, source_sha256, device):
    return {"checkpoint_version": CHECKPOINT_VERSION, "release_id": source_release.get("release_id"),
            "source_sha256": source_sha256, "model_id": MODEL_ID, "model_revision": MODEL_REVISION,
            "adapter_id": ADAPTER_ID, "adapter_revision": ADAPTER_REVISION,
            "max_sequence_length": MAX_SEQUENCE_LENGTH, "pooling": "first_token", "normalization": "l2",
            "device": device, "software_versions": _software_versions()}


def _load_checkpoint(path, header, documents):
    if not path.exists():
        return {}
    raw_lines = path.read_bytes().splitlines(keepends=True)
    if not raw_lines:
        raise ValueError("embedding checkpoint is empty")
    try:
        first = raw_lines[0].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("embedding checkpoint header is malformed") from exc
    try:
        saved_header = json.loads(first)
    except json.JSONDecodeError as exc:
        raise ValueError("embedding checkpoint header is malformed") from exc
    if saved_header != header:
        raise ValueError("checkpoint does not match the input release and pinned model revisions")
    if not raw_lines[0].endswith(b"\n"):
        path.write_bytes((json.dumps(header, separators=(",", ":")) + "\n").encode())
        return {}
    expected = {doc["id"]: doc for doc in documents}
    completed = {}
    valid_lines = [raw_lines[0]]
    for index, raw_line in enumerate(raw_lines[1:], start=1):
        is_last = index == len(raw_lines) - 1
        try:
            line = raw_line.decode("utf-8")
            record = json.loads(line)
        except (UnicodeDecodeError, json.JSONDecodeError):
            if is_last and not raw_line.endswith(b"\n"):
                break
            raise ValueError("embedding checkpoint contains a malformed completed record")
        if not isinstance(record, dict):
            raise ValueError("embedding checkpoint contains a non-object record")
        work_id = record.get("id")
        if work_id not in expected or record.get("input_sha256") != expected[work_id]["input_sha256"]:
            raise ValueError("checkpoint contains an unknown work or changed title/abstract input")
        if work_id in completed:
            raise ValueError("checkpoint contains duplicate work IDs")
        validate_embeddings([record.get("vector", [])], 1)
        completed[work_id] = record
        valid_lines.append(raw_line)
    if len(valid_lines) != len(raw_lines):
        path.write_bytes(b"".join(valid_lines))
    return completed


def _load_specter2(device):
    try:
        import hnswlib  # noqa: F401
        import numpy  # noqa: F401
        import torch
        from adapters import AutoAdapterModel
        from transformers import AutoTokenizer
    except ImportError as exc:
        raise RuntimeError("install requirements-embeddings.txt to run the SPECTER2 pipeline") from exc
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, revision=MODEL_REVISION)
    model = AutoAdapterModel.from_pretrained(MODEL_ID, revision=MODEL_REVISION)
    model.load_adapter(ADAPTER_ID, source="hf", version=ADAPTER_REVISION, set_active=True)
    model.to(device)
    model.eval()

    def encode(texts):
        batch = tokenizer(texts, padding=True, truncation=True, max_length=MAX_SEQUENCE_LENGTH,
                          return_tensors="pt", return_token_type_ids=False)
        batch = {key: value.to(device) for key, value in batch.items()}
        with torch.inference_mode():
            output = model(**batch).last_hidden_state[:, 0, :]
            output = torch.nn.functional.normalize(output, p=2, dim=1)
        return output.cpu().tolist()
    return encode


def _write_jsonl_atomic(path, header, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=f".{path.name}-", delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(json.dumps(header, separators=(",", ":")) + "\n")
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def _atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=f".{path.name}-", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def _software_versions():
    packages = ("adapters", "hnswlib", "numpy", "torch", "transformers")
    versions = {}
    for package in packages:
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = None
    return versions


def _artifact_checksums(directory):
    artifacts = {}
    for path in sorted(Path(directory).iterdir()):
        if not path.is_file() or path.name == "manifest.json":
            continue
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        artifacts[path.name] = {"bytes": path.stat().st_size, "sha256": digest.hexdigest()}
    return artifacts


def build_hnsw_indexes(records, output_dir, ef_construction=200, m=16):
    try:
        import hnswlib
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("install requirements-embeddings.txt to build the HNSW indexes") from exc
    vectors = [record["vector"] for record in records]
    dimension = validate_embeddings(vectors, len(records))
    if len(records) < 2:
        raise ValueError("at least two embedded works are required to build retrieval indexes")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    papers = hnswlib.Index(space="cosine", dim=dimension)
    papers.init_index(max_elements=len(records), ef_construction=ef_construction, M=m, random_seed=100)
    papers.add_items(np.asarray(vectors, dtype=np.float32), np.arange(len(records)))
    papers.set_ef(min(max(50, 10), len(records)))
    for probe in sorted({0, len(records) // 2, len(records) - 1}):
        probe_k = min(5, len(records))
        labels, distances = papers.knn_query(np.asarray([vectors[probe]], dtype=np.float32), k=probe_k)
        matches = [float(distance) for label, distance in zip(labels[0], distances[0]) if int(label) == probe]
        if not matches or min(matches) > 1e-4:
            raise ValueError("paper HNSW self-retrieval quality check failed")
    papers.save_index(str(output_dir / "papers.hnsw"))
    paper_labels = [{"label": index, "id": record["id"], "title": record["title"],
                     "publication_year": record.get("publication_year"), "primary_topic": record.get("primary_topic"),
                     "field": record.get("field"), "doi": record.get("doi")} for index, record in enumerate(records)]
    _atomic_json(output_dir / "paper_labels.json", paper_labels)

    topics = {}
    for index, record in enumerate(records):
        topic = record.get("primary_topic")
        if isinstance(topic, str) and topic.strip():
            topics.setdefault(topic.strip(), []).append(vectors[index])
    topic_records = []
    for topic in sorted(topics, key=str.casefold):
        centroid = np.mean(np.asarray(topics[topic], dtype=np.float32), axis=0)
        norm = float(np.linalg.norm(centroid))
        if norm > 0 and np.isfinite(centroid).all():
            topic_records.append({"id": topic, "vector": (centroid / norm).tolist(), "papers": len(topics[topic])})
    if topic_records:
        topic_index = hnswlib.Index(space="cosine", dim=dimension)
        topic_index.init_index(max_elements=len(topic_records), ef_construction=ef_construction, M=m, random_seed=100)
        topic_index.add_items(np.asarray([item["vector"] for item in topic_records], dtype=np.float32),
                              np.arange(len(topic_records)))
        topic_index.set_ef(min(max(50, 10), len(topic_records)))
        topic_k = min(5, len(topic_records))
        topic_labels_probe, topic_distances_probe = topic_index.knn_query(
            np.asarray([topic_records[0]["vector"]], dtype=np.float32), k=topic_k)
        topic_matches = [float(distance) for label, distance in zip(topic_labels_probe[0], topic_distances_probe[0])
                         if int(label) == 0]
        if not topic_matches or min(topic_matches) > 1e-4:
            raise ValueError("topic HNSW self-retrieval quality check failed")
        topic_index.save_index(str(output_dir / "topics.hnsw"))
        _atomic_json(output_dir / "topic_labels.json", [{"label": i, "id": item["id"], "papers": item["papers"]}
                                                        for i, item in enumerate(topic_records)])
    return {"dimension": dimension, "paper_index_count": len(records), "topic_index_count": len(topic_records),
            "index": "hnswlib cosine", "m": m, "ef_construction": ef_construction,
            "random_seed": 100, "topic_vectors": "normalized mean of member paper vectors"}


def run_embedding_pipeline(source_path, output_dir, batch_size=16, checkpoint_every=256,
                           max_works=MAX_DOCUMENTS, device="cpu", encoder=None):
    if not 1 <= batch_size <= MAX_BATCH_SIZE:
        raise ValueError(f"batch_size must be between 1 and {MAX_BATCH_SIZE}")
    if checkpoint_every < batch_size:
        raise ValueError("checkpoint_every must be at least the batch size")
    if not 1 <= max_works <= MAX_DOCUMENTS:
        raise ValueError(f"max_works must be between 1 and {MAX_DOCUMENTS}")
    source_path, output_dir = Path(source_path), Path(output_dir)
    checkpoint = output_dir / "embeddings.checkpoint.jsonl"
    if output_dir.exists():
        entries = list(output_dir.iterdir())
        if (output_dir / "manifest.json").exists():
            raise FileExistsError(f"refusing to overwrite completed embedding artifacts in {output_dir}")
        allowed = {"embeddings.checkpoint.jsonl", "embeddings.jsonl", "papers.hnsw", "paper_labels.json",
                   "topics.hnsw", "topic_labels.json"}
        conflicting = [item.name for item in entries
                       if item.name not in allowed or (item.name != checkpoint.name and not item.is_file())]
        if conflicting:
            raise FileExistsError(f"refusing to overwrite embedding artifacts in {output_dir}: {', '.join(conflicting)}")
        partial = [item for item in entries if item.name != checkpoint.name]
        if partial and not checkpoint.exists():
            raise FileExistsError(f"refusing to overwrite partial embedding artifacts in {output_dir}")
        for item in partial:
            if item.is_file():
                item.unlink()
    release = json.loads(source_path.read_text(encoding="utf-8"))
    documents = prepare_documents(release)[:max_works]
    source_sha256 = _source_fingerprint(source_path)
    header = _checkpoint_header(release, source_sha256, device)
    output_dir.mkdir(parents=True, exist_ok=True)
    completed = _load_checkpoint(checkpoint, header, documents)
    pending = [doc for doc in documents if doc["id"] not in completed]
    if pending and encoder is None:
        encoder = _load_specter2(device)
    checkpoint_existed = checkpoint.exists()
    records_since_checkpoint = 0
    with checkpoint.open("a", encoding="utf-8") as stream:
        if not checkpoint_existed:
            stream.write(json.dumps(header, separators=(",", ":")) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        for start in range(0, len(pending), batch_size):
            batch = pending[start:start + batch_size]
            vectors = encoder([doc["text"] for doc in batch])
            dimension = validate_embeddings(vectors, len(batch))
            if completed and len(completed[next(iter(completed))]["vector"]) != dimension:
                raise ValueError("embedding dimension differs from the existing checkpoint")
            for doc, vector in zip(batch, vectors):
                record = {key: value for key, value in doc.items() if key != "text"}
                record["vector"] = [float(value) for value in vector]
                stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                completed[doc["id"]] = record
            stream.flush()
            records_since_checkpoint += len(batch)
            if records_since_checkpoint >= checkpoint_every or start + batch_size >= len(pending):
                os.fsync(stream.fileno())
                records_since_checkpoint = 0
    ordered_records = [completed[doc["id"]] for doc in documents]
    dimension = validate_embeddings([record["vector"] for record in ordered_records], len(ordered_records))
    if len(ordered_records) < 2:
        raise ValueError("at least two works with titles are required for approximate retrieval")
    with tempfile.TemporaryDirectory(prefix=f".{output_dir.name}-", dir=output_dir.parent) as staging:
        staging_dir = Path(staging)
        staging_dir.mkdir(exist_ok=True)
        _write_jsonl_atomic(staging_dir / "embeddings.jsonl", header, ordered_records)
        index_quality = build_hnsw_indexes(ordered_records, staging_dir)
        quality = {"works_in_source": len(release.get("works") or []), "works_embedded": len(ordered_records),
                   "title_abstract_inputs": len(ordered_records), "abstracts_present": sum(r["has_abstract"] for r in ordered_records),
                   "abstract_coverage": sum(r["has_abstract"] for r in ordered_records) / len(ordered_records),
                   "vector_dimension": dimension, "finite_unit_vectors": True,
                   "duplicate_work_ids": 0, "index_self_retrieval_passed": True, "index": index_quality}
        manifest = {"schema_version": "1.0.0", "release_id": release.get("release_id"),
                    "input_sha256": source_sha256, **header, "batch_size": batch_size,
                    "checkpoint_every": checkpoint_every, "device": device, "max_works": max_works,
                    "quality": quality, "artifacts": _artifact_checksums(staging_dir)}
        _atomic_json(staging_dir / "manifest.json", manifest)
        for artifact in sorted(staging_dir.iterdir(), key=lambda path: path.name == "manifest.json"):
            artifact.replace(output_dir / artifact.name)
    checkpoint.unlink(missing_ok=True)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Normalized source release JSON")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=16, help=f"Embedding batch size (1-{MAX_BATCH_SIZE})")
    parser.add_argument("--checkpoint-every", type=int, default=256)
    parser.add_argument("--max-works", type=int, default=MAX_DOCUMENTS, help=f"Hard document cap (1-{MAX_DOCUMENTS})")
    parser.add_argument("--device", choices=("cpu", "cuda", "mps"), default="cpu")
    args = parser.parse_args()
    try:
        result = run_embedding_pipeline(args.input, args.output_dir, args.batch_size,
                                        args.checkpoint_every, args.max_works, args.device)
    except (ValueError, FileExistsError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
