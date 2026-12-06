"use client";

import { AtlasChart } from "@/components/atlas-chart";
import { AtlasMap } from "@/components/atlas-map";
import { OpenAlexSearch } from "@/components/openalex-search";
import { TopicTable } from "@/components/topic-table";
import { Button } from "@/components/ui/button";
import { atlasSchema, type Atlas } from "@/lib/atlas";
import { useAtlasStore } from "@/lib/atlas-store";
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
  Layers3,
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
  { id: "openalex", label: "Live OpenAlex", icon: Search },
] as const;

export function AtlasWorkspace() {
  const { data, isLoading, error } = useQuery<Atlas>({
    queryKey: ["atlas", "fixture-v1"],
    queryFn: async () => atlasSchema.parse(rawFixture),
  });
  const selectedId = useAtlasStore((state) => state.selectedTopicId);
  const activeFields = useAtlasStore((state) => state.activeFields);
  const view = useAtlasStore((state) => state.view);
  const query = useAtlasStore((state) => state.query);
  const select = useAtlasStore((state) => state.selectTopic);
  const toggleField = useAtlasStore((state) => state.toggleField);
  const setView = useAtlasStore((state) => state.setView);
  const setQuery = useAtlasStore((state) => state.setQuery);
  const [aggregates, setAggregates] = useState<Aggregates | null>(null);
  const [theme, setTheme] = useState<"dark" | "light">("dark");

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
        The atlas fixture did not match its data schema.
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
                onClick={() => setView(item.id)}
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
              <b>Frontier watch</b>
              <span>Track emerging areas</span>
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
            <div className="release-select">
              <Database size={15} />
              <span>Bundled demo · 2025</span>
              <ChevronDown size={14} />
            </div>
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
                {data.year_range[0]}—{data.year_range[1]}
              </strong>
            </div>
          </div>
        </section>

        <div className="notice" role="note">
          <span className="notice-icon">
            <CircleHelp size={15} />
          </span>
          <span>
            <b>Atlas charts use a synthetic fixture</b> — illustrative values
            and hand-set positions. Open Live OpenAlex for real search results.
          </span>
          <button
            onClick={(event) => event.currentTarget.parentElement?.remove()}
            aria-label="Dismiss notice"
          >
            <X size={15} />
          </button>
        </div>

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
                      : "Explore the fixture across topic and field dimensions"}
                </div>
              </div>
              {view !== "openalex" && (
                <label className="search-box">
                  <Search size={15} />
                  <input
                    aria-label="Search topics"
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder="Search topics"
                  />
                  <kbd>⌘ K</kbd>
                </label>
              )}
            </div>
            <div className="map-stage">
              {view === "openalex" ? (
                <OpenAlexSearch />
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
                      {(selected.growth * 100).toFixed(0)}%
                    </b>
                  </div>
                  <div>
                    <span>ATLAS SHARE</span>
                    <b>{(selected.share * 100).toFixed(1)}%</b>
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
                <div className="detail-footnote">
                  Trend values are generated for the local demo fixture.
                </div>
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
