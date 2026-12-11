"use client";

import { Eye, EyeOff, Layers } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { POI_CATEGORIES, THEMATIC_LAYER_SPECS, type ThematicLayerName } from "@/lib/map/layerSpecs";
import type { SpatialLayerMetadata } from "@/types";

/** The layers a visitor can switch between. */
const VISIBLE_LAYERS: ThematicLayerName[] = [
  "walkability",
  "accessibility",
  "population",
  "underserved",
  "neighborhood_type",
];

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
  layerOpacity,
  onChangeOpacity,
  loadingLayers,
}: Props) {
  const metaMap = new Map(availableLayers.map((l) => [l.layer_name, l]));
  const primarySpecs = THEMATIC_LAYER_SPECS.filter((s) => VISIBLE_LAYERS.includes(s.layerName));

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Layers className="h-4 w-4 text-teal-700" aria-hidden="true" />
            <CardTitle className="text-sm">Map layers</CardTitle>
          </div>
          {activeThematicLayer && (
            <button
              type="button"
              onClick={() => onSelectThematicLayer(null)}
              className="text-xs font-medium text-teal-800 hover:underline"
            >
              Turn off
            </button>
          )}
        </div>
        <CardDescription>Pick what you&apos;d like to see on the map.</CardDescription>
      </CardHeader>

      <CardContent className="space-y-4 text-xs">
        <div className="flex items-center justify-between rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
          <span className="font-medium text-stone-900">City boundary</span>
          <button
            type="button"
            onClick={onToggleBoundary}
            aria-label="Show or hide the city boundary"
            className="inline-flex items-center gap-1 rounded border border-stone-300 bg-white px-2 py-1 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
          >
            {showBoundary ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
            {showBoundary ? "Shown" : "Hidden"}
          </button>
        </div>

        <div className="space-y-1.5">
          <p className="font-semibold text-stone-700">Colour the map by</p>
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
                    aria-label={spec.label}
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
                {loading && <Badge variant="outline">Loading…</Badge>}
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
              Everyday services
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

        <div className="space-y-1">
          <div className="flex items-center justify-between">
            <label htmlFor="layer-opacity-slider" className="font-medium text-stone-700">
              Opacity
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
