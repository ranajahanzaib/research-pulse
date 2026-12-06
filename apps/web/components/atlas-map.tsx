"use client";

import type { AtlasTopic } from "@/lib/atlas";
import { useAtlasStore } from "@/lib/atlas-store";
import { COORDINATE_SYSTEM, OrthographicView } from "@deck.gl/core";
import { ScatterplotLayer } from "@deck.gl/layers";
import DeckGL from "@deck.gl/react";

export function AtlasMap({ topics }: { topics: AtlasTopic[] }) {
  const selected = useAtlasStore((state) => state.selectedTopicId);
  const select = useAtlasStore((state) => state.selectTopic);
  const layer = new ScatterplotLayer<AtlasTopic>({
    id: "frontier-topics",
    data: topics,
    coordinateSystem: COORDINATE_SYSTEM.CARTESIAN,
    getPosition: (topic) => [topic.x, -topic.y],
    getRadius: (topic) =>
      (topic.id === selected ? 2.5 : 1.35) + Math.sqrt(topic.papers) * 0.018,
    radiusUnits: "pixels",
    radiusMinPixels: 5,
    radiusMaxPixels: 24,
    getFillColor: (topic) =>
      topic.id === selected
        ? [242, 148, 84, 245]
        : [...hexToRgb(topic.color), 205],
    getLineColor: [240, 245, 252, 90],
    stroked: true,
    lineWidthMinPixels: 1,
    pickable: true,
    autoHighlight: true,
    highlightColor: [255, 255, 255, 120],
    onClick: (info) => {
      if (info.object) select(info.object.id);
    },
  });
  return (
    <div className="map-canvas" aria-hidden="true">
      <DeckGL
        views={new OrthographicView({ id: "atlas", controller: true })}
        initialViewState={{ target: [50, -45, 0], zoom: 1.7 }}
        layers={[layer]}
        getTooltip={({ object }) =>
          object
            ? `${object.name} · ${object.field} · ${object.papers.toLocaleString()} papers`
            : null
        }
      />
    </div>
  );
}
function hexToRgb(hex: string): [number, number, number] {
  const value = Number.parseInt(hex.replace("#", ""), 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}
