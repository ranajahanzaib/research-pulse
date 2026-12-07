"use client";

import { useState } from "react";
import type { Atlas } from "@/lib/atlas";

export function CitationWorkbench({ atlas }: { atlas: Atlas }) {
  const [selectedId, setSelectedId] = useState("");
  const citation = atlas.citation_intelligence;
  const rows = (citation?.attention_gap ?? []).slice().sort((a, b) => b.year - a.year || a.topic.localeCompare(b.topic)).slice(0, 60);
  const flows = (citation?.citation_flows ?? []).slice().sort((a, b) => b.observed_reference_edges - a.observed_reference_edges).slice(0, 20);
  const works = atlas.works.map((work) => work as Record<string, unknown>)
    .filter((work) => typeof work.id === "string")
    .sort((a, b) => String(a.title ?? a.id).localeCompare(String(b.title ?? b.id)));
  const selected = works.find((work) => work.id === selectedId) ?? works[0];
  const related = selected ? (citation?.edges ?? []).filter((edge) =>
    edge.source_id === selected.id || edge.target_id === selected.id,
  ) : [];
  const byId = new Map(works.map((work) => [String(work.id), work]));
  const neighbors = related.map((edge) => ({ edge, work: byId.get(edge.source_id === selected?.id ? edge.target_id : edge.source_id) }));
  if (!citation) return <div className="empty-state">Citation analytics are unavailable in this release.</div>;
  return <div className="concept-workbench">
    <section className="concept-overview">
      <div><span>IN RELEASE</span><strong>{citation.coverage.release_works.toLocaleString()}</strong><small>works</small></div>
      <div><span>OBSERVED EDGES</span><strong>{citation.coverage.observed_within_release_edges.toLocaleString()}</strong><small>deduplicated links</small></div>
      <div><span>REFERENCES OUTSIDE</span><strong>{citation.coverage.references_outside_release.toLocaleString()}</strong><small>targets not in release</small></div>
    </section>
    <p className="concept-method">All links are direct reference-list edges with both works in this bounded release. Window counts are shown on work records and exposed through the API only when the full window is complete. Lifetime citation totals are not used for historical activity.</p>
    <div className="concept-grid">
      <section className="concept-card">
        <div className="concept-card-head"><div><span className="eyebrow">PUBLICATIONS VS CITATION ACTIVITY</span><h3>Attention gap by topic and year</h3></div></div>
        {!rows.length ? <small>No dated topic records are available.</small> : <div className="citation-table"><div className="citation-table-head"><span>Topic · year</span><span>Papers</span><span>Cites</span><span>Paper growth</span><span>Cite growth</span><span>Gap</span></div>{rows.map((row) => { const pct = (value: number | null) => value === null ? "—" : `${value > 0 ? "+" : ""}${(value * 100).toFixed(0)}%`; return <div className="citation-table-row" key={`${row.topic}-${row.year}`}><span><b>{row.topic}</b><small>{row.year}</small></span><strong>{row.publications.toLocaleString()}</strong><strong>{row.observed_incoming_citations.toLocaleString()}</strong><span>{pct(row.publication_growth)}</span><span>{pct(row.citation_activity_growth)}</span><b>{pct(row.growth_gap)}</b></div>; })}</div>}
      </section>
      <section className="concept-card">
        <div className="concept-card-head"><div><span className="eyebrow">FIELD FLOWS</span><h3>Observed cross-field links</h3></div></div>
        {!flows.length ? <small>No within-release citation links are available.</small> : <ul>{flows.map((flow) => <li key={`${flow.source_field}-${flow.target_field}`}><b>{flow.source_field} → {flow.target_field}</b><span>{flow.observed_reference_edges.toLocaleString()} edges</span></li>)}</ul>}
        <p>Publication and citation activity are paired for each topic and publication year. Citation neighborhoods and edge records are available in the versioned API.</p>
      </section>
      <section className="concept-card citation-neighborhood">
        <div className="concept-card-head"><div><span className="eyebrow">DIRECT NEIGHBORHOOD</span><h3>Explore a work&apos;s citation links</h3></div></div>
        {!works.length ? <small>This release does not include indexed works for neighborhood display.</small> : <>
          <label className="citation-select-label" htmlFor="citation-work">Select a work</label>
          <select id="citation-work" value={String(selected?.id ?? "")} onChange={(event) => setSelectedId(event.target.value)}>
            {works.map((work) => <option key={String(work.id)} value={String(work.id)}>{String(work.title ?? work.id)}</option>)}
          </select>
          <small>{neighbors.length} observed direct links · in-release only</small>
          <ul>{neighbors.map(({ edge, work }) => <li key={`${edge.source_id}-${edge.target_id}`}><b>{edge.source_id === selected?.id ? "References" : "Cited by"}</b><span>{String(work?.title ?? (edge.source_id === selected?.id ? edge.target_id : edge.source_id))}</span></li>)}</ul>
        </>}
      </section>
    </div>
  </div>;
}
