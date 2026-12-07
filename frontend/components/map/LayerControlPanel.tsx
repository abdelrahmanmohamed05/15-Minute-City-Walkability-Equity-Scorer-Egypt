"use client";

import { Eye, EyeOff, Layers } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { POI_CATEGORIES, THEMATIC_LAYER_SPECS, type ThematicLayerName } from "@/lib/map/layerSpecs";
import type { SpatialLayerMetadata } from "@/types";

type Props = {
  availableLayers: SpatialLayerMetadata[];
  activeThematicLayer: ThematicLayerName | null;
  onSelectThematicLayer: (layer: ThematicLayerName | null) => void;
  showBoundary: boolean;
  onToggleBoundary: () => void;
  showPois: boolean;
  onTogglePois: () => void;
  selectedPoiCategories: string[];
  onTogglePoiCategory: (cat: string) => void;
  showIsochrones: boolean;
  onToggleIsochrones: () => void;
  isochroneThreshold: 5 | 10 | 15;
  onChangeIsochroneThreshold: (t: 5 | 10 | 15) => void;
  layerOpacity: number;
  onChangeOpacity: (opacity: number) => void;
  loadingLayers: Record<string, boolean>;
};

export function LayerControlPanel({
  availableLayers,
  activeThematicLayer,
  onSelectThematicLayer,
  showBoundary,
  onToggleBoundary,
  showPois,
  onTogglePois,
  selectedPoiCategories,
  onTogglePoiCategory,
  showIsochrones,
  onToggleIsochrones,
  isochroneThreshold,
  onChangeIsochroneThreshold,
  layerOpacity,
  onChangeOpacity,
  loadingLayers,
}: Props) {
  const metaMap = new Map(availableLayers.map((l) => [l.layer_name, l]));
  const primarySpecs = THEMATIC_LAYER_SPECS.filter(
    (s) => s.layerName !== "pois" && s.layerName !== "isochrones"
  );

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Layers className="h-4 w-4 text-teal-700" aria-hidden="true" />
            <CardTitle className="text-sm">Spatial Layers</CardTitle>
          </div>
          {activeThematicLayer && (
            <button
              type="button"
              onClick={() => onSelectThematicLayer(null)}
              className="text-xs font-medium text-teal-800 hover:underline"
            >
              Clear layer
            </button>
          )}
        </div>
        <CardDescription>
          Boundary loads first; other layers lazy-load only when enabled.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4 text-xs">
        <div className="flex items-center justify-between rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
          <div>
            <span className="font-medium text-stone-900">Study Area Boundary</span>
            <span className="ml-1.5 text-[11px] text-stone-500">(Polygon)</span>
          </div>
          <button
            type="button"
            onClick={onToggleBoundary}
            aria-label="Toggle boundary layer"
            className="inline-flex items-center gap-1 rounded border border-stone-300 bg-white px-2 py-1 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
          >
            {showBoundary ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
            {showBoundary ? "Visible" : "Hidden"}
          </button>
        </div>

        <div className="space-y-1.5">
          <p className="font-semibold text-stone-700">Thematic Origin Layer</p>
          {primarySpecs.map((spec) => {
            const meta = metaMap.get(spec.layerName);
            const available = meta ? meta.available : true;
            const selected = activeThematicLayer === spec.layerName;
            const loading = Boolean(loadingLayers[spec.layerName]);
            return (
              <label
                key={spec.layerName}
                className={`flex cursor-pointer items-start justify-between gap-2 rounded-md border px-2.5 py-2 transition-colors ${
                  selected
                    ? "border-teal-600 bg-teal-50/60"
                    : "border-stone-200 bg-white hover:bg-stone-50"
                } ${!available ? "cursor-not-allowed opacity-50" : ""}`}
              >
                <div className="flex items-start gap-2">
                  <input
                    type="radio"
                    name="thematic-layer"
                    value={spec.layerName}
                    checked={selected}
                    disabled={!available}
                    onChange={() => onSelectThematicLayer(spec.layerName)}
                    className="mt-0.5 accent-teal-700"
                  />
                  <div>
                    <div className="font-medium text-stone-900">{spec.label}</div>
                    <div className="text-[11px] text-stone-500">{spec.shortNote}</div>
                  </div>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1">
                  {loading && <Badge variant="outline">Loading…</Badge>}
                  {meta?.feature_count != null && (
                    <span className="text-[10px] text-stone-500">
                      {meta.feature_count.toLocaleString("en-US")} pts
                    </span>
                  )}
                </div>
              </label>
            );
          })}
        </div>

        <div className="space-y-2 rounded-md border border-stone-200 p-2.5">
          <div className="flex items-center justify-between">
            <label className="flex cursor-pointer items-center gap-2 font-medium text-stone-900">
              <input
                type="checkbox"
                checked={showPois}
                onChange={onTogglePois}
                className="accent-teal-700"
              />
              Essential POIs Overlay
            </label>
            {loadingLayers.pois && <Badge variant="outline">Loading…</Badge>}
          </div>
          {showPois && (
            <div className="flex flex-wrap gap-1.5 pt-1">
              {POI_CATEGORIES.map((cat) => {
                const active = selectedPoiCategories.includes(cat.key);
                return (
                  <button
                    key={cat.key}
                    type="button"
                    onClick={() => onTogglePoiCategory(cat.key)}
                    className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] ${
                      active
                        ? "border-stone-400 bg-stone-100 font-medium text-stone-900"
                        : "border-stone-200 bg-white text-stone-400"
                    }`}
                  >
                    <span
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: cat.color }}
                    />
                    {cat.label}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="space-y-2 rounded-md border border-amber-200 bg-amber-50/50 p-2.5">
          <div className="flex items-center justify-between gap-2">
            <label className="flex cursor-pointer items-center gap-2 font-medium text-stone-900">
              <input
                type="checkbox"
                checked={showIsochrones}
                onChange={onToggleIsochrones}
                className="accent-teal-700"
              />
              Walking Isochrones (Opt-In)
            </label>
            {loadingLayers.isochrones && <Badge variant="warning">Loading…</Badge>}
          </div>
          <p className="text-[11px] text-amber-900">
            Large polygon dataset (~24–34 MB); fetched only when enabled.
          </p>
          {showIsochrones && (
            <div className="flex items-center gap-1.5 pt-1">
              {([5, 10, 15] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => onChangeIsochroneThreshold(t)}
                  className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                    isochroneThreshold === t
                      ? "bg-teal-700 text-white"
                      : "border border-stone-300 bg-white text-stone-700"
                  }`}
                >
                  {t} min
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-1">
          <div className="flex items-center justify-between">
            <label htmlFor="layer-opacity-slider" className="font-medium text-stone-700">
              Layer Opacity
            </label>
            <span className="text-stone-500">{Math.round(layerOpacity * 100)}%</span>
          </div>
          <input
            id="layer-opacity-slider"
            type="range"
            min={0.2}
            max={1}
            step={0.05}
            value={layerOpacity}
            onChange={(e) => onChangeOpacity(Number(e.target.value))}
            className="w-full accent-teal-700"
          />
        </div>
      </CardContent>
    </Card>
  );
}
