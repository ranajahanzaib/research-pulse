"""Discover deterministic paper communities and compare their release lineage."""
import argparse
import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from pipelines.analytics.embed_papers import validate_embeddings

MAX_WORKS = 10_000
MAX_NEIGHBORS = 64
MAX_COMMUNITY_SIZE = 500
DEFAULT_NEIGHBORS = 12
DEFAULT_MIN_SIMILARITY = 0.68
DEFAULT_CITATION_WEIGHT = 0.72


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"could not read JSON artifact: {path}") from exc


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_embedding_records(index_dir, expected_release_id):
    """Load and verify vectors produced by the SPECTER2 pipeline."""
    index_dir = Path(index_dir)
    manifest = _read_json(index_dir / "manifest.json")
    if manifest.get("release_id") != expected_release_id:
        raise ValueError("embedding index and atlas release IDs do not match")
    artifact = (manifest.get("artifacts") or {}).get("embeddings.jsonl")
    if not isinstance(artifact, dict) or _sha256(index_dir / "embeddings.jsonl") != artifact.get("sha256"):
        raise ValueError("embedding vectors do not match the index manifest")
    paper_labels = _read_json(index_dir / "paper_labels.json")
    if not isinstance(paper_labels, list):
        raise ValueError("paper label map must be an array")
    records = []
    seen = set()
    with (index_dir / "embeddings.jsonl").open(encoding="utf-8") as stream:
        header = json.loads(stream.readline())
        if not isinstance(header, dict) or header.get("release_id") != expected_release_id:
            raise ValueError("embedding vector header and atlas release IDs do not match")
        for line in stream:
            record = json.loads(line)
            if not isinstance(record, dict):
                raise ValueError("embedding vector rows must be objects")
            work_id = record.get("id")
            if not isinstance(work_id, str) or work_id in seen:
                raise ValueError("embedding vectors must have unique stable work IDs")
            seen.add(work_id)
            records.append(record)
    if len(records) != len(paper_labels):
        raise ValueError("paper label map and vector counts do not match")
    for label, record in enumerate(records):
        if paper_labels[label].get("label") != label or paper_labels[label].get("id") != record["id"]:
            raise ValueError("paper label map order differs from the embedding vectors")
    if len(records) > MAX_WORKS:
        raise ValueError(f"embedding index exceeds the {MAX_WORKS} work community-analysis limit")
    validate_embeddings([record["vector"] for record in records], len(records))
    if records and not (index_dir / "papers.hnsw").is_file():
        raise ValueError("paper HNSW index is missing")
    return manifest, records


def _embedding_neighbors(index_dir, records, neighbor_count):
    try:
        import hnswlib
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("install requirements-embedding-index.txt to discover communities") from exc
    if not records:
        return {}
    dimension = len(records[0]["vector"])
    index = hnswlib.Index(space="cosine", dim=dimension)
    index.load_index(str(Path(index_dir) / "papers.hnsw"), max_elements=len(records))
    index.set_ef(min(len(records), max(50, neighbor_count + 1)))
    vectors = np.asarray([record["vector"] for record in records], dtype=np.float32)
    ids, _ = index.knn_query(vectors, k=min(len(records), neighbor_count + 1))
    neighbors = {}
    for row, record in enumerate(records):
        values = []
        for label in ids[row]:
            label = int(label)
            other = records[label]
            if label == row:
                continue
            score = float(np.dot(vectors[row], vectors[label]))
            values.append((other["id"], max(-1.0, min(1.0, score))))
        neighbors[record["id"]] = values
    return neighbors


def _community_id(member_ids):
    digest = hashlib.sha256("\n".join(sorted(member_ids)).encode()).hexdigest()[:16]
    return f"community-{digest}"


