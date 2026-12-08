"use client";

import { AtlasChart } from "@/components/atlas-chart";
import { AtlasMap } from "@/components/atlas-map";
import { OpenAlexSearch } from "@/components/openalex-search";
import { TopicTable } from "@/components/topic-table";
import { CollectionManager, type CollectionSnapshot } from "@/components/collection-manager";
import { ConceptWorkbench } from "@/components/concept-workbench";
import { CitationWorkbench } from "@/components/citation-workbench";
import { InterdisciplinarityWorkbench, ReleaseComparisonWorkbench } from "@/components/research-workbenches";
import { Button } from "@/components/ui/button";
import { atlasSchema, type Atlas } from "@/lib/atlas";
import { loadVerifiedRelease, releasePointerSchema, type LoadedRelease, type ReleasePointer } from "@/lib/releases";
import { canExportDataset, exportDatasetJson, exportMetricsCsv, exportViewSvg } from "@/lib/exports";
import { isWorkspaceView, useAtlasStore, type WorkspaceView } from "@/lib/atlas-store";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowDownRight,
  ArrowUpRight,
  BookOpen,
  ChevronDown,
  CircleHelp,
  Command,
  Compass,
  Database,
  Filter,
  GitBranch,
  Network,
  Layers3,
  GitCompareArrows,
  Share2,
  Search,
  Sparkles,
  Sun,
  X,
} from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import rawFixture from "../../../datasets/fixtures/atlas.json";

type Aggregates = {
  fields: { name: string; papers: number }[];
  yearly: { year: number; papers: number }[];
};
const nav = [
  { id: "map", label: "Atlas map", icon: Compass },
  { id: "trends", label: "Topic trends", icon: Activity },
  { id: "field-mix", label: "Field mix", icon: Layers3 },
  { id: "growth", label: "Growth signals", icon: ArrowUpRight },
  { id: "papers", label: "Topic browser", icon: BookOpen },
  { id: "concepts", label: "Concept adoption", icon: GitBranch },
  { id: "citations", label: "Citation intelligence", icon: Network },
  { id: "interdisciplinarity", label: "Interdisciplinarity", icon: Share2 },
  { id: "comparison", label: "Release comparison", icon: GitCompareArrows },
  { id: "openalex", label: "Live OpenAlex", icon: Search },
] as const;

