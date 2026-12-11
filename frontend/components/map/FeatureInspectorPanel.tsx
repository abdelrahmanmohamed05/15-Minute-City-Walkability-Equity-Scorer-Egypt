"use client";

import { X } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatFeatureProperties, layerDisplayLabel } from "@/lib/map/layerSpecs";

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
          <CardTitle className="text-xs">What&apos;s here?</CardTitle>
        </CardHeader>
        <CardContent className="text-xs text-stone-500">
          Click any point on the map to see what&apos;s there.
        </CardContent>
      </Card>
    );
  }

  const rows = formatFeatureProperties(selected.layerName, selected.properties);
  const layerLabel = layerDisplayLabel(selected.layerName);

  return (
    <Card aria-label="Selected place details">
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between gap-2">
          <div>
            <CardTitle className="text-xs">What&apos;s here?</CardTitle>
            {layerLabel && <p className="mt-0.5 text-[11px] text-stone-500">{layerLabel}</p>}
          </div>
          <button
            type="button"
            onClick={onClear}
            aria-label="Clear selected place"
            className="rounded p-1 text-stone-500 hover:bg-stone-100 hover:text-stone-900"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <p className="text-xs text-stone-500">No extra details for this point.</p>
        ) : (
          <dl className="divide-y divide-stone-100 text-xs">
            {rows.map((row) => (
              <div key={row.label} className="flex items-start justify-between gap-3 py-1.5">
                <dt className="text-stone-500">{row.label}</dt>
                <dd className="text-right font-medium text-stone-900">{row.value}</dd>
              </div>
            ))}
          </dl>
        )}
      </CardContent>
    </Card>
  );
}
