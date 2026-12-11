"use client";

import { ChevronDown, Info } from "lucide-react";
import { buildDataNotes } from "@/lib/presentation/dataNotes";
import type { DataQualityWarning } from "@/types";

/**
 * A single, collapsed, neutral note explaining where the numbers come from.
 * Internal warning codes and severities never reach the page: only the plain
 * sentences returned by `buildDataNotes` are rendered.
 */
export function DataQualityBanner({
  warnings,
}: {
  warnings: DataQualityWarning[] | null | undefined;
}) {
  const notes = buildDataNotes(warnings);
  if (notes.length === 0) {
    return null;
  }

  return (
    <section aria-label="About this data">
      <details className="group rounded-xl border border-stone-200 bg-stone-50">
        <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-sm font-medium text-stone-700 [&::-webkit-details-marker]:hidden">
          <Info className="h-4 w-4 shrink-0 text-stone-400" aria-hidden="true" />
          About this data
          <ChevronDown
            className="ml-auto h-4 w-4 shrink-0 text-stone-400 transition-transform group-open:rotate-180"
            aria-hidden="true"
          />
        </summary>
        <ul className="space-y-2 border-t border-stone-200 px-4 py-3">
          {notes.map((note) => (
            <li key={note} className="flex gap-2 text-sm leading-relaxed text-stone-600">
              <span
                className="mt-2 h-1 w-1 shrink-0 rounded-full bg-stone-400"
                aria-hidden="true"
              />
              <span>{note}</span>
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}
