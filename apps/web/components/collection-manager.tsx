"use client";

import { useEffect, useState, type FormEvent } from "react";
import { BookmarkPlus, FolderOpen, Trash2 } from "lucide-react";
import type { WorkspaceView } from "@/lib/atlas-store";

const STORAGE_KEY = "research-pulse-collections-v1";
const MAX_COLLECTIONS = 20;
const MAX_SNAPSHOTS = 50;
const MAX_STORAGE_BYTES = 2 * 1024 * 1024;

export type CollectionSnapshot = {
  id: string;
  savedAt: string;
  releaseId: string;
  releaseMode: "fixture" | "published";
  releaseSha256: string | null;
  view: WorkspaceView;
  topicIds: string[];
  selectedTopicId: string | null;
  activeFields: string[];
  query: string;
};
type Collection = { id: string; name: string; snapshots: CollectionSnapshot[] };

function isSnapshot(value: unknown): value is CollectionSnapshot {
  if (!value || typeof value !== "object") return false;
  const item = value as Record<string, unknown>;
  return typeof item.id === "string" && typeof item.savedAt === "string"
    && typeof item.releaseId === "string" && (item.releaseMode === "fixture" || item.releaseMode === "published")
    && (item.releaseSha256 === null || typeof item.releaseSha256 === "string")
    && ["map", "trends", "field-mix", "growth", "papers", "openalex", "concepts", "citations", "interdisciplinarity", "comparison"].includes(String(item.view))
    && Array.isArray(item.topicIds) && item.topicIds.every((id) => typeof id === "string")
    && (item.selectedTopicId === null || typeof item.selectedTopicId === "string")
    && Array.isArray(item.activeFields) && item.activeFields.every((field) => typeof field === "string")
    && typeof item.query === "string";
}

function readCollections(): Collection[] {
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? "[]");
    if (!Array.isArray(value)) return [];
    return value.filter((item): item is Collection =>
      !!item && typeof item.id === "string" && typeof item.name === "string"
      && Array.isArray(item.snapshots),
    ).slice(0, MAX_COLLECTIONS).map((item) => ({
      ...item,
      snapshots: item.snapshots.filter(isSnapshot).slice(0, MAX_SNAPSHOTS),
    }));
  } catch {
    return [];
  }
}

export function CollectionManager({
  currentSnapshot,
  onOpen,
}: {
  currentSnapshot: Omit<CollectionSnapshot, "id" | "savedAt">;
  onOpen: (snapshot: CollectionSnapshot) => boolean;
}) {
  const [collections, setCollections] = useState<Collection[]>([]);
  const [activeId, setActiveId] = useState("");
  const [name, setName] = useState("");
  const [ready, setReady] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const stored = readCollections();
      setCollections(stored);
      setActiveId(stored[0]?.id ?? "");
      setReady(true);
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  function updateCollections(next: Collection[]) {
    const serialized = JSON.stringify(next);
    if (new Blob([serialized]).size > MAX_STORAGE_BYTES) {
      setMessage("Local collection storage is full. Remove older saved views.");
      return false;
    }
    try {
      window.localStorage.setItem(STORAGE_KEY, serialized);
      setCollections(next);
      return true;
    } catch {
      setMessage("Could not save collections in this browser's local storage.");
      return false;
    }
  }

  function createCollection(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleanName = name.trim().slice(0, 80);
    if (!cleanName) return;
    if (collections.length >= MAX_COLLECTIONS) {
      setMessage(`A maximum of ${MAX_COLLECTIONS} collections can be saved.`);
      return;
    }
    const item = { id: window.crypto.randomUUID(), name: cleanName, snapshots: [] };
    if (!updateCollections([...collections, item])) return;
    setActiveId(item.id);
    setName("");
    setMessage(`Created “${cleanName}”.`);
  }

  function saveView() {
    if (!activeId) {
      setMessage("Create a collection before saving this view.");
      return;
    }
    const snapshot: CollectionSnapshot = {
      ...currentSnapshot,
      id: window.crypto.randomUUID(),
      savedAt: new Date().toISOString(),
      topicIds: currentSnapshot.topicIds.slice(0, 5000),
      activeFields: currentSnapshot.activeFields.slice(0, 100),
      query: currentSnapshot.query.slice(0, 1200),
    };
    const activeCollection = collections.find((collection) => collection.id === activeId);
    if (activeCollection && activeCollection.snapshots.length >= MAX_SNAPSHOTS) {
      setMessage(`A maximum of ${MAX_SNAPSHOTS} views can be saved in each collection.`);
      return;
    }
    if (!updateCollections(collections.map((collection) => {
      if (collection.id !== activeId) return collection;
      return { ...collection, snapshots: [...collection.snapshots, snapshot] };
    }))) return;
    setMessage("View saved on this device.");
  }

  function removeCollection(id: string) {
    if (!updateCollections(collections.filter((item) => item.id !== id))) return;
    if (activeId === id) setActiveId("");
    setMessage("Collection removed from this device.");
  }

  return (
    <details className="action-menu collection-menu">
      <summary><FolderOpen size={14} /> Collections <span>{collections.length}</span></summary>
      <div className="action-popover collection-popover">
        <b>Saved collections</b>
        <p>Views are stored only in this browser.</p>
        <form onSubmit={createCollection} className="collection-create">
          <label htmlFor="new-collection-name">New collection</label>
          <div><input id="new-collection-name" maxLength={80} value={name} onChange={(event) => setName(event.target.value)} placeholder="Collection name" /><button type="submit" disabled={!ready}>Create</button></div>
        </form>
        {collections.map((collection) => (
          <section className={collection.id === activeId ? "saved-collection active" : "saved-collection"} key={collection.id}>
            <div className="saved-collection-heading">
              <button className="collection-name" onClick={() => setActiveId(collection.id)} aria-pressed={collection.id === activeId}>{collection.name}</button>
              <button className="icon-button collection-delete" aria-label={`Delete ${collection.name}`} onClick={() => removeCollection(collection.id)}><Trash2 size={13} /></button>
            </div>
            {collection.snapshots.length === 0 ? <small>No saved views yet.</small> : collection.snapshots.map((snapshot) => (
              <div className="saved-view" key={snapshot.id}>
                <span>{snapshot.view} · {snapshot.topicIds.length} topics</span>
                <button onClick={() => {
                  setActiveId(collection.id);
                  if (!onOpen(snapshot)) setMessage("That release is no longer the published version available from this Worker.");
                }}>Open</button>
              </div>
            ))}
          </section>
        ))}
        <button className="save-view-button" onClick={saveView} disabled={!activeId || currentSnapshot.topicIds.length === 0}>
          <BookmarkPlus size={14} /> Save current view
        </button>
        <p className="collection-status" role="status">{message || "Up to 20 collections · 50 views each · 2 MiB total"}</p>
      </div>
    </details>
  );
}
