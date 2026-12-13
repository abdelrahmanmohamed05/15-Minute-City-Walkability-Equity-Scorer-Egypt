"use client";

import dynamic from "next/dynamic";
import {
  Bus,
  GraduationCap,
  HeartPulse,
  MapPin,
  RefreshCw,
  ShoppingBasket,
  Trash2,
  Trees,
  Undo2,
} from "lucide-react";
import type { ComponentType } from "react";
import { useRef, useState } from "react";
import { AreaGateAlerts } from "@/components/layout/AreaGateAlerts";
import type { SimulatorMapPin } from "@/components/map/WalkabilityMap";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { SimulatorResults } from "@/features/simulator/SimulatorResults";
import { simulatorErrorMessage } from "@/features/simulator/simulatorError";
import { useSimulationMutation, useSpatialLayer } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { pointInGeoJson } from "@/lib/map/geometry";
import { POI_CATEGORIES } from "@/lib/map/layerSpecs";
import {
  SERVICE_CATEGORY_META,
  SIMULATOR_COPY,
  SIMULATOR_MAX_PLACES,
  serviceCategoryLabel,
} from "@/lib/presentation/labels";
import { cn } from "@/lib/utils";

const WalkabilityMap = dynamic(
  () => import("@/components/map/WalkabilityMap").then((m) => m.WalkabilityMap),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[520px] w-full rounded-xl lg:h-[640px]" />,
  }
);

const CATEGORY_ICONS: Record<string, ComponentType<{ className?: string }>> = {
  healthcare: HeartPulse,
  education: GraduationCap,
  grocery: ShoppingBasket,
  parks: Trees,
  transport: Bus,
};

function categoryIcon(key: string): ComponentType<{ className?: string }> {
  return CATEGORY_ICONS[SERVICE_CATEGORY_META[key]?.iconKey ?? "grocery"] ?? ShoppingBasket;
}

