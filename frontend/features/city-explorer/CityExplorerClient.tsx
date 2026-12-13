"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { AreaGateAlerts } from "@/components/layout/AreaGateAlerts";
import { DataQualityBanner } from "@/components/layout/DataQualityBanner";
import {
  FeatureInspectorPanel,
  type SelectedFeatureState,
} from "@/components/map/FeatureInspectorPanel";
import { LayerControlPanel } from "@/components/map/LayerControlPanel";
import { MapLegend } from "@/components/map/MapLegend";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useAreaLayers,
  useAreaOverview,
  useMlAvailability,
  useMlClusters,
  useMlExplainability,
  useSpatialLayer,
} from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { cityLabel } from "@/lib/presentation/labels";
import { neighborhoodTypesFromTables } from "@/lib/presentation/neighborhoodTypes";
import type { NeighborhoodTypeSet } from "@/lib/presentation/neighborhoodTypes";
import {
  POI_CATEGORIES,
  THEMATIC_LAYER_SPECS,
  type ThematicLayerName,
} from "@/lib/map/layerSpecs";
import type { GeoJsonFeatureCollection, MlProfile } from "@/types";

const WalkabilityMap = dynamic(
  () => import("@/components/map/WalkabilityMap").then((m) => m.WalkabilityMap),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[520px] w-full rounded-xl lg:h-[640px]" />,
  }
);

const NEIGHBORHOOD_PROFILE: MlProfile = "dimension_level";

