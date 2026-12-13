"use client";

import {
  SIMULATOR_COPY,
  SIMULATOR_LIMITED_LABEL,
  SIMULATOR_MEASURES,
  SIMULATOR_NO_SERVICE_LABEL,
  formatCount,
  formatPercent,
  serviceCategoryColor,
  serviceCategoryLabel,
  simulatorHeadline,
  simulatorHypotheticalNote,
} from "@/lib/presentation/labels";
import type {
  SimulatorBeforeAfter,
  SimulationResponse,
  SimulatorResidents,
} from "@/types";

function Bar({
  label,
  value,
  color,
}: {
  label: string;
  value: SimulatorResidents;
  color: string;
}) {
  const width = Math.max(0, Math.min(100, value.pct));
  return (
    <div className="flex items-center gap-2 text-[11px] text-stone-600">
      <span className="w-11 shrink-0">{label}</span>
      <div className="h-2 min-w-0 flex-1 overflow-hidden rounded-full bg-stone-100">
        <div
          className="h-2 rounded-full transition-[width] duration-500"
          style={{ width: `${width}%`, backgroundColor: color }}
        />
      </div>
      <span className="w-24 shrink-0 text-right tabular-nums">
        {formatCount(value.residents)} ({formatPercent(value.pct)})
      </span>
    </div>
  );
}

function MeasureBars({ label, data }: { label: string; data: SimulatorBeforeAfter }) {
  return (
    <div className="space-y-1">
      <p className="text-xs font-medium text-stone-700">{label}</p>
      <Bar label={SIMULATOR_COPY.beforeLabel} value={data.before} color="#a8a29e" />
      <Bar label={SIMULATOR_COPY.afterLabel} value={data.after} color="#0f766e" />
    </div>
  );
}

function BeforeAfterCard({ label, data }: { label: string; data: SimulatorBeforeAfter }) {
  return (
    <div className="rounded-xl border border-stone-200 p-3">
      <p className="text-xs font-medium text-stone-700">{label}</p>
      <dl className="mt-2 space-y-1 text-xs text-stone-600">
        <div className="flex items-baseline justify-between gap-2">
          <dt>{SIMULATOR_COPY.beforeLabel}</dt>
          <dd className="tabular-nums">
            {formatCount(data.before.residents)} ({formatPercent(data.before.pct)})
          </dd>
        </div>
        <div className="flex items-baseline justify-between gap-2">
          <dt>{SIMULATOR_COPY.afterLabel}</dt>
          <dd className="font-semibold text-stone-900 tabular-nums">
            {formatCount(data.after.residents)} ({formatPercent(data.after.pct)})
          </dd>
        </div>
      </dl>
    </div>
  );
}

export function SimulatorResults({ result }: { result: SimulationResponse }) {
  const additionalResidents =
    result.within_15_min.after.residents - result.within_15_min.before.residents;
  const hypothetical = new Set(result.hypothetical_categories);
  const noBeneficiaries = result.beneficiaries.features.length === 0;

  return (
    <section
      aria-label={SIMULATOR_COPY.resultsTitle}
      className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5"
    >
      <h2 className="text-base font-semibold text-stone-900">{SIMULATOR_COPY.resultsTitle}</h2>
      <p className="text-sm leading-relaxed text-stone-800">
        {simulatorHeadline(additionalResidents, result.affected_categories)}
      </p>

      {result.hypothetical_categories.map((category) => (
        <p
          key={category}
          className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs leading-relaxed text-amber-900"
        >
          {simulatorHypotheticalNote(category)}
        </p>
      ))}

      <div className="space-y-3">
        {SIMULATOR_MEASURES.map(({ key, label }) => (
          <MeasureBars key={key} label={label} data={result[key]} />
        ))}
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <BeforeAfterCard label={SIMULATOR_NO_SERVICE_LABEL} data={result.no_service_15_min} />
        <BeforeAfterCard label={SIMULATOR_LIMITED_LABEL} data={result.limited_access} />
      </div>

      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wide text-stone-500">
          {SIMULATOR_COPY.byCategoryTitle}
        </h3>
        <ul className="mt-2 divide-y divide-stone-100">
          {result.by_category.map((item) => (
            <li key={item.category} className="flex flex-wrap items-center gap-x-2 gap-y-1 py-2">
              <span
                aria-hidden="true"
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: serviceCategoryColor(item.category) }}
              />
              <span className="text-sm font-medium text-stone-800">
                {serviceCategoryLabel(item.category)}
              </span>
              {hypothetical.has(item.category) && (
                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                  {SIMULATOR_COPY.whatIfBadge}
                </span>
              )}
              <span className="ml-auto text-xs text-stone-600 tabular-nums">
                {formatCount(item.residents_within_15_min_before)} →{" "}
                {formatCount(item.residents_within_15_min_after)} {SIMULATOR_COPY.residentsLabel}
              </span>
            </li>
          ))}
        </ul>
      </div>

      {noBeneficiaries && (
        <p className="rounded-lg bg-stone-50 p-3 text-xs text-stone-600">
          {SIMULATOR_COPY.noBeneficiaries}
        </p>
      )}
    </section>
  );
}
