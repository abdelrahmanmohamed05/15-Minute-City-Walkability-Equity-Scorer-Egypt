"use client";

import dynamic from "next/dynamic";
import { Info, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { DataQualityBanner } from "@/components/layout/DataQualityBanner";
import {
  FeatureInspectorPanel,
  type SelectedFeatureState,
} from "@/components/map/FeatureInspectorPanel";
import { LayerControlPanel } from "@/components/map/LayerControlPanel";
import { MapLegend } from "@/components/map/MapLegend";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAreaLayers, useAreaOverview, useSpatialLayer } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { formatMetric } from "@/lib/utils";
import {
  POI_CATEGORIES,
  THEMATIC_LAYER_SPECS,
  type ThematicLayerName,
} from "@/lib/map/layerSpecs";

const WalkabilityMap = dynamic(
  () => import("@/components/map/WalkabilityMap").then((m) => m.WalkabilityMap),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[520px] w-full rounded-xl lg:h-[640px]" />,
  }
);

export function CityExplorerClient() {
  const { areas, validation, selectArea, retryAreas } = useSelectedArea();
  const isValid = validation.status === "valid";
  const areaId = isValid ? validation.area.area_id : null;

  const [showBoundary, setShowBoundary] = useState(true);
  const [activeThematicLayer, setActiveThematicLayer] =
    useState<ThematicLayerName | null>("walkability");
  const [showPois, setShowPois] = useState(false);
  const [selectedPoiCategories, setSelectedPoiCategories] = useState<string[]>(
    POI_CATEGORIES.map((c) => c.key)
  );
  const [showIsochrones, setShowIsochrones] = useState(false);
  const [isochroneThreshold, setIsochroneThreshold] = useState<5 | 10 | 15>(15);
  const [layerOpacity, setLayerOpacity] = useState(0.85);
  const [selectedFeature, setSelectedFeature] = useState<SelectedFeatureState | null>(null);

  // Clear inspected feature when switching study area or thematic layer
  useEffect(() => {
    setSelectedFeature(null);
  }, [areaId, activeThematicLayer]);

  const overviewQuery = useAreaOverview(areaId, isValid);
  const layersQuery = useAreaLayers(areaId, isValid);

  // Lazy-load boundary first, then only enabled layers
  const boundaryQuery = useSpatialLayer(areaId, "boundary", isValid);
  const thematicQuery = useSpatialLayer(
    areaId,
    activeThematicLayer ?? "",
    isValid && Boolean(activeThematicLayer)
  );
  const poisQuery = useSpatialLayer(areaId, "pois", isValid && showPois);
  const isochronesQuery = useSpatialLayer(areaId, "isochrones", isValid && showIsochrones);

  if (validation.status === "loading") {
    return <Skeleton className="h-[600px] w-full rounded-xl" />;
  }

  if (validation.status === "error") {
    return (
      <Alert variant="danger">
        <div className="flex items-center justify-between gap-4">
          <div>
            <AlertTitle>Unable to Load Study Areas</AlertTitle>
            <AlertDescription>
              Could not retrieve configured study areas from the backend API.
            </AlertDescription>
          </div>
          <button
            type="button"
            onClick={retryAreas}
            className="inline-flex items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      </Alert>
    );
  }

  if (validation.status === "invalid") {
    const firstActive = areas.find((a) => a.is_active);
    return (
      <Alert variant="warning">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <AlertTitle>Unknown Study Area: &ldquo;{validation.requestedAreaId}&rdquo;</AlertTitle>
            <AlertDescription>
              Select an active study area to explore spatial layers.
            </AlertDescription>
          </div>
          {firstActive && (
            <button
              type="button"
              onClick={() => selectArea(firstActive.area_id)}
              className="rounded-md border border-amber-300 bg-white px-3 py-1.5 text-xs font-medium text-amber-900"
            >
              Switch to {firstActive.name}
            </button>
          )}
        </div>
      </Alert>
    );
  }

  if (validation.status === "pending_boundary") {
    const firstActive = areas.find((a) => a.is_active);
    return (
      <Alert variant="warning">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <AlertTitle>
              {validation.area.name} ({validation.area.area_id}) — Pending Boundary
            </AlertTitle>
            <AlertDescription>
              {validation.area.admin_definition}. No verified boundary or spatial layers exist yet
              (`409 AREA_PENDING`).
            </AlertDescription>
          </div>
          {firstActive && (
            <button
              type="button"
              onClick={() => selectArea(firstActive.area_id)}
              className="rounded-md border border-amber-300 bg-white px-3 py-1.5 text-xs font-medium text-amber-900"
            >
              View {firstActive.name}
            </button>
          )}
        </div>
      </Alert>
    );
  }

  const activeSpec =
    THEMATIC_LAYER_SPECS.find((s) => s.layerName === activeThematicLayer) ?? null;

  // Compact origin network-coverage summary, derived entirely from existing API data
  // (never hardcoded): valid network-snapped origins come from the overview accessibility
  // summary, and the full 250m origin-grid count comes from the "origins" layer metadata.
  const accSummary = overviewQuery.data?.accessibility;
  const validOrigins =
    typeof accSummary?.valid_origins === "number" ? accSummary.valid_origins : null;
  const originsLayer = (layersQuery.data?.layers ?? []).find(
    (layer) => layer.layer_name === "origins"
  );
  const totalOrigins =
    typeof originsLayer?.feature_count === "number" ? originsLayer.feature_count : null;
  const excludedOrigins =
    totalOrigins !== null && validOrigins !== null ? totalOrigins - validOrigins : null;
  const validCoveragePct =
    totalOrigins !== null && validOrigins !== null && totalOrigins > 0
      ? (validOrigins / totalOrigins) * 100
      : null;
  const hasCoverageSummary = totalOrigins !== null && validOrigins !== null;

  const layerError =
    boundaryQuery.error ||
    thematicQuery.error ||
    poisQuery.error ||
    isochronesQuery.error;

  const handleTogglePoiCategory = (cat: string) => {
    setSelectedPoiCategories((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold tracking-tight text-stone-900">
              City Explorer — {validation.area.name}
            </h1>
            <Badge variant="success">{validation.area.boundary_status}</Badge>
            <Badge variant="outline">EPSG:4326</Badge>
          </div>
          <p className="text-xs text-stone-600">
            {validation.area.governorate} · {validation.area.admin_definition}
          </p>
        </div>
      </div>

      {areaId === "obour_city" && (
        <p className="text-xs text-amber-900">
          <strong>Study-area scope:</strong> The current study area represents administrative Qism
          EG1413, not the full Obour City NUCA master-plan extent (NUCA boundary pending).
        </p>
      )}

      {hasCoverageSummary && (
        <Card aria-label="Origin network coverage summary">
          <CardHeader className="pb-2">
            <div className="flex flex-wrap items-center gap-2">
              <Info className="h-4 w-4 text-teal-700" aria-hidden="true" />
              <CardTitle className="text-sm">Origin Network Coverage</CardTitle>
              <Badge variant="outline">250m grid</Badge>
            </div>
            <CardDescription>
              How many 250m origin-grid locations are connected to the mapped pedestrian network.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <div className="rounded-lg border border-stone-200 bg-stone-50 px-3 py-2">
                <dt className="text-[11px] text-stone-500">Total origins</dt>
                <dd className="text-lg font-semibold text-stone-900">
                  {totalOrigins?.toLocaleString("en-US")}
                </dd>
              </div>
              <div className="rounded-lg border border-stone-200 bg-stone-50 px-3 py-2">
                <dt className="flex items-center gap-1.5 text-[11px] text-stone-500">
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: "#0284c7" }}
                    aria-hidden="true"
                  />
                  Valid (snapped)
                </dt>
                <dd className="text-lg font-semibold text-stone-900">
                  {validOrigins?.toLocaleString("en-US")}
                </dd>
              </div>
              <div className="rounded-lg border border-stone-200 bg-stone-50 px-3 py-2">
                <dt className="flex items-center gap-1.5 text-[11px] text-stone-500">
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: "#94a3b8" }}
                    aria-hidden="true"
                  />
                  Excluded
                </dt>
                <dd className="text-lg font-semibold text-stone-900">
                  {excludedOrigins?.toLocaleString("en-US")}
                </dd>
              </div>
              <div className="rounded-lg border border-stone-200 bg-stone-50 px-3 py-2">
                <dt className="text-[11px] text-stone-500">Valid coverage</dt>
                <dd className="text-lg font-semibold text-stone-900">
                  {formatMetric(validCoveragePct, { decimals: 2, suffix: "%" })}
                </dd>
              </div>
            </dl>

            {excludedOrigins !== null && excludedOrigins > 0 && (
              <p className="text-[11px] leading-snug text-stone-500">
                Some grid locations could not be connected to the mapped pedestrian network within
                the configured 150m snapping distance. These locations remain visible but are
                excluded from network-based accessibility and walkability calculations.
              </p>
            )}

            {areaId === "obour_city" && (
              <details className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-[11px] text-stone-600">
                <summary className="cursor-pointer font-medium text-stone-700">
                  Exclusion diagnostic detail
                </summary>
                <ul className="mt-1.5 list-disc space-y-0.5 pl-4">
                  <li>15 locations had no mapped pedestrian edge within 500 m.</li>
                  <li>36 locations had their nearest mapped edge between 150 m and 500 m away.</li>
                  <li>
                    11 locations had an edge within 150 m, but their nearest network node was beyond
                    the 150m snapping threshold.
                  </li>
                </ul>
                <p className="mt-1.5">
                  These counts describe the currently mapped pedestrian network, not necessarily
                  real-world street or pedestrian infrastructure.
                </p>
              </details>
            )}
          </CardContent>
        </Card>
      )}

      {overviewQuery.data?.warnings && (
        <DataQualityBanner warnings={overviewQuery.data.warnings} />
      )}

      {layerError && (
        <Alert variant="danger">
          <div className="flex items-center justify-between gap-4">
            <div>
              <AlertTitle>Spatial Layer Error</AlertTitle>
              <AlertDescription>{layerError.message}</AlertDescription>
            </div>
            <button
              type="button"
              onClick={() => {
                void boundaryQuery.refetch();
                if (activeThematicLayer) void thematicQuery.refetch();
                if (showPois) void poisQuery.refetch();
                if (showIsochrones) void isochronesQuery.refetch();
              }}
              className="inline-flex items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </button>
          </div>
        </Alert>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="lg:col-span-8 xl:col-span-9">
          <WalkabilityMap
            areaId={validation.area.area_id}
            boundaryData={boundaryQuery.data}
            showBoundary={showBoundary}
            thematicLayer={activeThematicLayer}
            thematicData={
              activeThematicLayer && !thematicQuery.isFetching ? thematicQuery.data : undefined
            }
            showPois={showPois}
            poisData={showPois && !poisQuery.isFetching ? poisQuery.data : undefined}
            selectedPoiCategories={selectedPoiCategories}
            showIsochrones={showIsochrones}
            isochronesData={
              showIsochrones && !isochronesQuery.isFetching ? isochronesQuery.data : undefined
            }
            isochroneThreshold={isochroneThreshold}
            layerOpacity={layerOpacity}
            onSelectFeature={setSelectedFeature}
          />
        </div>

        <aside className="space-y-4 lg:col-span-4 xl:col-span-3">
          <LayerControlPanel
            availableLayers={layersQuery.data?.layers ?? []}
            activeThematicLayer={activeThematicLayer}
            onSelectThematicLayer={setActiveThematicLayer}
            showBoundary={showBoundary}
            onToggleBoundary={() => setShowBoundary((v) => !v)}
            showPois={showPois}
            onTogglePois={() => setShowPois((v) => !v)}
            selectedPoiCategories={selectedPoiCategories}
            onTogglePoiCategory={handleTogglePoiCategory}
            showIsochrones={showIsochrones}
            onToggleIsochrones={() => setShowIsochrones((v) => !v)}
            isochroneThreshold={isochroneThreshold}
            onChangeIsochroneThreshold={setIsochroneThreshold}
            layerOpacity={layerOpacity}
            onChangeOpacity={setLayerOpacity}
            loadingLayers={{
              ...(activeThematicLayer
                ? { [activeThematicLayer]: thematicQuery.isFetching }
                : {}),
              pois: poisQuery.isFetching,
              isochrones: isochronesQuery.isFetching,
            }}
          />

          <MapLegend activeSpec={activeSpec} />

          <FeatureInspectorPanel
            selected={selectedFeature}
            onClear={() => setSelectedFeature(null)}
          />
        </aside>
      </div>
    </div>
  );
}
