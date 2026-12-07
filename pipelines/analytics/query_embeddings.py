"""Query a generated paper and topic HNSW index using a paper identifier."""
import argparse
import json
from pathlib import Path

MAX_RESULTS = 100


def search_index(index, vector, labels, top_k, exclude_label=None):
    if not 1 <= top_k <= MAX_RESULTS:
        raise ValueError(f"top_k must be between 1 and {MAX_RESULTS}")
    request = min(len(labels), top_k + (1 if exclude_label is not None else 0))
    if not request:
        return []
    ids, distances = index.knn_query([vector], k=request)
    results = []
    for label, distance in zip(ids[0], distances[0]):
        label = int(label)
        if label == exclude_label:
            continue
        results.append({**labels[label], "cosine_similarity": 1.0 - float(distance)})
        if len(results) == top_k:
            break
    return results


def query_indexes(index_dir, paper_id, top_k=10):
    if not 1 <= top_k <= MAX_RESULTS:
        raise ValueError(f"top_k must be between 1 and {MAX_RESULTS}")
    try:
        import hnswlib
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("install requirements-embeddings.txt to query the HNSW indexes") from exc
    index_dir = Path(index_dir)
    header = None
    query_vector = None
    with (index_dir / "embeddings.jsonl").open(encoding="utf-8") as stream:
        header = json.loads(stream.readline())
        for line in stream:
            row = json.loads(line)
            if row.get("id") == paper_id:
                query_vector = row["vector"]
                break
    if query_vector is None:
        raise ValueError(f"paper ID is not present in this index: {paper_id}")
    paper_labels = json.loads((index_dir / "paper_labels.json").read_text(encoding="utf-8"))
    paper_index = hnswlib.Index(space="cosine", dim=len(query_vector))
    paper_index.load_index(str(index_dir / "papers.hnsw"), max_elements=len(paper_labels))
    paper_index.set_ef(min(max(50, top_k + 1), len(paper_labels)))
    query_paper_label = next(item["label"] for item in paper_labels if item["id"] == paper_id)
    similar = search_index(paper_index, query_vector, paper_labels, top_k, query_paper_label)
    topic_path = index_dir / "topics.hnsw"
    topics = []
    if topic_path.exists():
        topic_labels = json.loads((index_dir / "topic_labels.json").read_text(encoding="utf-8"))
        topic_index = hnswlib.Index(space="cosine", dim=len(query_vector))
        topic_index.load_index(str(topic_path), max_elements=len(topic_labels))
        topic_index.set_ef(min(max(50, top_k), len(topic_labels)))
        topics = search_index(topic_index, query_vector, topic_labels, top_k)
    return {"release_id": header.get("release_id"), "query_paper_id": paper_id,
            "model_id": header.get("model_id"), "model_revision": header.get("model_revision"),
            "adapter_id": header.get("adapter_id"), "adapter_revision": header.get("adapter_revision"),
            "similar_papers": similar, "related_topics": topics}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index-dir", type=Path, required=True)
    parser.add_argument("--paper-id", required=True)
    parser.add_argument("--top-k", type=int, default=10)
    args = parser.parse_args()
    try:
        result = query_indexes(args.index_dir, args.paper_id, args.top_k)
    except (ValueError, RuntimeError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
