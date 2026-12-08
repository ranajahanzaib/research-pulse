"use client";

import type { Atlas } from "@/lib/atlas";
import type { ReleaseManifest } from "@/lib/releases";
import { useMemo, useState } from "react";

type TopicMapping = { previousId: string; currentId: string };

export function InterdisciplinarityWorkbench({ atlas }: { atlas: Atlas }) {
  const citation = atlas.citation_intelligence;
  const flows = citation?.citation_flows ?? [];
  const crossField = flows.filter((flow) => flow.source_field !== flow.target_field)
    .sort((a, b) => b.observed_reference_edges - a.observed_reference_edges);
  const crossEdges = crossField.reduce((total, flow) => total + flow.observed_reference_edges, 0);
  const totalEdges = citation?.coverage.observed_within_release_edges ?? 0;
  const fieldCount = new Set(crossField.flatMap((flow) => [flow.source_field, flow.target_field])).size;

  return <section className="concept-workbench" aria-label="Interdisciplinarity workbench">
    <header className="concept-header">
      <div><span className="eyebrow">{atlas.source} · {atlas.release_id}</span><h2>Interdisciplinary connections</h2><p>{atlas.corpus}</p></div>
      <span className={atlas.synthetic ? "concept-scope synthetic" : "concept-scope"}>{atlas.synthetic ? "Synthetic release" : "Bounded release"}</span>
    </header>
    {!citation ? <div className="concept-empty" role="status"><b>Citation-flow data is unavailable.</b><span>This release has no supported measure for this view.</span></div> : <>
      <div className="concept-coverage" aria-label="Interdisciplinary connection coverage">
        <div><span>Works in release</span><b>{citation.coverage.release_works.toLocaleString()}</b></div>
        <div><span>Observed in-release edges</span><b>{totalEdges.toLocaleString()}</b></div>
        <div><span>Cross-field edges</span><b>{crossEdges.toLocaleString()}</b></div>
        <div><span>Connected fields</span><b>{fieldCount.toLocaleString()}</b></div>
      </div>
      <p className="concept-method">Cross-field connections count direct reference-list links between differently assigned fields. They are a release-bounded citation signal, not a measure of coauthorship or complete interdisciplinary activity.</p>
      <div className="concept-card">
        <div className="concept-card-head"><div><span className="eyebrow">OBSERVED CROSS-FIELD FLOWS</span><h3>References between fields</h3></div><span>{totalEdges ? `${(crossEdges / totalEdges * 100).toFixed(1)}% of observed edges` : "No observed edges"}</span></div>
        {!crossField.length ? <small>No cross-field reference edges are available in this release.</small> : <div className="table-wrap"><table><caption>Direct reference edges by source and target field</caption><thead><tr><th scope="col">Citing field</th><th scope="col">Referenced field</th><th scope="col">Observed edges</th></tr></thead><tbody>{crossField.map((flow) => <tr key={`${flow.source_field}-${flow.target_field}`}><th scope="row">{flow.source_field}</th><td>{flow.target_field}</td><td>{flow.observed_reference_edges.toLocaleString()}</td></tr>)}</tbody></table></div>}
      </div>
      <p className="concept-footnote">Coverage: {citation.coverage.reference_lists_known.toLocaleString()} known reference lists; {citation.coverage.references_outside_release.toLocaleString()} reference targets are outside this release.</p>
    </>}
  </section>;
}

type ComparisonRelease = { atlas: Atlas; manifest: ReleaseManifest | null };