def _release_graph(works):
    by_id = {}
    for work in works:
        if not isinstance(work, dict) or not isinstance(work.get("id"), str):
            raise ValueError("atlas works must be objects with stable string IDs")
        if work["id"] in by_id:
            raise ValueError(f"duplicate work ID in atlas release: {work['id']}")
        by_id[work["id"]] = work
    edge_pairs = set()
    raw_references = 0
    known_reference_lists = 0
    for source_id, work in by_id.items():
        references = work.get("referenced_works")
        if references is not None:
            known_reference_lists += 1
        for target_id in references or []:
            raw_references += 1
            if target_id in by_id and target_id != source_id:
                edge_pairs.add(tuple(sorted((source_id, target_id))))
    return by_id, edge_pairs, {"known_reference_lists": known_reference_lists,
        "raw_reference_ids": raw_references, "within_release_reference_edges": len(edge_pairs)}


def cluster_work_graph(works_by_id, vectors_by_id, embedding_neighbors, citation_edges,
                       min_similarity=DEFAULT_MIN_SIMILARITY,
                       citation_weight=DEFAULT_CITATION_WEIGHT,
                       max_community_size=100):
    """Join thresholded weighted graph edges using deterministic capped union-find."""
    parent = {work_id: work_id for work_id in vectors_by_id if work_id in works_by_id}
    size = {work_id: 1 for work_id in parent}

    def find(work_id):
        while parent[work_id] != work_id:
            parent[work_id] = parent[parent[work_id]]
            work_id = parent[work_id]
        return work_id

    edge_scores, edge_types = {}, defaultdict(set)
    for source_id, items in embedding_neighbors.items():
        if source_id not in parent:
            continue
        for target_id, score in items:
            if target_id not in parent or source_id == target_id or score < min_similarity:
                continue
            pair = tuple(sorted((source_id, target_id)))
            edge_scores[pair] = max(score, edge_scores.get(pair, -1.0))
            edge_types[pair].add("embedding")
    for source_id, target_id in citation_edges:
        if source_id in parent and target_id in parent:
            pair = tuple(sorted((source_id, target_id)))
            edge_scores[pair] = max(citation_weight, edge_scores.get(pair, -1.0))
            edge_types[pair].add("citation")

    ordered_edges = sorted(edge_scores.items(), key=lambda item: (-item[1], item[0][0], item[0][1]))
    for (left, right), _ in ordered_edges:
        root_left, root_right = find(left), find(right)
        if root_left == root_right or size[root_left] + size[root_right] > max_community_size:
            continue
        # Tie-break union roots by ID, independent of insertion or hash order.
        keep, merge = sorted((root_left, root_right))
        parent[merge] = keep
        size[keep] += size[merge]

    grouped = defaultdict(list)
    for work_id in sorted(parent):
        grouped[find(work_id)].append(work_id)
    communities = [members for members in grouped.values() if len(members) >= 2]
    communities.sort(key=lambda members: _community_id(members))
    root_to_community = {find(members[0]): _community_id(members)
                         for members in communities}
    internal_edges = defaultdict(Counter)
    for (left, right), _ in ordered_edges:
        root = find(left)
        if root == find(right) and root in root_to_community:
            community_id = root_to_community[root]
            internal_edges[community_id]["graph_edges"] += 1
            internal_edges[community_id].update(edge_types[(left, right)])
    return communities, vectors_by_id, edge_scores, edge_types, internal_edges


