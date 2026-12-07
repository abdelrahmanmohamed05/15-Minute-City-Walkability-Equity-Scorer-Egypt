"use client";

import dynamic from "next/dynamic";
import { RefreshCw } from "lucide-react";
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
import { Skeleton } from "@/components/ui/skeleton";
import { useAreaLayers, useAreaOverview, useSpatialLayer } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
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