export function AtlasWorkspace() {
  const [releaseMode, setReleaseMode] = useState<"fixture" | "published">("fixture");
  const publishedQuery = useQuery<ReleasePointer | null>({
    queryKey: ["published-release-current"],
    staleTime: 60_000,
    retry: false,
    queryFn: async () => {
      try {
        const response = await fetch("/api/releases/current", { cache: "no-store" });
        if (!response.ok) return null;
        const value: unknown = await response.json();
        return releasePointerSchema.parse(value);
      } catch {
        return null;
      }
    },
  });
  const published = publishedQuery.data ?? null;
  const activeReleaseMode = releaseMode === "published" && published ? "published" : "fixture";
  const releaseQuery = useQuery<{ atlas: Atlas; manifest: LoadedRelease["manifest"] | null }>({
    queryKey: ["atlas", activeReleaseMode, published?.release_id, published?.sha256],
    enabled: activeReleaseMode === "fixture" || !!published,
    queryFn: async () => {
      if (activeReleaseMode === "fixture") return { atlas: atlasSchema.parse(rawFixture), manifest: null };
      if (!published) throw new Error("No published release is currently available.");
      return loadVerifiedRelease(published);
    },
  });
  const data = releaseQuery.data?.atlas;
  const isLoading = releaseQuery.isLoading;
  const error = releaseQuery.error;
  const selectedId = useAtlasStore((state) => state.selectedTopicId);
  const activeFields = useAtlasStore((state) => state.activeFields);
  const view = useAtlasStore((state) => state.view);
  const query = useAtlasStore((state) => state.query);
  const select = useAtlasStore((state) => state.selectTopic);
  const toggleField = useAtlasStore((state) => state.toggleField);
  const setView = useAtlasStore((state) => state.setView);
  const setQuery = useAtlasStore((state) => state.setQuery);
  const setActiveFields = useAtlasStore((state) => state.setActiveFields);
  const previousQuery = useQuery<LoadedRelease>({
    queryKey: ["published-release-previous", published?.previous?.release_id, published?.previous?.sha256],
    enabled: activeReleaseMode === "published" && view === "comparison" && !!published?.previous,
    retry: false,
    queryFn: async () => {
      if (!published?.previous) throw new Error("No previous release is recorded.");
      return loadVerifiedRelease(published.previous);
    },
  });
  const [aggregates, setAggregates] = useState<Aggregates | null>(null);
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [exportMessage, setExportMessage] = useState("");

  function navigateView(nextView: WorkspaceView, addHistory = true) {
    setView(nextView);
    if (typeof window === "undefined") return;
    const url = new URL(window.location.href);
    if (nextView === "map") url.searchParams.delete("view");
    else url.searchParams.set("view", nextView);
    if (url.href !== window.location.href) {
      if (addHistory) window.history.pushState({}, "", url);
      else window.history.replaceState({}, "", url);
    }
  }

  useEffect(() => {
    const stored = window.localStorage.getItem("research-pulse-theme");
    if (stored === "light" || stored === "dark") {
      document.documentElement.dataset.theme = stored;
      if (stored !== "dark") {
        const timer = window.setTimeout(() => setTheme(stored), 0);
        return () => window.clearTimeout(timer);
      }
    }
  }, []);

  useEffect(() => {
    const syncView = () => {
      const requested = new URL(window.location.href).searchParams.get("view");
      setView(isWorkspaceView(requested) ? requested : "map");
    };
    const initial = new URL(window.location.href).searchParams.get("view");
    if (isWorkspaceView(initial)) setView(initial);
    window.addEventListener("popstate", syncView);
    return () => window.removeEventListener("popstate", syncView);
  }, [setView]);

  function toggleTheme() {
    const nextTheme = theme === "dark" ? "light" : "dark";
    setTheme(nextTheme);
    document.documentElement.dataset.theme = nextTheme;
    window.localStorage.setItem("research-pulse-theme", nextTheme);
  }

  const fallbackAggregates = useMemo<Aggregates | null>(() => {
    if (!data?.topics?.length) return null;
    const fieldsMap = new Map<string, number>();
    const yearlyMap = new Map<number, number>();
    for (const topic of data.topics) {
      fieldsMap.set(
        topic.field,
        (fieldsMap.get(topic.field) ?? 0) + topic.papers,
      );
      for (const item of topic.history)
        yearlyMap.set(item.year, (yearlyMap.get(item.year) ?? 0) + item.papers);
    }
    return {
      fields: [...fieldsMap]
        .map(([name, papers]) => ({ name, papers }))
        .sort((a, b) => b.papers - a.papers),
      yearly: [...yearlyMap]
        .map(([year, papers]) => ({ year, papers }))
        .sort((a, b) => a.year - b.year),
    };
  }, [data]);

  useEffect(() => {
    const worker = new Worker(
      new URL("../workers/aggregate.worker.ts", import.meta.url),
      { type: "module" },
    );
    worker.onmessage = (event: MessageEvent<Aggregates>) =>
      setAggregates(event.data);
    worker.postMessage({ topics: data?.topics ?? [] });
    return () => worker.terminate();
  }, [data]);

  const effectiveAggregates = aggregates ?? fallbackAggregates;
  const fields = effectiveAggregates?.fields ?? [];
  const topics = useMemo(
    () =>
      (data?.topics ?? []).filter(
        (topic) =>
          (!activeFields.length || activeFields.includes(topic.field)) &&
          (!query ||
            `${topic.name} ${topic.field}`
              .toLowerCase()
              .includes(query.toLowerCase())),
      ),
    [data, activeFields, query],
  );
  const selected =
    data?.topics.find((topic) => topic.id === selectedId) ?? null;
  if (isLoading)
    return (
      <main className="loading-screen">Preparing the research atlas…</main>
    );
  if (error || !data)
    return (
      <main className="loading-screen">
        {error instanceof Error ? error.message : "The selected release could not be loaded or verified."}
      </main>
    );

  return (
    <div className="shell">
      <aside className="sidebar">
        <a className="brand" href="#">
          <span className="brand-mark">R</span>
          <span>
            RESEARCH<span className="brand-accent">PULSE</span>
            <small>FRONTIER ATLAS</small>
          </span>
        </a>
        <div className="side-label">WORKSPACE</div>
        <nav className="primary-nav" aria-label="Workspace views">
          {nav.map((item) => {
            const Icon = item.icon;
            return (
              <button
                className={view === item.id ? "nav-item active" : "nav-item"}
                key={item.id}
                aria-pressed={view === item.id}
                onClick={() => navigateView(item.id)}
              >
                <Icon size={17} strokeWidth={1.8} />
                {item.label}
                {view === item.id && <span className="nav-indicator" />}
              </button>
            );
          })}
        </nav>
        <div className="side-divider" />
        <div className="side-label filters-label">
          <span>DEMO RESEARCH FIELDS</span>
          <Filter size={13} />
        </div>
        <div className="field-list">
          {fields.map(({ name, papers }) => {
            const color =
              data.topics.find((topic) => topic.field === name)?.color ??
              "#9ba6b4";
            return (
              <button
                className={
                  activeFields.includes(name)
                    ? "field-item chosen"
                    : "field-item"
                }
                key={name}
                aria-pressed={activeFields.includes(name)}
                onClick={() => toggleField(name)}
              >
                <i style={{ background: color }} />
                <span>
                  {name}
                  <small>{papers.toLocaleString()} papers</small>
                </span>
                <span className="field-check">
                  {activeFields.includes(name) ? "✓" : ""}
                </span>
              </button>
            );
          })}
        </div>
        <div className="sidebar-bottom">
          <div className="collection-card">
            <Sparkles size={16} />
            <div>
              <b>Research collections</b>
              <span>Saved on this device</span>
            </div>
            <ChevronDown size={14} />
          </div>
          <div className="profile">
            <div className="avatar">RA</div>
            <div>
              <b>Research analyst</b>
              <span>Local workspace</span>
            </div>
            <Command size={15} />
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumbs">
            <span>Explore</span>
            <span className="crumb-slash">/</span>
            <b>Research frontier</b>
          </div>
          <div className="top-actions">
            <Button variant="outline" size="sm" className="theme-button" onClick={toggleTheme} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}>
              <Sun size={15} /><span>{theme === "dark" ? "Light" : "Dark"} theme</span>
            </Button>
            <label className="release-select">
              <Database size={15} />
              <select aria-label="Select atlas release" value={activeReleaseMode} onChange={(event) => setReleaseMode(event.target.value as "fixture" | "published")}>
                <option value="fixture">Bundled demo · 2025</option>
                {published && <option value="published">Published · {published.release_id}</option>}
              </select>
              <ChevronDown size={14} />
            </label>
            <Button variant="outline" size="sm" className="help-button">
              <CircleHelp size={15} /> Guide
            </Button>
            <div className="avatar small-avatar">RA</div>
          </div>
        </header>
        <section className="page-heading">
          <div>
            <div className="overline">
              <span className="live-dot" /> EXPLORATION WORKSPACE{" "}
              <span className="overline-sep">·</span> {data.release_id}
            </div>
            <h1>
              Research frontier <span>atlas</span>
            </h1>
            <p>
              Explore how topics grow, connect, and move across research fields.
            </p>
          </div>
          <div className="heading-meta">
            <div className="meta-stat">
              <span>TOPICS IN VIEW</span>
              <strong>{topics.length.toLocaleString()}</strong>
            </div>
            <div className="meta-stat">
              <span>YEAR RANGE</span>
              <strong>
                {data.year_range ? `${data.year_range[0]}—${data.year_range[1]}` : "Unavailable"}
              </strong>
            </div>
          </div>
        </section>

        <div className="notice" role="note">
          <span className="notice-icon">
            <CircleHelp size={15} />
          </span>
          <span>
            <b>{data.synthetic ? "Atlas charts use a synthetic fixture" : `Published release · ${data.release_id}`}</b>{" "}
            — {data.notice ?? (data.synthetic ? "Illustrative values and hand-set positions." : data.corpus)}
          </span>
          <button
            onClick={(event) => event.currentTarget.parentElement?.remove()}
            aria-label="Dismiss notice"
          >
            <X size={15} />
          </button>
        </div>
        <section className="release-metrics-strip" aria-label="Selected release scope and coverage">
          <div><span>Corpus</span><b>{data.corpus}</b></div>
          <div><span>Works</span><b>{(data.coverage.works ?? data.works.length).toLocaleString()}</b></div>
          <div><span>Topics in atlas</span><b>{data.coverage.topics_in_atlas.toLocaleString()} / {data.coverage.topics_total.toLocaleString()}</b></div>
          <div><span>Primary-topic coverage</span><b>{typeof data.quality.primary_topic_coverage === "number" ? `${(data.quality.primary_topic_coverage * 100).toFixed(1)}%` : "Unavailable"}</b></div>
          <div><span>Year range</span><b>{data.year_range?.join("–") ?? "Unavailable"}</b></div>
        </section>

        <section className="workspace-grid">
          <motion.div
            className="visual-panel"
            initial={false}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.18 }}
          >
            <div className="panel-toolbar">
              <div>
                <div className="panel-title">
                  {view === "map"
                    ? "Topic landscape"
                    : view === "openalex"
                      ? "Live OpenAlex works"
                      : nav.find((item) => item.id === view)?.label}
                </div>
                <div className="panel-subtitle">
                  {view === "map"
                    ? "Spatial positions are illustrative taxonomy coordinates"
                    : view === "openalex"
                      ? "Search live publication metadata through the Worker proxy"
                      : view === "concepts"
                        ? "Compare abstract-derived concept adoption across fields and years"
                        : view === "citations"
                          ? "Compare publication volume with observed citation activity"
                          : view === "interdisciplinarity"
                            ? "Inspect observed citation links between research fields"
                            : view === "comparison"
                              ? "Compare the current release with its recorded predecessor"
                        : data.synthetic ? "Explore the synthetic fixture across topic and field dimensions" : `Explore ${data.release_id} across topic and field dimensions`}
                </div>
              </div>
              <div className="panel-tools">
                <CollectionManager
                  currentSnapshot={{ releaseId: data.release_id, releaseMode: activeReleaseMode, releaseSha256: activeReleaseMode === "published" ? published?.sha256 ?? null : null, view, topicIds: topics.map((topic) => topic.id), selectedTopicId: selectedId, activeFields, query }}
                  onOpen={(snapshot: CollectionSnapshot) => {
                    if (snapshot.releaseMode === "published"
                      && (snapshot.releaseId !== published?.release_id || snapshot.releaseSha256 !== published?.sha256)) return false;
                    setReleaseMode(snapshot.releaseMode);
                    setActiveFields(snapshot.activeFields);
                    setQuery(snapshot.query);
                    navigateView(snapshot.view);
                    select(snapshot.selectedTopicId && snapshot.topicIds.includes(snapshot.selectedTopicId)
                      ? snapshot.selectedTopicId : snapshot.topicIds[0] ?? null);
                    return true;
                  }}
                />
                {!["openalex", "concepts", "citations", "interdisciplinarity", "comparison"].includes(view) && (
                  <details className="action-menu export-menu">
                    <summary>Export</summary>
                    <div className="action-popover export-popover">
                      <b>Export visible data</b>
                      <p>10 MiB and 50,000 records maximum. {data.synthetic ? "Synthetic fixture." : canExportDataset(data) ? "OpenAlex CC0 metadata." : "Redistribution details unavailable."}</p>
                      <button disabled={!canExportDataset(data)} onClick={() => { try { exportDatasetJson(data, topics); setExportMessage("Dataset JSON downloaded."); } catch (cause) { setExportMessage(cause instanceof Error ? cause.message : "Export failed."); } }}>Dataset JSON</button>
                      <button disabled={!canExportDataset(data)} onClick={() => { try { exportMetricsCsv(data, topics); setExportMessage("Topic metrics CSV downloaded."); } catch (cause) { setExportMessage(cause instanceof Error ? cause.message : "Export failed."); } }}>Topic metrics CSV</button>
                      {view !== "papers" && <button disabled={!canExportDataset(data)} onClick={() => { try { exportViewSvg(data, topics, view); setExportMessage("Visualization SVG downloaded."); } catch (cause) { setExportMessage(cause instanceof Error ? cause.message : "Export failed."); } }}>Visualization SVG</button>}
                      <span className="collection-status" role="status">{exportMessage || "Exports include provenance, units, and metric notes."}</span>
                    </div>
                  </details>
                )}
                {!["openalex", "concepts", "citations", "interdisciplinarity", "comparison"].includes(view) && (
                  <label className="search-box">
                    <Search size={15} />
                    <input aria-label="Search topics" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search topics" />
                    <kbd>⌘ K</kbd>
                  </label>
                )}
              </div>
            </div>
            <div className="map-stage">
              {view === "openalex" ? (
                <OpenAlexSearch />
              ) : view === "concepts" ? (
                <ConceptWorkbench concepts={data.concepts} coverage={data.concept_coverage} source={data.source} corpus={data.corpus} synthetic={data.synthetic} />
              ) : view === "citations" ? (
                <CitationWorkbench atlas={data} />
              ) : view === "interdisciplinarity" ? (
                <InterdisciplinarityWorkbench atlas={data} />
              ) : view === "comparison" ? (
                <ReleaseComparisonWorkbench
                  key={`${data.release_id}:${releaseQuery.data?.manifest?.sha256 ?? "fixture"}:${previousQuery.data?.atlas.release_id ?? "pending"}:${previousQuery.data?.manifest.sha256 ?? ""}`}
                  current={{ atlas: data, manifest: releaseQuery.data?.manifest ?? null }}
                  previous={previousQuery.data ?? null}
                  loading={previousQuery.isLoading}
                  error={previousQuery.error instanceof Error ? previousQuery.error.message : null}
                />
              ) : view === "map" ? (
                <>
                  <div className="map-watermark">
                    RESEARCH
                    <br />
                    FRONTIER
                  </div>
                  <div className="map-axis axis-x" />
                  <div className="map-axis axis-y" />
                  <div className="map-quadrant q1">COMPUTING &amp; METHODS</div>
                  <div className="map-quadrant q2">PHYSICAL SCIENCES</div>
                  <div className="map-quadrant q3">LIFE SCIENCES</div>
                  <div className="map-quadrant q4">SOCIETY &amp; SYSTEMS</div>
                  <AtlasMap topics={topics} />
                  <details className="map-topic-list">
                    <summary>Browse map topics as a list ({topics.length})</summary>
                    <ul>
                      {topics.map((topic) => <li key={topic.id}><button onClick={() => select(topic.id)} aria-pressed={topic.id === selectedId}><span>{topic.name}</span><span>{topic.field} · {topic.papers.toLocaleString()} papers</span></button></li>)}
                    </ul>
                  </details>
                  <div className="map-footer">
                    <span>
                      <i className="legend-dot" /> Topic volume
                    </span>
                    <span>Drag to pan · Scroll to zoom</span>
                  </div>
                </>
              ) : view === "papers" ? (
                <div className="table-panel">
                  <TopicTable topics={topics} />
                </div>
              ) : (
                <AtlasChart topics={topics} view={view} />
              )}
            </div>
          </motion.div>
          <aside className="detail-panel">
            <div className="detail-head">
              <div>
                <span className="eyebrow">
                  {selected ? "TOPIC PROFILE" : "ATLAS OVERVIEW"}
                </span>
                <h2>{selected ? selected.name : "At a glance"}</h2>
              </div>
              {selected && (
                <button
                  className="icon-button"
                  onClick={() => select(null)}
                  aria-label="Close topic details"
                >
                  <X size={16} />
                </button>
              )}
            </div>
            {selected ? (
              <>
                <div className="topic-field">
                  <i style={{ background: selected.color }} />
                  {selected.field}
                </div>
                <div className="stat-grid">
                  <div>
                    <span>PAPERS</span>
                    <b>{selected.papers.toLocaleString()}</b>
                  </div>
                  <div>
                    <span>GROWTH</span>
                    <b className="positive">
                      <ArrowUpRight size={15} />
                      {selected.growth === null ? "—" : `${selected.growth > 0 ? "+" : ""}${(selected.growth * 100).toFixed(0)}%`}
                    </b>
                  </div>
                  <div>
                    <span>ATLAS SHARE</span>
                    <b>{selected.share === null ? "—" : `${(selected.share * 100).toFixed(1)}%`}</b>
                  </div>
                  <div>
                    <span>FIRST YEAR</span>
                    <b>{selected.history[0]?.year}</b>
                  </div>
                </div>
                <div className="mini-section">
                  <div className="section-title">
                    Publication history <ArrowDownRight size={14} />
                  </div>
                  <div className="mini-bars">
                    {selected.history.map((point) => (
                      <div className="mini-bar-col" key={point.year}>
                        <span
                          style={{
                            height: `${Math.max(8, (point.papers / selected.papers) * 76)}%`,
                            background: selected.color,
                          }}
                        />
                        <small>{String(point.year).slice(-2)}</small>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="detail-footnote">{data.synthetic ? "Trend values are generated for the local demo fixture." : "Metrics describe this bounded release; see its corpus and coverage details."}</div>
              </>
            ) : (
              <>
                <p className="detail-intro">
                  A compact view of the current research landscape.
                </p>
                <div className="overview-list">
                  <div>
                    <span>Indexed fields</span>
                    <b>{fields.length}</b>
                  </div>
                  <div>
                    <span>Visible topics</span>
                    <b>{topics.length}</b>
                  </div>
                  <div>
                    <span>Latest year volume</span>
                    <b>
                      {effectiveAggregates?.yearly
                        .at(-1)
                        ?.papers.toLocaleString() ?? "—"}
                    </b>
                  </div>
                </div>
                <div className="detail-callout">
                  <Sparkles size={16} />
                  <span>
                    Select a topic on the map to inspect its trajectory and
                    field.
                  </span>
                </div>
                <div className="detail-footnote">{data.position_method}</div>
              </>
            )}
          </aside>
        </section>
        <footer className="page-foot">
          <span>
            Research Frontier Atlas <span className="foot-sep">·</span>{" "}
            {data.source}
          </span>
          <span>
            <span className="status-dot" /> SYNTHETIC ATLAS · LIVE OPENALEX
            SEARCH
          </span>
        </footer>
      </main>
    </div>
  );
}
