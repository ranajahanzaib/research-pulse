"use client";

import type { AtlasTopic } from "@/lib/atlas";
import { curveMonotoneX, line, scaleLinear, scalePoint } from "d3";
import dynamic from "next/dynamic";
const EChart = dynamic(() => import("echarts-for-react"), { ssr: false });

type Props = { topics: AtlasTopic[]; view: "trends" | "field-mix" | "growth" };
export function AtlasChart({ topics, view }: Props) {
  if (topics.length === 0) {
    return <div className="chart-card"><p role="status">No topics match the current filters.</p></div>;
  }
  const rankedTopics = topics.filter((topic) => topic.growth !== null);
  if (view === "growth" && rankedTopics.length === 0) {
    return <div className="chart-card"><p role="status">Growth is unavailable because this release has no comparable complete-year shares.</p></div>;
  }
  if (view === "trends") {
    const years = [
      ...new Set(
        topics.flatMap((topic) => topic.history.map((point) => point.year)),
      ),
    ].sort((a, b) => a - b);
    const x = scalePoint<number>().domain(years).range([12, 960]);
    const y = scaleLinear()
      .domain([
        0,
        Math.max(
          ...topics.flatMap((topic) =>
            topic.history.map((point) => point.papers),
          ),
        ) * 1.06,
      ])
      .range([280, 18]);
    const path = line<{ year: number; papers: number }>()
      .x((point) => x(point.year) ?? 0)
      .y((point) => y(point.papers))
      .curve(curveMonotoneX);
    return (
      <div className="chart-card">
        <div className="chart-heading">
          <div>
            <span className="eyebrow">LONGITUDINAL VIEW</span>
            <h2>Research volume by topic</h2>
          </div>
          <span className="chart-note">Annual papers · indexed topics</span>
        </div>
        <svg
          className="trend-chart"
          viewBox="0 0 980 320"
          role="img"
          aria-label="Paper volume trends by research topic; topic names and values are listed below"
        >
          <line x1="12" y1="282" x2="968" y2="282" className="axis-line" />
          {years.map((year) => (
            <g key={year}>
              <line
                x1={x(year)}
                y1="18"
                x2={x(year)}
                y2="282"
                className="grid-line"
              />
              <text
                x={x(year)}
                y="306"
                className="axis-label"
                textAnchor="middle"
              >
                {year}
              </text>
            </g>
          ))}
          {topics.map((topic) => (
            <path
              key={topic.id}
              d={path(topic.history) ?? ""}
              fill="none"
              stroke={topic.color}
              strokeWidth="2.5"
              opacity=".8"
            />
          ))}
        </svg>
        <div className="chart-legend">
          {topics.slice(0, 8).map((topic) => (
            <span key={topic.id}>
              <i style={{ background: topic.color }} />
              {topic.name}
            </span>
          ))}
        </div>
        <details className="chart-data">
          <summary>View trend values as a table</summary>
          <div className="table-wrap"><table><caption>Annual papers by topic</caption><thead><tr><th scope="col">Topic</th>{years.map((year) => <th scope="col" key={year}>{year}</th>)}</tr></thead><tbody>{topics.map((topic) => <tr key={topic.id}><th scope="row">{topic.name}</th>{years.map((year) => <td key={year}>{topic.history.find((point) => point.year === year)?.papers.toLocaleString() ?? "—"}</td>)}</tr>)}</tbody></table></div>
        </details>
      </div>
    );
  }
  const byField = Object.values(
    topics.reduce<
      Record<
        string,
        { name: string; value: number; itemStyle: { color: string } }
      >
    >((result, topic) => {
      const row = result[topic.field] ?? {
        name: topic.field,
        value: 0,
        itemStyle: { color: topic.color },
      };
      if (view === "growth" && topic.growth === null) return result;
      row.value += view === "field-mix" ? topic.papers : (topic.growth ?? 0) * 100;
      result[topic.field] = row;
      return result;
    }, {}),
  );
  const option =
    view === "field-mix"
      ? {
          tooltip: { trigger: "item" },
          aria: { enabled: true, decal: { show: true } },
          legend: { bottom: 0, textStyle: { color: "#a2aec0" } },
          series: [
            {
              type: "pie",
              radius: ["54%", "78%"],
              avoidLabelOverlap: true,
              label: { color: "#e8edf5", formatter: "{b}" },
              data: byField,
            },
          ],
        }
      : {
          tooltip: { trigger: "axis" },
          aria: { enabled: true, decal: { show: true } },
          grid: { left: 150, right: 28, top: 18, bottom: 25 },
          xAxis: {
            type: "value",
            axisLabel: { color: "#a2aec0", formatter: "{value}%" },
            splitLine: { lineStyle: { color: "#ffffff12" } },
          },
          yAxis: {
            type: "category",
            data: [...rankedTopics]
              .sort((a, b) => (b.growth ?? 0) - (a.growth ?? 0))
              .map((topic) => topic.name),
            axisLabel: { color: "#c4cfdd" },
            axisLine: { show: false },
          },
          series: [
            {
              type: "bar",
              data: [...rankedTopics]
                .sort((a, b) => (b.growth ?? 0) - (a.growth ?? 0))
                .map((topic) => ({
                  value: (topic.growth ?? 0) * 100,
                  itemStyle: { color: topic.color, borderRadius: [0, 5, 5, 0] },
                })),
              barWidth: 15,
            },
          ],
        };
  return (
    <div className="chart-card">
      <div className="chart-heading">
        <div>
          <span className="eyebrow">
            {view === "field-mix" ? "CORPUS COMPOSITION" : "MOMENTUM"}
          </span>
          <h2>
            {view === "field-mix"
              ? "Papers across fields"
              : "Fastest growing topics"}
          </h2>
        </div>
        <span className="chart-note">
          {view === "field-mix"
            ? "Topic counts grouped by field"
            : "Release-relative endpoint share change"}
        </span>
      </div>
      <EChart option={option} style={{ height: 340, width: "100%" }} notMerge />
      <details className="chart-data">
        <summary>View chart values as a table</summary>
        <div className="table-wrap"><table><caption>{view === "field-mix" ? "Paper counts by field" : "Growth by topic"}</caption><thead><tr><th scope="col">{view === "field-mix" ? "Field" : "Topic"}</th><th scope="col">Value</th></tr></thead><tbody>{(view === "field-mix" ? byField : [...rankedTopics].sort((a, b) => (b.growth ?? 0) - (a.growth ?? 0)).map((topic) => ({ name: topic.name, value: (topic.growth ?? 0) * 100 }))).map((row) => <tr key={row.name}><th scope="row">{row.name}</th><td>{view === "field-mix" ? row.value.toLocaleString() : `${row.value > 0 ? "+" : ""}${row.value.toFixed(0)}%`}</td></tr>)}</tbody></table></div>
      </details>
    </div>
  );
}
