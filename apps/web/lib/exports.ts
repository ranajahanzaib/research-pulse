import type { Atlas, AtlasTopic } from "@/lib/atlas";

export const MAX_EXPORT_BYTES = 10 * 1024 * 1024;
export const MAX_EXPORT_ROWS = 50_000;

function attribution(data: Atlas) {
  if (data.synthetic) return "Synthetic interface fixture; not observed research data";
  if (/openalex/i.test(data.source)) return "OpenAlex metadata, CC0";
  return null;
}

function safeFilename(value: string) {
  return value.toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/(^-+|-+$)/g, "").slice(0, 80) || "atlas";
}

function normalizationNote(data: Atlas) {
  if (data.metric_method) return Object.entries(data.metric_method)
    .map(([name, value]) => `${name}: ${typeof value === "string" ? value : JSON.stringify(value)}`)
    .join("; ");
  return "Release-relative shares; no field or citation normalization supplied.";
}

function saveFile(data: Atlas, filename: string, content: string, mime: string) {
  if (new Blob([content]).size > MAX_EXPORT_BYTES) {
    throw new Error("This export exceeds the 10 MiB limit. Narrow the selected topics and try again.");
  }
  const url = URL.createObjectURL(new Blob([content], { type: mime }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `${safeFilename(data.release_id)}-${filename}`;
  link.click();
  URL.revokeObjectURL(url);
}

export function canExportDataset(data: Atlas) {
  return attribution(data) !== null;
}

export function exportDatasetJson(data: Atlas, topics: AtlasTopic[]) {
  const sourceAttribution = attribution(data);
  if (!sourceAttribution) throw new Error("Redistribution details are unavailable for this release.");
  if (data.works.length > MAX_EXPORT_ROWS) {
    throw new Error("This release exceeds the 50,000 work export limit. Use the published release directly.");
  }
  const topicNames = new Set(topics.map((topic) => topic.name));
  const works = data.works.filter((work) =>
    typeof work.primary_topic !== "string" || topicNames.has(work.primary_topic),
  );
  const payload = {
    export_version: 1,
    exported_at: new Date().toISOString(),
    attribution: sourceAttribution,
    release_id: data.release_id,
    source: data.source,
    corpus: data.corpus,
    position_method: data.position_method,
    coverage: data.coverage,
    quality: data.quality,
    synthetic: data.synthetic,
    selection: { topic_count: topics.length, work_count: works.length },
    metric_units: {
      papers: "works",
      share: "proportion of the release corpus (0–1)",
      growth: "relative endpoint share change (fraction; multiply by 100 for percent)",
      history_papers: "works per publication year",
      history_release_share: "proportion of all release works in that publication year",
    },
    normalization: normalizationNote(data),
    notice: data.notice ?? "Values describe only this release.",
    topics,
    works,
  };
  saveFile(data, "dataset.json", JSON.stringify(payload, null, 2), "application/json;charset=utf-8");
}

function csvCell(value: unknown) {
  if (typeof value === "number") return Number.isFinite(value) ? String(value) : "";
  if (typeof value === "boolean") return String(value);
  const text = value === null || value === undefined ? "" : String(value);
  const protectedText = /^[=+@\t\r-]/.test(text) ? `'${text}` : text;
  return `"${protectedText.replaceAll('"', '""')}"`;
}

export function exportMetricsCsv(data: Atlas, topics: AtlasTopic[]) {
  if (!canExportDataset(data)) throw new Error("Redistribution details are unavailable for this release.");
  if (topics.length > MAX_EXPORT_ROWS) throw new Error("This export exceeds the 50,000 topic limit.");
  const header = ["release_id", "attribution", "source", "corpus", "position_method", "normalization", "synthetic", "topic_id", "topic", "field", "papers", "papers_unit", "share", "share_unit", "growth", "growth_unit", "cohort_year_range"];
  const rows = topics.map((topic) => [
    data.release_id, attribution(data), data.source, data.corpus, data.position_method, normalizationNote(data), data.synthetic, topic.id, topic.name, topic.field,
    topic.papers, "works", topic.share, "proportion (0–1)", topic.growth,
    "relative endpoint change (fraction)", topic.cohort_year_range?.join("–") ?? "",
  ]);
  saveFile(data, "topic-metrics.csv", [header, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n"), "text/csv;charset=utf-8");
}

const xml = (value: unknown) => String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&apos;");

function svgFrame(data: Atlas, title: string, body: string) {
  const attributionText = attribution(data) ?? "Redistribution terms unavailable";
  const description = `${attributionText}. Release ${data.release_id}. ${data.corpus}. Layout: ${data.position_method}. Metrics: ${normalizationNote(data)}.`;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="760" viewBox="0 0 1200 760" role="img" aria-labelledby="title desc"><title id="title">${xml(title)}</title><desc id="desc">${xml(description)}</desc><rect width="1200" height="760" fill="#09121b"/><text x="56" y="58" fill="#e8eef4" font-family="Arial,sans-serif" font-size="26" font-weight="700">${xml(title)}</text><text x="56" y="88" fill="#8fa3b4" font-family="Arial,sans-serif" font-size="14">${xml(data.release_id)} · ${xml(data.source)} · ${xml(data.corpus)}</text>${body}<text x="56" y="730" fill="#9aabba" font-family="Arial,sans-serif" font-size="12">${xml(attributionText)} · ${xml(data.metric_method ?? "Shares are release-relative; growth is endpoint share change.")}</text></svg>`;
}

export function exportViewSvg(data: Atlas, topics: AtlasTopic[], view: string) {
  if (!canExportDataset(data)) throw new Error("Redistribution details are unavailable for this release.");
  if (topics.length > MAX_EXPORT_ROWS) throw new Error("This export exceeds the 50,000 topic limit.");
  if (!topics.length) throw new Error("There are no visible topics to export.");
  let title = "Topic landscape";
  let body = "";
  if (view === "map") {
    body = topics.map((topic) => {
      const x = 80 + topic.x * 10.3;
      const y = 150 + topic.y * 5.1;
      const radius = Math.min(24, 6 + Math.sqrt(topic.papers) * 0.035);
      return `<g><circle cx="${x}" cy="${y}" r="${radius}" fill="${xml(topic.color)}" fill-opacity=".8" stroke="#f0f5fc" stroke-opacity=".5"/><text x="${x + radius + 5}" y="${y + 4}" fill="#dce7ef" font-family="Arial,sans-serif" font-size="12">${xml(topic.name)}</text></g>`;
    }).join("");
  } else if (view === "trends") {
    title = "Research volume by topic";
    const years = [...new Set(topics.flatMap((topic) => topic.history.map((point) => point.year)))].sort((a, b) => a - b);
    const maximum = Math.max(1, ...topics.flatMap((topic) => topic.history.map((point) => point.papers)));
    const x = (year: number) => 100 + ((year - (years[0] ?? 0)) / Math.max(1, (years.at(-1) ?? 1) - (years[0] ?? 0))) * 1000;
    const y = (papers: number) => 650 - (papers / maximum) * 500;
    body = `<line x1="100" y1="650" x2="1100" y2="650" stroke="#75899a"/>${years.map((year) => `<text x="${x(year)}" y="678" fill="#b6c5d0" text-anchor="middle" font-family="Arial,sans-serif" font-size="12">${year}</text>`).join("")}${topics.map((topic) => `<polyline fill="none" stroke="${xml(topic.color)}" stroke-width="3" points="${topic.history.map((point) => `${x(point.year)},${y(point.papers)}`).join(" ")}"/>`).join("")}`;
  } else if (view === "field-mix") {
    title = "Paper counts by field";
    const fields = [...topics.reduce((map, topic) => map.set(topic.field, (map.get(topic.field) ?? 0) + topic.papers), new Map<string, number>())].sort((a, b) => b[1] - a[1]);
    const max = Math.max(1, ...fields.map(([, count]) => count));
    body = fields.map(([field, count], index) => {
      const y = 145 + index * 38;
      return `<text x="56" y="${y + 18}" fill="#c8d4de" font-family="Arial,sans-serif" font-size="13">${xml(field)}</text><rect x="280" y="${y}" width="${Math.round((count / max) * 760)}" height="24" rx="4" fill="#70d6ff"/><text x="${290 + Math.round((count / max) * 760)}" y="${y + 17}" fill="#eaf4fa" font-family="Arial,sans-serif" font-size="12">${count.toLocaleString()} works</text>`;
    }).join("");
  } else if (view === "growth") {
    title = "Growth by topic";
    const ranked = topics.filter((topic): topic is AtlasTopic & { growth: number } => topic.growth !== null)
      .sort((a, b) => b.growth - a.growth).slice(0, 14);
    if (ranked.length === 0) throw new Error("Growth is unavailable because the release has no comparable complete-year shares.");
    const max = Math.max(1, ...ranked.map((topic) => Math.abs(topic.growth)));
    body = ranked.map((topic, index) => {
      const y = 145 + index * 38;
      const width = Math.round((Math.abs(topic.growth) / max) * 640);
      return `<text x="56" y="${y + 18}" fill="#c8d4de" font-family="Arial,sans-serif" font-size="13">${xml(topic.name)}</text><rect x="320" y="${y}" width="${width}" height="24" rx="4" fill="${xml(topic.color)}"/><text x="${330 + width}" y="${y + 17}" fill="#eaf4fa" font-family="Arial,sans-serif" font-size="12">${(topic.growth * 100).toFixed(1)}%</text>`;
    }).join("");
  } else {
    throw new Error("This view does not have a visualization export.");
  }
  saveFile(data, `${safeFilename(view)}.svg`, svgFrame(data, title, body), "image/svg+xml;charset=utf-8");
}