def _community_record(member_ids, works_by_id, vectors_by_id, internal_edges,
                      release_id, year_denominators, as_of_year):
    import numpy as np

    vectors = np.asarray([vectors_by_id[work_id] for work_id in member_ids], dtype=np.float32)
    centroid = vectors.mean(axis=0)
    norm = float(np.linalg.norm(centroid))
    centroid = centroid / norm if norm else centroid
    similarities = vectors @ centroid
    representative_offset = min(range(len(member_ids)),
        key=lambda index: (-float(similarities[index]), member_ids[index]))
    representative_id = member_ids[representative_offset]
    representative = works_by_id[representative_id]
    topic_counts = Counter(work.get("primary_topic") for work in (works_by_id[i] for i in member_ids)
                           if isinstance(work.get("primary_topic"), str) and work["primary_topic"].strip())
    field_counts = Counter(work.get("field") for work in (works_by_id[i] for i in member_ids)
                           if isinstance(work.get("field"), str) and work["field"].strip())
    years = Counter(year for year in (works_by_id[i].get("publication_year") for i in member_ids)
                    if isinstance(year, int) and year < as_of_year)
    history = [{"year": year, "works": count,
                "release_share": count / year_denominators[year] if year_denominators.get(year) else None}
               for year, count in sorted(years.items())]
    representative_title = representative.get("title")
    edges = internal_edges.get(_community_id(member_ids), Counter())
    return {"id": _community_id(member_ids), "lineage_id": None, "label": representative_title or representative_id,
            "release_id": release_id, "size": len(member_ids), "member_ids": sorted(member_ids),
            "representative_paper": {"id": representative_id, "title": representative_title,
                "publication_year": representative.get("publication_year"), "field": representative.get("field")},
            "taxonomy_topics": [{"name": name, "works": count} for name, count in
                sorted(topic_counts.items(), key=lambda item: (-item[1], item[0].casefold()))],
            "fields": [{"name": name, "works": count} for name, count in
                sorted(field_counts.items(), key=lambda item: (-item[1], item[0].casefold()))],
            "annual_history": history,
            "cohesion_mean_cosine": float(similarities.mean()),
            "within_community_graph_edges": edges["graph_edges"],
            "within_community_embedding_edges": edges["embedding"],
            "within_community_citation_edges": edges["citation"],
            "stability": {"best_previous_jaccard": None, "overlap_works": 0},
            "lineage_parent_ids": []}


def _lineage(communities, previous, threshold):
    if previous is None:
        events = []
        for community in communities:
            community["lineage_id"] = "lineage-" + community["id"].removeprefix("community-")
            events.append({"type": "new", "community_id": community["id"], "lineage_id": community["lineage_id"]})
        return events, {"previous_communities": 0, "matched_communities": 0,
                        "mean_best_jaccard": None, "threshold": threshold}

    if not isinstance(previous, dict):
        raise ValueError("previous community artifact must be an object")
    previous_communities = previous.get("communities")
    if not isinstance(previous_communities, list):
        raise ValueError("previous community artifact must contain a communities array")
    previous_by_id, previous_members, member_to_previous = {}, {}, defaultdict(list)
    for item in previous_communities:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ValueError("previous communities must have stable IDs")
        community_id = item["id"]
        if community_id in previous_by_id or not isinstance(item.get("member_ids"), list):
            raise ValueError("previous community IDs and member lists must be unique and valid")
        members = set(item["member_ids"])
        previous_by_id[community_id] = item
        previous_members[community_id] = members
        for work_id in members:
            if isinstance(work_id, str):
                member_to_previous[work_id].append(community_id)
    overlaps, parent_children = defaultdict(list), defaultdict(list)
    child_counts = Counter()
    overlapping_previous = set()
    for community in communities:
        current_members = set(community["member_ids"])
        intersections = Counter(prev_id for work_id in current_members
                                for prev_id in member_to_previous.get(work_id, []))
        for prev_id, intersection in intersections.items():
            union = len(current_members) + len(previous_members[prev_id]) - intersection
            jaccard = intersection / union if union else 0.0
            if jaccard >= threshold:
                overlaps[community["id"]].append((jaccard, prev_id, intersection))
                parent_children[prev_id].append((jaccard, community["id"]))
                child_counts[prev_id] += 1
                overlapping_previous.add(prev_id)
        if overlaps[community["id"]]:
            best = sorted(overlaps[community["id"]], key=lambda item: (-item[0], item[1]))[0]
            community["stability"] = {"best_previous_jaccard": best[0], "overlap_works": best[2]}

    best_child_for_parent = {}
    for prev_id, candidates in parent_children.items():
        if candidates:
            best_child_for_parent[prev_id] = sorted(candidates, key=lambda item: (-item[0], item[1]))[0][1]

    events, retained_previous = [], set()
    matched = 0
    jaccards = []
    for community in communities:
        matches = overlaps.get(community["id"], [])
        if not matches:
            community["lineage_id"] = "lineage-" + community["id"].removeprefix("community-")
            events.append({"type": "new", "community_id": community["id"], "lineage_id": community["lineage_id"]})
            continue
        matches.sort(key=lambda item: (-item[0], item[1]))
        best_jaccard, best_prev_id, best_overlap = matches[0]
        parent_lineages = sorted({str(previous_by_id[prev_id].get("lineage_id") or prev_id)
                                  for _, prev_id, _ in matches})
        inherits = best_child_for_parent.get(best_prev_id) == community["id"]
        if inherits:
            community["lineage_id"] = str(previous_by_id[best_prev_id].get("lineage_id") or best_prev_id)
            retained_previous.add(best_prev_id)
            matched += 1
            jaccards.append(best_jaccard)
            event_type = "merge" if len(matches) > 1 else ("split-continuation" if child_counts[best_prev_id] > 1 else "continuation")
        else:
            community["lineage_id"] = "lineage-" + community["id"].removeprefix("community-")
            event_type = "split-offshoot"
        community["lineage_parent_ids"] = parent_lineages
        community["previous_community_id"] = best_prev_id
        events.append({"type": event_type, "community_id": community["id"],
                       "lineage_id": community["lineage_id"], "parents": parent_lineages,
                       "best_jaccard": best_jaccard, "overlap_works": best_overlap})
    for prev_id, previous_community in sorted(previous_by_id.items()):
        if prev_id not in retained_previous and prev_id not in overlapping_previous:
            events.append({"type": "retired", "community_id": prev_id,
                           "lineage_id": previous_community.get("lineage_id") or prev_id})
    return events, {"previous_communities": len(previous_by_id), "matched_communities": matched,
                    "mean_best_jaccard": sum(jaccards) / len(jaccards) if jaccards else None,
                    "threshold": threshold}


