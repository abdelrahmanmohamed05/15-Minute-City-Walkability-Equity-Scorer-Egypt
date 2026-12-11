"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatCount, formatDecimal } from "@/lib/presentation/labels";

type Props = {
  avgReachableCumulative: Record<string, number>;
  walkingSpeedKmh: number;
  validOrigins: number;
  originsWithNoReachableServices: number;
};

export function CumulativeAccessibilityChart({
  avgReachableCumulative,
  walkingSpeedKmh,
  validOrigins,
  originsWithNoReachableServices,
}: Props) {
  const bands = [
    { key: "5m", label: "In 5 minutes", axisLabel: "5 min" },
    { key: "10m", label: "In 10 minutes", axisLabel: "10 min" },
    { key: "15m", label: "In 15 minutes", axisLabel: "15 min" },
  ];

  const data = bands.map((b) => {
    const value = avgReachableCumulative[b.key];
    const usable = typeof value === "number" && Number.isFinite(value);
    return {
      band: b.key,
      axisLabel: b.axisLabel,
      fullLabel: b.label,
      avgPlaces: usable ? value : null,
      plotValue: usable ? value : 0,
    };
  });

  const hasUnavailable = data.some((d) => d.avgPlaces === null);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Average services reachable in 5, 10 and 15 minutes</CardTitle>
        <CardDescription>
          Look at how the bar grows: the taller it is, the more everyday places a resident can walk
          to as the trip gets longer.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" vertical={false} />
              <XAxis dataKey="axisLabel" tick={{ fontSize: 12, fill: "#1c1917" }} />
              <YAxis tick={{ fontSize: 11, fill: "#57534e" }} />
              <Tooltip
                formatter={(_value, _name, item) => {
                  const p = item.payload as (typeof data)[number];
                  return [
                    p.avgPlaces === null
                      ? "Not available"
                      : `${formatCount(p.avgPlaces)} places`,
                    p.fullLabel,
                  ];
                }}
              />
              <Bar dataKey="plotValue" radius={[4, 4, 0, 0]}>
                {data.map((entry) => (
                  <Cell key={entry.band} fill={entry.avgPlaces === null ? "#d6d3d1" : "#0f766e"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {hasUnavailable && (
          <p className="text-xs text-stone-500">
            Some walking times have no data yet, so those bars are shown in grey.
          </p>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-stone-200 bg-stone-50 p-3 text-xs text-stone-600">
          <span>
            10 minutes includes everything within 5 minutes, and 15 minutes includes both.
          </span>
          <span>
            Parts of the city with no services within a 15-minute walk:{" "}
            <strong className="text-stone-900">
              {formatCount(originsWithNoReachableServices)} of {formatCount(validOrigins)}
            </strong>{" "}
            ({formatDecimal(
              validOrigins > 0 ? (originsWithNoReachableServices / validOrigins) * 100 : null,
              1
            )}
            %)
          </span>
        </div>
        <p className="text-[11px] text-stone-500">
          Based on a walking speed of {formatDecimal(walkingSpeedKmh, 1)} km/h.
        </p>
      </CardContent>
    </Card>
  );
}
