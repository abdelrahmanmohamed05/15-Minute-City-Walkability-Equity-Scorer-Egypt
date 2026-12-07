"use client";

import { AlertTriangle, Info, ShieldAlert } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import type { DataQualityWarning } from "@/types";

const SEVERITY_ORDER: Record<DataQualityWarning["severity"], number> = {
  high: 0,
  warning: 1,
  info: 2,
};

export function DataQualityBanner({ warnings }: { warnings: DataQualityWarning[] }) {
  if (!warnings || warnings.length === 0) {
    return null;
  }

  const sorted = [...warnings].sort(
    (a, b) => (SEVERITY_ORDER[a.severity] ?? 3) - (SEVERITY_ORDER[b.severity] ?? 3)
  );

  return (
    <section aria-label="Data quality and methodology warnings" className="space-y-2.5">
      {sorted.map((w) => {
        const variant =
          w.severity === "high" ? "danger" : w.severity === "warning" ? "warning" : "info";
        const Icon =
          w.severity === "high"
            ? ShieldAlert
            : w.severity === "warning"
              ? AlertTriangle
              : Info;
        return (
          <Alert key={`${w.code}-${w.affected_area ?? "global"}`} variant={variant}>
            <div className="flex items-start gap-3">
              <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <AlertTitle className="text-xs font-semibold uppercase tracking-wide">
                    {w.code.replace(/_/g, " ")}
                  </AlertTitle>
                  <Badge
                    variant={
                      w.severity === "high"
                        ? "danger"
                        : w.severity === "warning"
                          ? "warning"
                          : "outline"
                    }
                  >
                    {w.severity}
                  </Badge>
                  {w.affected_metric && (
                    <span className="text-[11px] opacity-75">
                      Affects: {w.affected_metric}
                    </span>
                  )}
                </div>
                <AlertDescription>{w.message}</AlertDescription>
              </div>
            </div>
          </Alert>
        );
      })}
    </section>
  );
}