def discover_communities(atlas, index_dir, previous=None, neighbors=DEFAULT_NEIGHBORS,
                         min_similarity=DEFAULT_MIN_SIMILARITY,
                         citation_weight=DEFAULT_CITATION_WEIGHT,
                         max_community_size=100, lineage_threshold=0.15,
                         as_of_year=None):
    if not isinstance(atlas, dict) or not isinstance(atlas.get("works"), list):
        raise ValueError("atlas release must contain a works array")
    if not 1 <= neighbors <= MAX_NEIGHBORS:
        raise ValueError(f"neighbors must be between 1 and {MAX_NEIGHBORS}")
    if not 0.0 <= min_similarity <= 1.0 or not 0.0 <= citation_weight <= 1.0:
        raise ValueError("similarity and citation weights must be between zero and one")
    if not 2 <= max_community_size <= MAX_COMMUNITY_SIZE:
        raise ValueError(f"max_community_size must be between 2 and {MAX_COMMUNITY_SIZE}")
    if not 0.0 < lineage_threshold <= 1.0:
        raise ValueError("lineage_threshold must be greater than zero and at most one")
    as_of_year = as_of_year or datetime.now(timezone.utc).year
    release_id = atlas.get("release_id")
    if not isinstance(release_id, str) or not release_id:
        raise ValueError("atlas release must have a stable release ID")
    if previous is not None and previous.get("release_id") == release_id:
        raise ValueError("previous community artifact must come from a different release")
    by_id, citation_edges, citation_coverage = _release_graph(atlas["works"])
    manifest, embedding_records = load_embedding_records(index_dir, release_id)
    vectors = {record["id"]: record["vector"] for record in embedding_records if record["id"] in by_id}
    neighbors_map = _embedding_neighbors(index_dir, embedding_records, neighbors)
    communities_members, vectors, edge_scores, edge_types, internal_edges = cluster_work_graph(
        by_id, vectors, neighbors_map, citation_edges, min_similarity,
        citation_weight, max_community_size)
    year_denominators = Counter(work.get("publication_year") for work in by_id.values()
        if isinstance(work.get("publication_year"), int) and work["publication_year"] < as_of_year)
    communities = [_community_record(members, by_id, vectors, internal_edges,
        release_id, year_denominators, as_of_year) for members in communities_members]
    events, stability = _lineage(communities, previous, lineage_threshold)
    clustered_ids = {work_id for community in communities for work_id in community["member_ids"]}
    represented_embedded_ids = set(vectors)
    coverage = {"release_works": len(by_id), "indexed_works": len(embedding_records),
        "embedded_works_in_release": len(represented_embedded_ids),
        "clustered_works": len(clustered_ids), "unclustered_embedded_works": len(represented_embedded_ids - clustered_ids),
        "embedding_coverage": len(represented_embedded_ids) / len(by_id) if by_id else None,
        "community_coverage": len(clustered_ids) / len(by_id) if by_id else None,
        "communities": len(communities), "citation_edges": citation_coverage["within_release_reference_edges"],
        "citation_edges_with_embeddings": sum(left in vectors and right in vectors for left, right in citation_edges),
        "embedding_candidate_edges": sum("embedding" in edge for edge in edge_types.values()),
        "reference_lists_known": citation_coverage["known_reference_lists"],
        "raw_reference_ids": citation_coverage["raw_reference_ids"], "years_with_works": len(year_denominators)}
    return {"schema_version": "1.0.0", "release_id": release_id, "synthetic": atlas.get("synthetic", False),
        "taxonomy_topics": "unchanged atlas topic labels; stored separately from discovered communities",
        "embedding_model": {key: manifest.get(key) for key in
            ("model_id", "model_revision", "adapter_id", "adapter_revision")},
        "method": {"algorithm": "deterministic weighted edge sorting and capped union-find",
            "embedding_neighbors": neighbors, "minimum_cosine_similarity": min_similarity,
            "citation_edge_weight": citation_weight, "maximum_community_size": max_community_size,
            "lineage_threshold": lineage_threshold,
            "tie_break": "descending edge weight, then lexicographic work IDs; union roots use lexicographic IDs",
            "labels": "title of the member paper nearest the normalized community centroid",
            "year_tracking": "community membership is clustered once per release; annual history counts member publication years",
            "stability": "best Jaccard membership overlap with previous release communities; null without a previous artifact"},
        "coverage": coverage, "stability": stability, "lineage_events": events,
        "communities": communities}