export function CityExplorerClient() {
  const { areas, validation, selectArea, retryAreas } = useSelectedArea();
  const isValid = validation.status === "valid";
  const areaId = isValid ? validation.area.area_id : null;

  const [showBoundary, setShowBoundary] = useState(true);
  const [activeThematicLayer, setActiveThematicLayer] =
    useState<ThematicLayerName | null>("walkability");
  const [showPois, setShowPois] = useState(true);
  const [selectedPoiCategories, setSelectedPoiCategories] = useState<string[]>(
    POI_CATEGORIES.map((c) => c.key)
  );
  const [layerOpacity, setLayerOpacity] = useState(0.85);
  const [selectedFeature, setSelectedFeature] = useState<
    (SelectedFeatureState & { areaId: string; layer: ThematicLayerName | null }) | null
  >(null);

  const isNeighborhoodType = activeThematicLayer === "neighborhood_type";

  // A clicked point only applies to the city and layer it was picked from.
  const activeSelection =
    selectedFeature &&
    selectedFeature.areaId === (areaId ?? "") &&
    selectedFeature.layer === activeThematicLayer
      ? selectedFeature
      : null;

  const handleSelectFeature = (feature: SelectedFeatureState | null) => {
    setSelectedFeature(
      feature ? { ...feature, areaId: areaId ?? "", layer: activeThematicLayer } : null
    );
  };

  const overviewQuery = useAreaOverview(areaId, isValid);
  const layersQuery = useAreaLayers(areaId, isValid);

  const boundaryQuery = useSpatialLayer(areaId, "boundary", isValid);
  const thematicQuery = useSpatialLayer(
    areaId,
    isNeighborhoodType ? "" : (activeThematicLayer ?? ""),
    isValid && Boolean(activeThematicLayer) && !isNeighborhoodType
  );
  const poisQuery = useSpatialLayer(areaId, "pois", isValid && showPois);

  const originsQuery = useSpatialLayer(areaId, "origins", isValid && isNeighborhoodType);
  const mlAvailabilityQuery = useMlAvailability(areaId, isValid && isNeighborhoodType);
  const mlProfileAvailable = Boolean(
    mlAvailabilityQuery.data?.available_profiles.includes(NEIGHBORHOOD_PROFILE)
  );
  const mlClustersQuery = useMlClusters(
    areaId,
    NEIGHBORHOOD_PROFILE,
    isValid && isNeighborhoodType && mlProfileAvailable
  );
  const mlExplainQuery = useMlExplainability(
    areaId,
    NEIGHBORHOOD_PROFILE,
    isValid && isNeighborhoodType && mlProfileAvailable
  );

  if (!isValid) {
    return (
      <AreaGateAlerts
        validation={validation}
        areas={areas}
        onSelectArea={selectArea}
        onRetry={retryAreas}
      />
    );
  }

  // Neighborhood type names are relative to this city, so the map, its legend
  // and the neighborhood types page all read them from the same derivation.
  const neighborhoodTypeSet: NeighborhoodTypeSet = isNeighborhoodType
    ? neighborhoodTypesFromTables(
        mlClustersQuery.data?.cluster_size_summary ?? [],
        mlExplainQuery.data?.cluster_feature_profiles,
        validation.area.name
      )
    : { types: [], similar: false, similarNote: null };

  const neighborhoodTypeData: GeoJsonFeatureCollection | undefined = (() => {
    if (!isNeighborhoodType) return undefined;
    const origins = originsQuery.data;
    const clusters = mlClustersQuery.data;
    if (!origins || !clusters) return undefined;
    const types = neighborhoodTypeSet.types;
    if (types.length === 0) return undefined;
    const typeByLabel = new Map(types.map((type) => [type.clusterLabel, type]));
    const labelByOrigin = new Map<string, string>();
    for (const assignment of clusters.assignments) {
      if (assignment.is_noise === true) continue;
      labelByOrigin.set(assignment.origin_id, assignment.cluster_label);
    }
    const features = origins.features.flatMap((feature) => {
      const originId = feature.properties?.origin_id;
      if (typeof originId !== "string") return [];
      const label = labelByOrigin.get(originId);
      if (!label) return [];
      const type = typeByLabel.get(label);
      if (!type) return [];
      return [
        {
          ...feature,
          properties: { ...feature.properties, type_name: type.name, color: type.color },
        },
      ];
    });
    if (features.length === 0) return undefined;
    return { type: "FeatureCollection" as const, features };
  })();

  const activeSpec =
    THEMATIC_LAYER_SPECS.find((s) => s.layerName === activeThematicLayer) ?? null;

  const neighborhoodTypeLegend =
    isNeighborhoodType && neighborhoodTypeSet.types.length > 0
      ? neighborhoodTypeSet.types.map((type) => ({ label: type.name, color: type.color }))
      : undefined;

  const layerError =
    boundaryQuery.error ||
    thematicQuery.error ||
    poisQuery.error ||
    (isNeighborhoodType ? originsQuery.error || mlClustersQuery.error : null);

  const handleTogglePoiCategory = (cat: string) => {
    setSelectedPoiCategories((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  };

  const thematicLoading = isNeighborhoodType
    ? originsQuery.isFetching || mlClustersQuery.isFetching
    : thematicQuery.isFetching;

  const thematicData = isNeighborhoodType ? neighborhoodTypeData : thematicQuery.data;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-stone-900">Explore the map</h1>
          <p className="mt-1 text-sm text-stone-600">{cityLabel(validation.area)}</p>
        </div>
        <Link
          href={`/city-insights?area=${encodeURIComponent(validation.area.area_id)}`}
          className="rounded-lg border border-stone-300 bg-white px-3.5 py-2 text-sm font-medium text-stone-700 hover:bg-stone-100"
        >
          See city insights
        </Link>
      </div>

      {layerError && (
        <Alert variant="info">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <AlertTitle>We couldn&apos;t load everything on the map</AlertTitle>
              <AlertDescription>Please try again in a moment.</AlertDescription>
            </div>
            <button
              type="button"
              onClick={() => {
                void boundaryQuery.refetch();
                if (activeThematicLayer && !isNeighborhoodType) void thematicQuery.refetch();
                if (showPois) void poisQuery.refetch();
                if (isNeighborhoodType) {
                  void originsQuery.refetch();
                  void mlClustersQuery.refetch();
                }
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-100"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Try again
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
              activeThematicLayer && !thematicLoading ? thematicData : undefined
            }
            showPois={showPois}
            poisData={showPois && !poisQuery.isFetching ? poisQuery.data : undefined}
            selectedPoiCategories={selectedPoiCategories}
            layerOpacity={layerOpacity}
            onSelectFeature={handleSelectFeature}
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
            layerOpacity={layerOpacity}
            onChangeOpacity={setLayerOpacity}
            loadingLayers={{
              ...(activeThematicLayer ? { [activeThematicLayer]: thematicLoading } : {}),
              pois: poisQuery.isFetching,
            }}
          />

          <MapLegend
            activeSpec={activeSpec}
            sparseCategories={overviewQuery.data?.sparse_categories ?? []}
            legendOverride={neighborhoodTypeLegend}
          />

          <FeatureInspectorPanel
            selected={activeSelection}
            onClear={() => setSelectedFeature(null)}
          />
        </aside>
      </div>

      <DataQualityBanner warnings={overviewQuery.data?.warnings} />
    </div>
  );
}
