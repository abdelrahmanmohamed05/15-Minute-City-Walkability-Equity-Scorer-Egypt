"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { LayerUiSpec } from "@/lib/map/layerSpecs";
import { NOT_ENOUGH_DATA } from "@/lib/presentation/labels";

export function MapLegend({
  activeSpec,
  sparseCategories = [],
}: {
  activeSpec: LayerUiSpec | null;
  /** Categories with no mapped places in the selected city. */
  sparseCategories?: string[];
}) {
  if (!activeSpec) {
    return (
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-xs">Legend</CardTitle>
        </CardHeader>
        <CardContent className="text-xs text-stone-500">
          Choose a layer above to see what its colours mean.
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-xs">{activeSpec.label} legend</CardTitle>
      </CardHeader>
      <CardContent className="space-y-1.5">
        {activeSpec.legend.map((item) => {
          const isSparse = item.categoryKey ? sparseCategories.includes(item.categoryKey) : false;
          return (
            <div key={item.label} className="flex items-center gap-2 text-xs text-stone-700">
              <span
                className={`h-3 w-3 shrink-0 rounded-xs border border-black/15${isSparse ? " border-dashed" : ""}`}
                style={{ backgroundColor: isSparse ? "#d6d3d1" : item.color }}
                aria-hidden="true"
              />
              <span className={isSparse ? "text-stone-500" : undefined}>
                {isSparse ? `${item.label} — ${NOT_ENOUGH_DATA}` : item.label}
              </span>
            </div>
          );
        })}
        {activeSpec.legendNote && (
          <p className="border-t border-stone-100 pt-1.5 text-[11px] leading-snug text-stone-500">
            {activeSpec.legendNote}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
