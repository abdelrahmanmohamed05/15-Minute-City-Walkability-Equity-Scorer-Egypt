"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { LayerUiSpec } from "@/lib/map/layerSpecs";

export function MapLegend({ activeSpec }: { activeSpec: LayerUiSpec | null }) {
  if (!activeSpec) {
    return (
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-xs">Map Legend</CardTitle>
        </CardHeader>
        <CardContent className="text-xs text-stone-500">
          No thematic layer selected. Study-area boundary outline is shown.
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-xs">{activeSpec.label} Legend</CardTitle>
      </CardHeader>
      <CardContent className="space-y-1.5">
        {activeSpec.legend.map((item) => (
          <div key={item.label} className="flex items-center gap-2 text-xs text-stone-700">
            <span
              className="h-3 w-3 shrink-0 rounded-xs border border-black/15"
              style={{ backgroundColor: item.color }}
              aria-hidden="true"
            />
            <span>{item.label}</span>
          </div>
        ))}
        {activeSpec.legendNote && (
          <p className="border-t border-stone-100 pt-1.5 text-[11px] leading-snug text-stone-500">
            {activeSpec.legendNote}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
