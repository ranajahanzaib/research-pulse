"use client";

import { useMemo, useState } from "react";
import type { AtlasConcept, ConceptCoverage } from "@/lib/atlas";

const COLORS = ["#70d6ff", "#f3aa66", "#79d78e", "#b7a1fa", "#ff897f", "#e985bb", "#55c9b1", "#e6d36f"];

function fieldColor(field: string) {
  let hash = 0;
  for (const char of field) hash = (hash * 31 + char.charCodeAt(0)) | 0;
  return COLORS[Math.abs(hash) % COLORS.length];
}

export function ConceptWorkbench({
  concepts,
  coverage,
  source,
  corpus,
  synthetic,
}: {
  concepts: AtlasConcept[];
  coverage?: ConceptCoverage;
  source: string;
  corpus: string;
  synthetic: boolean;
}) {
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const filtered = useMemo(() => concepts.filter((concept) =>
    `${concept.label} ${concept.fields.join(" ")}`.toLowerCase().includes(search.trim().toLowerCase()),
  ), [concepts, search]);
  const selected = filtered.find((concept) => concept.id === selectedId) ?? filtered[0] ?? null;
  const years = selected ? [...new Set(selected.adoption.map((row) => row.year))].sort((a, b) => a - b) : [];
  const fields = selected ? [...new Set(selected.adoption.map((row) => row.field))].sort((a, b) => a.localeCompare(b)) : [];
  const maximumShare = selected ? Math.max(0.01, ...selected.adoption.map((row) => row.share)) : 1;
  const x = (year: number) => 68 + ((year - (years[0] ?? 0)) / Math.max(1, (years.at(-1) ?? 1) - (years[0] ?? 0))) * 665;
  const y = (share: number) => 250 - (share / maximumShare) * 190;

  return (
    <section className="concept-workbench" aria-label="Concept migration workbench">
      <header className="concept-header">
        <div>
          <span className="eyebrow">ABSTRACT EVIDENCE · {source}</span>
          <h2>Concept migration</h2>
          <p>{corpus}</p>
        </div>
        <span className={synthetic ? "concept-scope synthetic" : "concept-scope"}>
          {synthetic ? "Synthetic release" : "Bounded release"}
        </span>
      </header>

      <div className="concept-coverage" aria-label="Concept analysis coverage">
        <div><span>Works in release</span><b>{coverage?.release_works ?? 0}</b></div>
        <div><span>Abstracts available</span><b>{coverage?.abstracts_available ?? 0}</b></div>
        <div><span>Eligible abstracts</span><b>{coverage?.eligible_abstracts ?? 0}</b></div>
        <div><span>Concepts retained</span><b>{coverage?.concepts_retained ?? concepts.length}</b></div>
      </div>
      <p className="concept-method">
        {coverage?.method ?? "Concepts require abstract text, a known field, and a complete publication year."}{" "}
        Retention requires at least {coverage?.thresholds.minimum_documents ?? 2} works, {coverage?.thresholds.minimum_fields ?? 2} fields,
        and {coverage?.thresholds.minimum_complete_years ?? 2} complete years. Adoption shares use abstract-covered works in each field and year.
      </p>

      {concepts.length === 0 ? (
        <div className="concept-empty" role="status">
          <b>No concepts meet the cross-field adoption thresholds.</b>
          <span>This release may have limited abstract coverage or too few complete years. Coverage above shows which inputs were available.</span>
        </div>
      ) : (
        <div className="concept-layout">
          <aside className="concept-browser" aria-label="Extracted concepts">
            <label htmlFor="concept-search">Filter concepts</label>
            <input id="concept-search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search concepts or fields" />
            <div className="concept-count">{filtered.length} of {concepts.length} concepts</div>
            <ul>
              {filtered.map((concept) => (
                <li key={concept.id}>
                  <button className={selected?.id === concept.id ? "selected" : ""} aria-pressed={selected?.id === concept.id} onClick={() => setSelectedId(concept.id)}>
                    <b>{concept.label}</b>
                    <span>{concept.documents.toLocaleString()} works · {concept.fields.length} fields</span>
                  </button>
                </li>
              ))}
            </ul>
          </aside>

          {selected ? (
            <div className="concept-detail">
              <div className="concept-detail-heading">
                <div><span className="eyebrow">{selected.documents.toLocaleString()} ABSTRACT MENTIONS</span><h3>{selected.label}</h3></div>
                <span>{selected.year_range[0]}–{selected.year_range[1]}</span>
              </div>
              <div className="concept-chart-wrap">
                <svg className="concept-chart" viewBox="0 0 780 290" role="img" aria-label={`Annual abstract mention shares for ${selected.label} by field`}>
                  <title>{selected.label} adoption by field</title>
                  <desc>Shares use abstract-covered works in the same field and complete publication year as the denominator.</desc>
                  <line x1="68" y1="250" x2="746" y2="250" className="axis-line" />
                  {[0, 0.25, 0.5, 0.75, 1].map((step) => {
                    const pointY = 250 - step * 190;
                    return <g key={step}><line x1="68" y1={pointY} x2="746" y2={pointY} className="grid-line" /><text x="56" y={pointY + 4} className="axis-label" textAnchor="end">{(maximumShare * step * 100).toFixed(0)}%</text></g>;
                  })}
                  {years.map((year) => <text key={year} x={x(year)} y="273" className="axis-label" textAnchor="middle">{year}</text>)}
                  {fields.map((field) => {
                    const points = selected.adoption.filter((row) => row.field === field).sort((a, b) => a.year - b.year);
                    return <g key={field}>
                      {points.length > 1 && <polyline fill="none" stroke={fieldColor(field)} strokeWidth="3" points={points.map((row) => `${x(row.year)},${y(row.share)}`).join(" ")} />}
                      {points.map((row) => <g key={`${field}-${row.year}`}><circle cx={x(row.year)} cy={y(row.share)} r="5" fill={fieldColor(field)}><title>{field}, {row.year}: {(row.share * 100).toFixed(1)}%</title></circle></g>)}
                    </g>;
                  })}
                </svg>
                <div className="concept-legend">{fields.map((field) => <span key={field}><i style={{ background: fieldColor(field) }} />{field}</span>)}</div>
              </div>

              <details className="concept-data">
                <summary>View field and year denominators</summary>
                <div className="table-wrap"><table><caption>Concept adoption within release abstract cohorts</caption><thead><tr><th scope="col">Year</th><th scope="col">Field</th><th scope="col">Works mentioning concept</th><th scope="col">Abstract cohort</th><th scope="col">Share</th></tr></thead><tbody>
                  {selected.adoption.map((row) => <tr key={`${row.field}-${row.year}`}><td>{row.year}</td><td>{row.field}</td><td>{row.works}</td><td>{row.cohort_works}</td><td>{(row.share * 100).toFixed(1)}%</td></tr>)}
                </tbody></table></div>
              </details>

              <div className="concept-evidence-grid">
                <section className="concept-evidence">
                  <span className="eyebrow">OBSERVED CITATION FLOWS</span>
                  <p>Direct reference-list edges between works in this release.</p>
                  {selected.citation_flows.length === 0 ? <small>No in-release references connect this concept’s works.</small> : <ul>{selected.citation_flows.map((flow) => <li key={`${flow.source_field}-${flow.target_field}`}><b>{flow.source_field} → {flow.target_field}</b><span>{flow.observed_reference_edges.toLocaleString()} observed edges</span></li>)}</ul>}
                </section>
                <section className="concept-evidence inferred">
                  <span className="eyebrow">INFERRED ABSTRACT CO-MENTIONS</span>
                  <p>These associations share abstracts; they are not citation edges.</p>
                  {selected.related_concepts.length === 0 ? <small>No other retained concepts co-occur in these abstracts.</small> : <ul>{selected.related_concepts.map((related) => <li key={related.concept}><b>{related.concept}</b><span>{related.shared_abstracts.toLocaleString()} shared abstracts</span></li>)}</ul>}
                </section>
              </div>

              <section className="concept-publications">
                <span className="eyebrow">REPRESENTATIVE PUBLICATIONS</span>
                <p>One earliest available example per field, followed by dated examples from this release.</p>
                <ul>{selected.representative_works.map((work) => <li key={work.id}>
                  <div><b>{work.title || "Untitled work"}</b><span>{work.year ?? "Year unavailable"} · {work.field}</span></div>
                  {work.doi && <a href={`https://doi.org/${encodeURIComponent(work.doi)}`} target="_blank" rel="noreferrer">DOI</a>}
                </li>)}</ul>
              </section>
            </div>
          ) : <p className="concept-empty" role="status">No concepts match this search.</p>}
        </div>
      )}
      <p className="concept-footnote">Concepts are lexical phrases extracted from release abstracts. Adoption describes this release’s abstract-covered cohorts, not global prevalence or semantic similarity.</p>
    </section>
  );
}