export function ReleaseComparisonWorkbench({ current, previous, loading, error }: { current: ComparisonRelease; previous: ComparisonRelease | null; loading: boolean; error: string | null }) {
  const currentAtlas = current.atlas;
  const previousAtlas = previous?.atlas;
  const storageKey = previousAtlas ? `atlas-topic-mappings:${previousAtlas.release_id}:${previous?.manifest?.sha256 ?? "unknown"}:${currentAtlas.release_id}:${current.manifest?.sha256 ?? "unknown"}` : "";
  const [mappings, setMappings] = useState<TopicMapping[]>(() => {
    if (typeof window === "undefined" || !storageKey) return [];
    try {
      const stored: unknown = JSON.parse(window.localStorage.getItem(storageKey) ?? "[]");
      return Array.isArray(stored) ? stored.filter((item): item is TopicMapping =>
        !!item && typeof item === "object" && typeof item.previousId === "string" && typeof item.currentId === "string",
      ) : [];
    } catch { return []; }
  });
  const [previousId, setPreviousId] = useState("");
  const [currentId, setCurrentId] = useState("");

  const comparison = useMemo(() => {
    if (!previousAtlas) return { rows: [], removed: [], added: [] };
    const oldById = new Map(previousAtlas.topics.map((topic) => [topic.id, topic]));
    const newById = new Map(currentAtlas.topics.map((topic) => [topic.id, topic]));
    const currentByName = new Map(currentAtlas.topics.map((topic) => [topic.name.trim().toLocaleLowerCase(), topic]));
    const oldMatched = new Set<string>();
    const newMatched = new Set<string>();
    const rows: { oldName: string; newName: string; oldField: string; newField: string; oldPapers: number; newPapers: number; oldShare: number | null; newShare: number | null; match: string }[] = [];
    for (const oldTopic of previousAtlas.topics) {
      const next = currentByName.get(oldTopic.name.trim().toLocaleLowerCase());
      if (!next) continue;
      oldMatched.add(oldTopic.id); newMatched.add(next.id);
      rows.push({ oldName: oldTopic.name, newName: next.name, oldField: oldTopic.field, newField: next.field,
        oldPapers: oldTopic.papers, newPapers: next.papers, oldShare: oldTopic.share, newShare: next.share, match: "Exact label" });
    }
    for (const mapping of mappings) {
      const oldTopic = oldById.get(mapping.previousId); const next = newById.get(mapping.currentId);
      if (!oldTopic || !next || oldMatched.has(oldTopic.id) || newMatched.has(next.id)) continue;
      oldMatched.add(oldTopic.id); newMatched.add(next.id);
      rows.push({ oldName: oldTopic.name, newName: next.name, oldField: oldTopic.field, newField: next.field,
        oldPapers: oldTopic.papers, newPapers: next.papers, oldShare: oldTopic.share, newShare: next.share, match: "Manual review" });
    }
    rows.sort((a, b) => Math.abs(b.newPapers - b.oldPapers) - Math.abs(a.newPapers - a.oldPapers) || a.oldName.localeCompare(b.oldName));
    return { rows, removed: previousAtlas.topics.filter((topic) => !oldMatched.has(topic.id)), added: currentAtlas.topics.filter((topic) => !newMatched.has(topic.id)) };
  }, [currentAtlas, mappings, previousAtlas]);

  function saveMapping() {
    if (!storageKey || !previousId || !currentId) return;
    const next = [...mappings.filter((mapping) => mapping.previousId !== previousId && mapping.currentId !== currentId), { previousId, currentId }];
    setMappings(next);
    window.localStorage.setItem(storageKey, JSON.stringify(next));
    setPreviousId(""); setCurrentId("");
  }

  function removeMapping(mapping: TopicMapping) {
    const next = mappings.filter((item) => item.previousId !== mapping.previousId || item.currentId !== mapping.currentId);
    setMappings(next);
    if (storageKey) window.localStorage.setItem(storageKey, JSON.stringify(next));
  }

  return <section className="concept-workbench" aria-label="Release comparison and topic migration">
    <header className="concept-header"><div><span className="eyebrow">VERSIONED RELEASES</span><h2>Compare releases and review topic changes</h2><p>Current: {currentAtlas.release_id} · {currentAtlas.corpus}</p></div><span className={currentAtlas.synthetic ? "concept-scope synthetic" : "concept-scope"}>{currentAtlas.synthetic ? "Synthetic release" : "Bounded release"}</span></header>
    {loading ? <div className="concept-empty" role="status"><b>Loading the previous release…</b><span>Its manifest and digest are being checked before comparison.</span></div> : error ? <div className="concept-empty" role="alert"><b>The previous release could not be verified.</b><span>{error}</span></div> : !previousAtlas ? <div className="concept-empty" role="status"><b>No previous published release is available.</b><span>Release comparisons appear after a later release is promoted. The bundled fixture is not compared with research data.</span></div> : <>
      <div className="release-compare-cards">
        {[{ label: "Previous", value: previousAtlas, manifest: previous?.manifest ?? null }, { label: "Current", value: currentAtlas, manifest: current.manifest }].map(({ label, value, manifest }) => <div key={label} className="concept-card"><span className="eyebrow">{label.toUpperCase()} · {value.release_id}</span><h3>{value.corpus}</h3><p>{(value.coverage.works ?? value.works.length).toLocaleString()} works · {value.coverage.topics_in_atlas.toLocaleString()} topics · {value.year_range?.join("–") ?? "Year range unavailable"}</p>{manifest && <small>{manifest.bytes.toLocaleString()} bytes · SHA-256 {manifest.sha256.slice(0, 12)}…</small>}</div>)}
      </div>
      <p className="concept-method">Counts and shares describe separate bounded releases. Corpus scope or coverage may differ, so changes are not estimates of global growth. Exact labels are matched automatically; use manual review for a likely renamed topic. A manual match is saved in this browser for this release pair.</p>
      <div className="concept-coverage" aria-label="Release comparison summary">
        <div><span>Same-label or reviewed pairs</span><b>{comparison.rows.length.toLocaleString()}</b></div>
        <div><span>Unmatched previous topics</span><b>{comparison.removed.length.toLocaleString()}</b></div>
        <div><span>Unmatched current topics</span><b>{comparison.added.length.toLocaleString()}</b></div>
        <div><span>Manual review pairs</span><b>{mappings.length.toLocaleString()}</b></div>
      </div>
      {(comparison.removed.length > 0 || comparison.added.length > 0) && <section className="concept-card migration-map">
        <div className="concept-card-head"><div><span className="eyebrow">REVIEW A POSSIBLE RENAME</span><h3>Match unmatched topic labels</h3></div></div>
        <div className="migration-controls"><label>Previous topic<select aria-label="Previous topic to map" value={previousId} onChange={(event) => setPreviousId(event.target.value)}><option value="">Choose a previous topic</option>{comparison.removed.map((topic) => <option key={topic.id} value={topic.id}>{topic.name} · {topic.field}</option>)}</select></label><span aria-hidden="true">→</span><label>Current topic<select aria-label="Current topic to map" value={currentId} onChange={(event) => setCurrentId(event.target.value)}><option value="">Choose a current topic</option>{comparison.added.map((topic) => <option key={topic.id} value={topic.id}>{topic.name} · {topic.field}</option>)}</select></label><button type="button" disabled={!previousId || !currentId} onClick={saveMapping}>Save reviewed match</button></div>
      </section>}
      <section className="concept-card">
        <div className="concept-card-head"><div><span className="eyebrow">TOPIC EVOLUTION</span><h3>Topic counts and release-relative shares</h3></div></div>
        {!comparison.rows.length ? <small>No exact-label or reviewed topic matches are available.</small> : <div className="table-wrap"><table><caption>Topic measures across the selected release pair</caption><thead><tr><th scope="col">Previous topic</th><th scope="col">Current topic</th><th scope="col">Match</th><th scope="col">Fields</th><th scope="col">Previous works</th><th scope="col">Current works</th><th scope="col">Change</th><th scope="col">Share change</th></tr></thead><tbody>{comparison.rows.map((row) => <tr key={`${row.oldName}-${row.newName}`}><th scope="row">{row.oldName}</th><td>{row.newName}</td><td>{row.match}</td><td>{row.oldField === row.newField ? row.newField : `${row.oldField} → ${row.newField}`}</td><td>{row.oldPapers.toLocaleString()}</td><td>{row.newPapers.toLocaleString()}</td><td>{row.newPapers - row.oldPapers > 0 ? "+" : ""}{(row.newPapers - row.oldPapers).toLocaleString()}</td><td>{row.oldShare === null || row.newShare === null ? "—" : `${((row.newShare - row.oldShare) * 100).toFixed(2)} pp`}</td></tr>)}</tbody></table></div>}
      </section>
      {mappings.length > 0 && <section className="concept-card"><div className="concept-card-head"><div><span className="eyebrow">LOCAL REVIEW MAPPINGS</span><h3>Confirmed for this browser</h3></div></div><ul>{mappings.map((mapping) => <li key={`${mapping.previousId}-${mapping.currentId}`}><span>{previousAtlas.topics.find((topic) => topic.id === mapping.previousId)?.name ?? mapping.previousId} → {currentAtlas.topics.find((topic) => topic.id === mapping.currentId)?.name ?? mapping.currentId}</span><button type="button" onClick={() => removeMapping(mapping)}>Remove</button></li>)}</ul></section>}
      <p className="concept-footnote">Topic matches are descriptive review links, not a claim that concepts are semantically equivalent. Shares use each release’s own primary-topic denominator. Neither release is treated as a representative global corpus.</p>
    </>}
  </section>;
}
