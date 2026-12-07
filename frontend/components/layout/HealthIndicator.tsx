"use client";

import { Activity } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { useHealth } from "@/hooks/useApiQueries";

export function HealthIndicator() {
  const { data, isLoading, isError } = useHealth();

  if (isLoading) {
    return (
      <Badge variant="outline" className="gap-1.5">
        <Activity className="h-3 w-3 animate-pulse" />
        API Checking
      </Badge>
    );
  }

  if (isError || !data) {
    return (
      <Badge variant="danger" className="gap-1.5" title="Unable to reach FastAPI backend">
        <Activity className="h-3 w-3" />
        API Offline
      </Badge>
    );
  }

  if (!data.datasets_accessible) {
    return (
      <Badge
        variant="warning"
        className="gap-1.5"
        title={`Missing datasets: ${data.missing_datasets.join(", ")}`}
      >
        <Activity className="h-3 w-3" />
        Datasets Degraded
      </Badge>
    );
  }

  return (
    <Badge
      variant="success"
      className="gap-1.5"
      title={`Backend v${data.version} (${data.active_areas_ready.length} active areas ready)`}
    >
      <Activity className="h-3 w-3" />
      API Ready ({data.active_areas_ready.length})
    </Badge>
  );
}