export function SimulatorClient() {
  const { areas, validation, selectArea, retryAreas } = useSelectedArea();
  const isValid = validation.status === "valid";
  const areaId = isValid ? validation.area.area_id : null;

  const boundaryQuery = useSpatialLayer(areaId, "boundary", isValid);
  const poisQuery = useSpatialLayer(areaId, "pois", isValid);
  const simulation = useSimulationMutation();

  const [category, setCategory] = useState<string>(POI_CATEGORIES[0].key);
  const [pins, setPins] = useState<SimulatorMapPin[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const pinCounter = useRef(0);

  if (!isValid || !validation.area) {
    return (
      <AreaGateAlerts
        validation={validation}
        areas={areas}
        onSelectArea={selectArea}
        onRetry={retryAreas}
      />
    );
  }

  const area = validation.area;

  const handleMapClick = ({ lon, lat }: { lon: number; lat: number }) => {
    if (!boundaryQuery.data) {
      setNotice(SIMULATOR_COPY.stillLoading);
      return;
    }
    if (!pointInGeoJson(lon, lat, boundaryQuery.data)) {
      setNotice(SIMULATOR_COPY.outsideCity(area.name));
      return;
    }
    if (pins.length >= SIMULATOR_MAX_PLACES) {
      setNotice(SIMULATOR_COPY.maxPlaces);
      return;
    }
    pinCounter.current += 1;
    setPins((prev) => [
      ...prev,
      { id: `place-${pinCounter.current}`, category, lon, lat },
    ]);
    setNotice(null);
    simulation.reset();
  };

  const removePin = (id: string) => {
    setPins((prev) => prev.filter((pin) => pin.id !== id));
    setNotice(null);
    simulation.reset();
  };

  const undoPin = () => {
    setPins((prev) => prev.slice(0, -1));
    setNotice(null);
    simulation.reset();
  };

  const clearPins = () => {
    setPins([]);
    setNotice(null);
    simulation.reset();
  };

  const runSimulation = () => {
    if (pins.length === 0) {
      setNotice(SIMULATOR_COPY.addOneFirst);
      return;
    }
    setNotice(null);
    simulation.mutate({
      areaId: area.area_id,
      facilities: pins.map((pin) => ({ category: pin.category, lat: pin.lat, lon: pin.lon })),
    });
  };

  const result = simulation.data;
  const mapFailed = Boolean(boundaryQuery.error || poisQuery.error);
  const simulationError = simulation.error
    ? simulatorErrorMessage(simulation.error, area.name)
    : null;
  const genericError = simulationError === SIMULATOR_COPY.error;

  return (
    <div className="space-y-4">
      <header className="max-w-3xl">
        <h1 className="text-2xl font-semibold tracking-tight text-stone-900">
          {SIMULATOR_COPY.title}
        </h1>
        <p className="mt-1 text-sm leading-relaxed text-stone-600">{SIMULATOR_COPY.intro}</p>
        <p className="mt-2 text-xs text-stone-500">{SIMULATOR_COPY.disclaimer}</p>
      </header>

      {mapFailed && (
        <Alert variant="warning">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <AlertTitle>{SIMULATOR_COPY.mapError}</AlertTitle>
            <button
              type="button"
              onClick={() => {
                void boundaryQuery.refetch();
                void poisQuery.refetch();
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-medium text-stone-800 hover:bg-stone-50"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              {SIMULATOR_COPY.tryAgain}
            </button>
          </div>
        </Alert>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <WalkabilityMap
            areaId={area.area_id}
            boundaryData={boundaryQuery.data}
            showBoundary
            thematicLayer={null}
            showPois
            poisData={poisQuery.data}
            selectedPoiCategories={[category]}
            layerOpacity={0.85}
            onSelectFeature={() => undefined}
            pins={pins}
            beneficiariesData={result?.beneficiaries}
            onMapClick={handleMapClick}
          />
          {result && (
            <p className="mt-2 flex items-start gap-2 text-xs text-stone-600">
              <span
                aria-hidden="true"
                className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full bg-teal-600/50 ring-1 ring-teal-700"
              />
              <span>
                <span className="font-medium text-stone-800">{SIMULATOR_COPY.mapLegend}</span>{" "}
                {SIMULATOR_COPY.mapLegendNote}
              </span>
            </p>
          )}
        </div>

        <aside className="space-y-4 lg:col-span-4">
          <section className="rounded-2xl border border-stone-200 bg-white p-4">
            <h2 className="text-sm font-semibold text-stone-900">{SIMULATOR_COPY.chooseKind}</h2>
            <div className="mt-2 grid grid-cols-1 gap-1.5 sm:grid-cols-2 lg:grid-cols-1">
              {POI_CATEGORIES.map((option) => {
                const Icon = categoryIcon(option.key);
                const active = option.key === category;
                return (
                  <button
                    key={option.key}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setCategory(option.key)}
                    className={cn(
                      "inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-left text-sm font-medium transition-colors",
                      active
                        ? "border-teal-300 bg-teal-50 text-teal-900"
                        : "border-stone-200 text-stone-700 hover:bg-stone-50"
                    )}
                  >
                    <span
                      aria-hidden="true"
                      className="h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ backgroundColor: option.color }}
                    />
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    {serviceCategoryLabel(option.key)}
                  </button>
                );
              })}
            </div>
            <p className="mt-3 text-xs font-medium text-stone-700">{SIMULATOR_COPY.tapMap}</p>
            <p className="mt-1 text-xs text-stone-500">{SIMULATOR_COPY.existingServicesNote}</p>
          </section>

          <section className="rounded-2xl border border-stone-200 bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-stone-900">
                {SIMULATOR_COPY.placesCount(pins.length)}
              </h2>
              {pins.length > 0 && (
                <button
                  type="button"
                  onClick={clearPins}
                  className="text-xs font-medium text-stone-600 underline-offset-2 hover:text-stone-900 hover:underline"
                >
                  {SIMULATOR_COPY.clearAll}
                </button>
              )}
            </div>

            {pins.length === 0 ? (
              <p className="mt-2 text-xs text-stone-500">{SIMULATOR_COPY.noPlaces}</p>
            ) : (
              <ol className="mt-2 space-y-1.5">
                {pins.map((pin, index) => (
                  <li
                    key={pin.id}
                    className="flex items-center gap-2 rounded-lg bg-stone-50 px-2.5 py-1.5 text-xs"
                  >
                    <MapPin className="h-3.5 w-3.5 shrink-0 text-stone-400" aria-hidden="true" />
                    <span className="font-medium text-stone-800">
                      {SIMULATOR_COPY.placeLabel(index + 1)}
                    </span>
                    <span className="truncate text-stone-600">
                      {serviceCategoryLabel(pin.category)}
                    </span>
                    <button
                      type="button"
                      onClick={() => removePin(pin.id)}
                      aria-label={`${SIMULATOR_COPY.remove} ${SIMULATOR_COPY.placeLabel(index + 1)}`}
                      className="ml-auto rounded-md p-1 text-stone-500 hover:bg-stone-200 hover:text-stone-800"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </li>
                ))}
              </ol>
            )}

            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={runSimulation}
                disabled={pins.length === 0 || simulation.isPending}
                className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {simulation.isPending ? SIMULATOR_COPY.running : SIMULATOR_COPY.run}
              </button>
              {pins.length > 0 && (
                <button
                  type="button"
                  onClick={undoPin}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-stone-700 hover:bg-stone-100"
                >
                  <Undo2 className="h-4 w-4" aria-hidden="true" />
                  {SIMULATOR_COPY.undo}
                </button>
              )}
            </div>

            {notice && (
              <p role="status" className="mt-3 text-xs leading-relaxed text-amber-800">
                {notice}
              </p>
            )}
          </section>
        </aside>
      </div>

      {simulation.isPending && (
        <div>
          <p role="status" className="sr-only">
            {SIMULATOR_COPY.loading}
          </p>
          <Skeleton aria-busy="true" className="h-56 w-full rounded-2xl" />
        </div>
      )}

      {simulation.error && (
        <Alert variant="danger">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <AlertTitle>{simulationError}</AlertTitle>
              {genericError && <AlertDescription>{SIMULATOR_COPY.disclaimer}</AlertDescription>}
            </div>
            <button
              type="button"
              onClick={runSimulation}
              className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-medium text-stone-800 hover:bg-stone-50"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              {SIMULATOR_COPY.tryAgain}
            </button>
          </div>
        </Alert>
      )}

      {result && <SimulatorResults result={result} />}

      {!result && !simulation.isPending && !simulation.error && (
        <p className="text-sm text-stone-500">{SIMULATOR_COPY.resultsHint}</p>
      )}
    </div>
  );
}
