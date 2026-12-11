/**
 * Turns backend data-quality warnings into a short list of plain-language
 * notes for the collapsed "About this data" disclosure.
 *
 * Notes are keyed by warning `code`. Internal warning codes never reach the
 * page: unknown codes, and codes that describe internal processing rather than
 * anything a visitor should care about, are dropped entirely.
 */

import type { DataQualityWarning } from "@/types";

const SPARSITY_NOTE =
  "Some services in this area may not appear on public maps yet, so results may underestimate access.";

const CODE_NOTES: Record<string, string> = {
  POPULATION_MODELED_2020: "Population figures are estimates, not official census counts.",
  OSM_SIDEWALK_TAGS_MISSING:
    "Sidewalk information is incomplete on public maps, so it isn't included in the score.",
};

const HIDDEN_CODES = new Set([
  "VORONOI_UNASSIGNED_POPULATION",
  "UNSNAPPED_POIS_EXCLUDED",
  "ISOCHRONE_ORIGIN_SAMPLE",
]);

const MAX_NOTES = 3;

export function buildDataNotes(warnings: DataQualityWarning[] | null | undefined): string[] {
  if (!warnings || warnings.length === 0) return [];

  const notes: string[] = [];
  for (const warning of warnings) {
    const code = warning.code ?? "";
    if (HIDDEN_CODES.has(code)) continue;

    let note: string | null = CODE_NOTES[code] ?? null;
    if (!note && (code.includes("OSM_SPARSITY") || warning.severity === "high")) {
      note = SPARSITY_NOTE;
    }
    if (!note) continue;

    if (!notes.includes(note)) notes.push(note);
    if (notes.length >= MAX_NOTES) break;
  }
  return notes;
}
