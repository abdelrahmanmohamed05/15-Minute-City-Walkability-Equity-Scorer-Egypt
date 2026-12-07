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
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatMetric } from "@/lib/utils";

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
    { key: "5m", label: "Within 5 min (cumulative)" },
    { key: "10m", label: "Within 10 min (cumulative)" },
    { key: "15m", label: "Within 15 min (cumulative)" },
  ];

  const data = bands.map((b) => ({
    band: b.key.toUpperCase(),
    fullLabel: b.label,
    avgPois:
      typeof avgReachableCumulative[b.key] === "number"
        ? avgReachableCumulative[b.key]
        : null,
    plotValue:
      typeof avgReachableCumulative[b.key] === "number"
        ? avgReachableCumulative[b.key]
        : 0,
  }));

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Cumulative Walking Accessibility (5 / 10 / 15 min)</CardTitle>
            <CardDescription>
              Mean reachable essential POIs per valid origin at {walkingSpeedKmh} km/h
            </CardDescription>
          </div>
          <Badge variant="secondary">Cumulative Thresholds</Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" vertical={false} />
              <XAxis dataKey="band" tick={{ fontSize: 12, fill: "#1c1917" }} />
              <YAxis tick={{ fontSize: 11, fill: "#57534e" }} />
              <Tooltip
                formatter={(_value, _name, item) => {
                  const p = item.payload as (typeof data)[number];
                  return [
                    p.avgPois === null
                      ? "Unavailable"
                      : `${formatMetric(p.avgPois, { decimals: 2 })} POIs`,
                    p.fullLabel,
                  ];
                }}
              />
              <Bar dataKey="plotValue" radius={[4, 4, 0, 0]}>
                {data.map((entry) => (
                  <Cell
                    key={entry.band}
                    fill={entry.avgPois === null ? "#d6d3d1" : "#0f766e"}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {data.some((d) => d.avgPois === null) && (
          <div className="flex flex-wrap items-center gap-2 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-xs text-stone-700">
            <span className="font-medium">Unavailable bands:</span>
            {data
              .filter((d) => d.avgPois === null)
              .map((d) => (
                <Badge key={d.band} variant="outline">
                  {d.band}: Unavailable
                </Badge>
              ))}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-stone-200 bg-stone-50 p-3 text-xs text-stone-600">
          <span>
            Thresholds are <strong>cumulative</strong> (10 min includes 5 min; 15 min includes 5
            and 10 min).
          </span>
          <span>
            Zero-access origins (15m):{" "}
            <strong className="text-stone-900">
              {originsWithNoReachableServices.toLocaleString("en-US")} /{" "}
              {validOrigins.toLocaleString("en-US")}
            </strong>
          </span>
        </div>
      </CardContent>
    </Card>
  );
}
