"use client";

import { HelpCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatMetric, formatPopulation } from "@/lib/utils";
import type { EquityResponse } from "@/types";

export function EquityOverviewPanel({ equity }: { equity: EquityResponse }) {
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Population Allocation &amp; Spatial Inequality</CardTitle>
            <CardDescription>
              Modeled population: {equity.population_source} ({equity.population_reference_year}) — not
              2026 CAPMAS census counts
            </CardDescription>
          </div>
          <Badge variant="warning">Modeled {equity.population_reference_year} Estimates</Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
            <p className="text-xs text-stone-500">Allocated Population (Valid Origins)</p>
            <p className="mt-1 text-lg font-semibold text-stone-900">
              {formatPopulation(equity.valid_allocated_population)}
            </p>
            <p className="text-[11px] text-stone-500">
              of {formatPopulation(equity.total_boundary_population)} boundary total
            </p>
          </div>

          <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
            <p className="text-xs text-stone-500">Unassigned Population</p>
            <p className="mt-1 text-lg font-semibold text-stone-900">
              {formatPopulation(equity.unassigned_population)}
            </p>
            <p className="text-[11px] text-stone-500">
              {formatMetric(equity.unassigned_population_pct, { decimals: 2, suffix: "%" })} in
              unsnapped origin catchments
            </p>
          </div>

          <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
            <p className="text-xs text-stone-500">Zero-Access Population (15m)</p>
            <p className="mt-1 text-lg font-semibold text-stone-900">
              {formatMetric(equity.zero_access_population_pct, { decimals: 2, suffix: "%" })}
            </p>
            <p className="text-[11px] text-stone-500">
              {formatPopulation(equity.zero_access_population)} residents with 0 mapped 15m POIs
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-stone-200 p-3">
            <p className="text-xs text-stone-500">Gini (Accessibility Score)</p>
            <p className="mt-1 text-base font-semibold text-stone-900">
              {formatMetric(equity.gini_accessibility_score, { decimals: 4 })}
            </p>
            <p className="text-[11px] text-stone-500">0 = equal, 1 = concentrated</p>
          </div>

          <div
            className="rounded-lg border border-teal-200 bg-teal-50/40 p-3"
            title="Standard population-weighted Theil T computed across all valid observations including zero-access population using the limit 0 * ln(0) = 0."
          >
            <div className="flex items-center justify-between gap-1">
              <p className="text-xs font-medium text-teal-900">Standard Theil T (Full Pop.)</p>
              <HelpCircle className="h-3.5 w-3.5 text-teal-700" aria-hidden="true" />
            </div>
            <p className="mt-1 text-base font-semibold text-teal-950">
              {formatMetric(equity.standard_theil_t, { decimals: 4 })}
            </p>
            <p className="text-[11px] text-teal-800">
              Includes zero-access population (0 ln 0 = 0)
            </p>
          </div>

          <div
            className="rounded-lg border border-stone-200 bg-stone-50/70 p-3"
            title="Conditional diagnostic Theil T computed strictly over positive-access observations (v_i > 0), excluding zero-access population."
          >
            <div className="flex items-center justify-between gap-1">
              <p className="text-xs font-medium text-stone-700">Conditional Theil (v_i &gt; 0)</p>
              <HelpCircle className="h-3.5 w-3.5 text-stone-500" aria-hidden="true" />
            </div>
            <p className="mt-1 text-base font-semibold text-stone-900">
              {formatMetric(equity.theil_positive_access_only, { decimals: 4 })}
            </p>
            <p className="text-[11px] text-stone-500">
              Positive-access diagnostic only
            </p>
          </div>

          <div className="rounded-lg border border-stone-200 p-3">
            <p className="text-xs text-stone-500">Atkinson Index (ε = 0.5 / 1.0)</p>
            <p className="mt-1 text-base font-semibold text-stone-900">
              {formatMetric(equity.atkinson_eps_0_5, { decimals: 4 })} /{" "}
              {formatMetric(equity.atkinson_eps_1_0, { decimals: 4 })}
            </p>
            <p className="text-[11px] text-stone-500">Inequality aversion sensitivity</p>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