def write_communities(atlas_path, index_dir, output_path, previous_path=None, **kwargs):
    atlas = _read_json(atlas_path)
    previous = _read_json(previous_path) if previous_path else None
    result = discover_communities(atlas, index_dir, previous=previous, **kwargs)
    output_path = Path(output_path)
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite community artifact: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output_path.parent,
                                     prefix=f".{output_path.name}-", delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(output_path)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", type=Path, required=True, help="Built atlas release JSON")
    parser.add_argument("--index-dir", type=Path, required=True, help="SPECTER2 index directory for this release")
    parser.add_argument("--output", type=Path, required=True, help="New communities JSON output path")
    parser.add_argument("--previous-communities", type=Path, help="Prior release community artifact for lineage")
    parser.add_argument("--neighbors", type=int, default=DEFAULT_NEIGHBORS)
    parser.add_argument("--min-similarity", type=float, default=DEFAULT_MIN_SIMILARITY)
    parser.add_argument("--citation-weight", type=float, default=DEFAULT_CITATION_WEIGHT)
    parser.add_argument("--max-community-size", type=int, default=100)
    parser.add_argument("--lineage-threshold", type=float, default=0.15)
    args = parser.parse_args()
    try:
        result = write_communities(args.atlas, args.index_dir, args.output,
            previous_path=args.previous_communities, neighbors=args.neighbors,
            min_similarity=args.min_similarity, citation_weight=args.citation_weight,
            max_community_size=args.max_community_size, lineage_threshold=args.lineage_threshold)
    except (ValueError, FileExistsError, RuntimeError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps({"release_id": result["release_id"], **result["coverage"]}, indent=2))


if __name__ == "__main__":
    main()
