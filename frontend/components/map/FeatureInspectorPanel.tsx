"use client";

import { X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatFeatureProperties } from "@/lib/map/layerSpecs";

export type SelectedFeatureState = {
  layerName: string;
  properties: Record<string, unknown>;
};

export function FeatureInspectorPanel({
  selected,
  onClear,
}: {
  selected: SelectedFeatureState | null;
  onClear: () => void;
}) {
  if (!selected) {
    return (
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-xs">Feature Inspector</CardTitle>
        </CardHeader>
        <CardContent className="text-xs text-stone-500">
          Click any point or polygon on the map to inspect its verified attributes. Missing values
          appear as <strong>Unavailable</strong>.
        </CardContent>
      </Card>
    );
  }

  const rows = formatFeatureProperties(selected.layerName, selected.properties);

  return (
    <Card aria-label="Selected feature details">
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <CardTitle className="text-xs">Feature Details</CardTitle>
            <Badge variant="outline">{selected.layerName}</Badge>
          </div>
          <button
            type="button"
            onClick={onClear}
            aria-label="Clear selected feature"
            className="rounded p-1 text-stone-500 hover:bg-stone-100 hover:text-stone-900"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </CardHeader>
      <CardContent>
        <dl className="divide-y divide-stone-100 text-xs">
          {rows.map((row) => (
            <div key={row.label} className="flex items-start justify-between gap-3 py-1.5">
              <dt className="text-stone-500">{row.label}</dt>
              <dd className="text-right font-medium text-stone-900">{row.value}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}
