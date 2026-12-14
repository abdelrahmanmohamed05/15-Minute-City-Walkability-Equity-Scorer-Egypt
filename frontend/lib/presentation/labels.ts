/**
 * Single source of user-facing wording for the presentation layer.
 *
 * Everything here is written for a general audience: no internal phase names,
 * no dataset names, no metric jargon, and no raw codes. Numbers are rounded
 * sensibly and missing values are always shown as "Not available" rather than
 * null, NaN or a misleading zero.
 */

export const NOT_AVAILABLE = "Not available";

/* -------------------------------------------------------------------------- */
/* Number formatting                                                           */
/* -------------------------------------------------------------------------- */

function isUsable(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

/** Walkability / accessibility style score: rounded to a whole number. */
export function formatScore(value: number | null | undefined): string {
  if (!isUsable(value)) return NOT_AVAILABLE;
  return Math.round(value).toLocaleString("en-US");
}

/** Percentage with at most one decimal place. */
export function formatPercent(value: number | null | undefined, decimals = 1): string {
  if (!isUsable(value)) return NOT_AVAILABLE;
  return `${value.toFixed(decimals)}%`;
}

/** Whole count with thousands separators. */
export function formatCount(value: number | null | undefined): string {
  if (!isUsable(value)) return NOT_AVAILABLE;
  return Math.round(value).toLocaleString("en-US");
}

/** Decimal number with a bounded number of places. */
export function formatDecimal(value: number | null | undefined, decimals = 1): string {
  if (!isUsable(value)) return NOT_AVAILABLE;
  return value.toFixed(decimals);
}

/** Short "0–100" style score used inside sentences. */
export function formatOutOf100(value: number | null | undefined): string {
  if (!isUsable(value)) return NOT_AVAILABLE;
  return `${Math.round(value)} out of 100`;
}

/* -------------------------------------------------------------------------- */
/* Walkability grades                                                          */
/* -------------------------------------------------------------------------- */

export type GradeLabel = "Excellent" | "Good" | "Fair" | "Poor" | "Very poor" | "Not available";

export type WalkabilityGrade = {
  label: GradeLabel;
  /** Hex colour reserved for grade chips and charts. */
  color: string;
  /** One short sentence explaining what the grade means. */
  meaning: string;
};

export function walkabilityGrade(score: number | null | undefined): WalkabilityGrade {
  if (!isUsable(score)) {
    return {
      label: "Not available",
      color: "#a8a29e",
      meaning: "We don't have a walkability score for this city yet.",
    };
  }
  if (score >= 80) {
    return {
      label: "Excellent",
      color: "#0f766e",
      meaning: "Most everyday places are within a short walk of where people live.",
    };
  }
  if (score >= 65) {
    return {
      label: "Good",
      color: "#0891b2",
      meaning: "Many everyday places are within a short walk, with a few gaps.",
    };
  }
  if (score >= 50) {
    return {
      label: "Fair",
      color: "#ca8a04",
      meaning: "Some everyday places are walkable, but not everything people need.",
    };
  }
  if (score >= 35) {
    return {
      label: "Poor",
      color: "#ea580c",
      meaning: "Only a few everyday places are within walking distance.",
    };
  }
  return {
    label: "Very poor",
    color: "#b91c1c",
    meaning: "Very little is within walking distance, so most trips need another way to travel.",
  };
}

/* -------------------------------------------------------------------------- */
/* Access to daily needs                                                       */
/* -------------------------------------------------------------------------- */

/** Friendly names for the everyday services the map data covers. */
export const SERVICE_CATEGORY_META: Record<
  string,
  { label: string; color: string; iconKey: "healthcare" | "education" | "grocery" | "parks" | "transport" }
> = {
  healthcare: { label: "Healthcare", color: "#dc2626", iconKey: "healthcare" },
  education: { label: "Schools", color: "#2563eb", iconKey: "education" },
  grocery: { label: "Food and groceries", color: "#16a34a", iconKey: "grocery" },
  parks_recreation: { label: "Parks and recreation", color: "#059669", iconKey: "parks" },
  public_transport: { label: "Public transport", color: "#7c3aed", iconKey: "transport" },
};

export function serviceCategoryLabel(key: string): string {
  return SERVICE_CATEGORY_META[key]?.label ?? key;
}

export function serviceCategoryColor(key: string): string {
  return SERVICE_CATEGORY_META[key]?.color ?? "#57534e";
}

/* -------------------------------------------------------------------------- */
/* Missing map data                                                            */
/* -------------------------------------------------------------------------- */

/** Shown wherever a value is skipped because the service is not mapped. */
export const NOT_ENOUGH_DATA = "Not enough data";

/** Larger stand-in value used on a whole category card. */
export const NOT_ENOUGH_MAP_DATA = "Not enough map data yet";

const SPARSE_TRANSPORT_NOTE =
  "Buses and minibuses run here, but their stops aren't on open maps yet, so this isn't counted.";

const SPARSE_CATEGORY_NOTE =
  "Services in this category aren't on open maps yet for this area, so they aren't counted.";

/** One plain sentence explaining why a category has no value. */
export function sparseCategoryNote(key: string): string {
  return key === "public_transport" ? SPARSE_TRANSPORT_NOTE : SPARSE_CATEGORY_NOTE;
}

/** "Not enough data: Public transport" — for compact places such as cards and table cells. */
export function sparseCategoryGapLabel(keys: string[]): string {
  const names = keys.map(serviceCategoryLabel).join(", ");
  return names ? `${NOT_ENOUGH_DATA}: ${names}` : NOT_ENOUGH_DATA;
}

/** Neutral note placed under a score when some categories are not mapped. */
export const SPARSE_SCORE_NOTE =
  "This score is based on the services available on open maps; some categories are missing for this area.";

/** Neutral note for pages that compare the four walkability factors. */
export function sparseFactorsNote(keys: string[]): string {
  const names = keys.map(serviceCategoryLabel).join(", ");
  return `${NOT_ENOUGH_DATA}: ${names}. Services in this category aren't on open maps yet for this area, so they aren't counted.`;
}

/* -------------------------------------------------------------------------- */
/* Fairness of access                                                          */
/* -------------------------------------------------------------------------- */

export type FairnessLabel = "Fair" | "Uneven" | "Very uneven" | "Not available";

export type Fairness = {
  label: FairnessLabel;
  sentence: string;
};

/**
 * Describes how evenly everyday places can be reached. The raw fairness number
 * is intentionally not returned here — callers may expose it through a small
 * tooltip using `formatFairnessValue`.
 */
export function fairnessOfAccess(concentration: number | null | undefined): Fairness {
  if (!isUsable(concentration)) {
    return {
      label: "Not available",
      sentence: "We don't have enough data to describe how evenly access is spread.",
    };
  }
  if (concentration < 0.3) {
    return {
      label: "Fair",
      sentence: "Access to everyday places is spread fairly evenly across the city.",
    };
  }
  if (concentration < 0.5) {
    return {
      label: "Uneven",
      sentence: "Some neighbourhoods can reach many more everyday places than others.",
    };
  }
  return {
    label: "Very uneven",
    sentence: "Access is very uneven — a few areas can reach much more than the rest.",
  };
}

/** Raw fairness number, shown at most inside a small tooltip. */
export function formatFairnessValue(concentration: number | null | undefined): string {
  return formatDecimal(concentration, 2);
}

/* -------------------------------------------------------------------------- */
/* Simulator                                                                   */
/* -------------------------------------------------------------------------- */

export const SIMULATOR_MAX_PLACES = 5;

/** Singular noun used in the plain-language result sentence. */
export function simulatorServiceNoun(category: string): string {
  const nouns: Record<string, string> = {
    healthcare: "a clinic",
    education: "a school",
    grocery: "a food shop",
    parks_recreation: "a park",
    public_transport: "a public transport stop",
  };
  return nouns[category] ?? "a service";
}

/** Plural noun used when a kind of service is not mapped for this area yet. */
function simulatorServiceNounPlural(category: string): string {
  const nouns: Record<string, string> = {
    healthcare: "clinics",
    education: "schools",
    grocery: "food shops",
    parks_recreation: "parks",
    public_transport: "public transport stops",
  };
  return nouns[category] ?? `${serviceCategoryLabel(category).toLowerCase()} places`;
}

/** "There are no public transport stops on open maps..." for a what-if category. */
export function simulatorHypotheticalNote(category: string): string {
  return `There are no ${simulatorServiceNounPlural(category)} on open maps for this area yet, so this shows what could change if some existed.`;
}

export const SIMULATOR_NO_CHANGE = "No change for these locations.";

/** "About 1,240 more residents could reach a clinic within a 15-minute walk." */
export function simulatorHeadline(additionalResidents: number, categories: string[]): string {
  if (!isUsable(additionalResidents) || Math.round(additionalResidents) <= 0) {
    return SIMULATOR_NO_CHANGE;
  }
  const noun = categories.length === 1 ? simulatorServiceNoun(categories[0]) : "one of these places";
  const residents = Math.round(additionalResidents) === 1 ? "resident" : "residents";
  return `About ${formatCount(additionalResidents)} more ${residents} could reach ${noun} within a 15-minute walk.`;
}

export const SIMULATOR_COPY = {
  title: "What if we add a service here?",
  intro:
    "Choose a kind of service, tap up to five spots on the map, and see how many more people could reach it on foot.",
  chooseKind: "Choose a kind of service",
  tapMap: "Tap the map to add places",
  existingServicesNote: "Existing places of this kind are already shown on the map.",
  placesCount: (count: number) => `${count} of ${SIMULATOR_MAX_PLACES} places added`,
  placeLabel: (index: number) => `Place ${index}`,
  noPlaces: "No places added yet.",
  undo: "Undo last place",
  remove: "Remove",
  clearAll: "Clear all",
  run: "See the impact",
  running: "Working out the impact…",
  outsideCity: (city: string) =>
    `That spot is outside ${city}. Tap inside the city boundary to add a place.`,
  maxPlaces: `You can add up to ${SIMULATOR_MAX_PLACES} places at a time.`,
  addOneFirst: "Add at least one place on the map first.",
  disclaimer: "This is an estimate based on walking distances; real routes may differ.",
  resultsTitle: "What could change",
  resultsHint: "Add a place and choose “See the impact” to see who could reach it on foot.",
  beforeLabel: "Before",
  afterLabel: "After",
  residentsLabel: "residents",
  byCategoryTitle: "By kind of service",
  error: "We couldn't work out the impact just now. Please try again.",
  tryAgain: "Try again",
  noBeneficiaries: "No neighbourhoods would gain better access from these places.",
  mapLegend: "Neighbourhoods that could benefit",
  mapLegendNote: "Shaded places are where people would gain better access.",
  loading: "Working out the impact…",
  whatIfBadge: "What-if",
  stillLoading: "The city map is still loading. Please try again in a moment.",
  mapError: "We couldn't load the city map just now. Please try again in a moment.",
} as const;

/** Labels for the three headline before/after measures. */
export const SIMULATOR_MEASURES: Array<{
  key: "within_5_min" | "within_10_min" | "within_15_min";
  label: string;
}> = [
  { key: "within_5_min", label: "At least one service within a 5-minute walk" },
  { key: "within_10_min", label: "At least one service within a 10-minute walk" },
  { key: "within_15_min", label: "At least one service within a 15-minute walk" },
];

export const SIMULATOR_NO_SERVICE_LABEL = "No service within a 15-minute walk";
export const SIMULATOR_LIMITED_LABEL = "Limited access to everyday services";

/* -------------------------------------------------------------------------- */
/* Dimension wording                                                           */
/* -------------------------------------------------------------------------- */

/** Friendly names for the four things that make up the walkability score. */
export const WALKABILITY_FACTOR_LABELS: Record<string, string> = {
  accessibility: "Access to services",
  connectivity: "Street connectivity",
  service_diversity: "Variety of services",
  network_density: "Street density",
};

export function walkabilityFactorLabel(key: string): string {
  return WALKABILITY_FACTOR_LABELS[key] ?? key.replace(/_/g, " ");
}

/* -------------------------------------------------------------------------- */
/* City naming                                                                 */
/* -------------------------------------------------------------------------- */

/** "Nasr City, Cairo" — the only city name a visitor ever sees. */
export function cityLabel(area: { name: string; governorate: string }): string {
  return area.governorate ? `${area.name}, ${area.governorate}` : area.name;
}

/* -------------------------------------------------------------------------- */
/* City assistant                                                              */
/* -------------------------------------------------------------------------- */

/** Starter questions offered before the visitor has typed anything. */
export function assistantStarterQuestions(city: string): string[] {
  return [
    `How walkable is ${city}?`,
    `What can people reach within a 15-minute walk in ${city}?`,
    `Which everyday services are missing from open maps in ${city}?`,
    `How evenly is access spread across ${city}?`,
  ];
}

export const ASSISTANT_COPY = {
  button: "Ask about your city",
  title: "Ask about your city",
  subtitle: "Answers come from this project's data only.",
  intro: "Ask a question about everyday services, walking distances or fairness in the city you are viewing.",
  placeholder: "Type your question",
  send: "Send",
  thinking: "Looking through this city's data…",
  error: "We couldn't get an answer just now. Please try again.",
  tryAgain: "Try again",
  close: "Close",
  minimize: "Minimize",
  startersLabel: "Try one of these:",
  yourQuestion: "You asked",
  note: "Answers come from this project's data and may be estimates. Your questions are sent to an AI service.",
} as const;

/** Neutral note placed under any answer that describes a what-if estimate. */
export const ASSISTANT_ESTIMATE_NOTE =
  "This is an estimate based on walking distances, not a measured result.";

/** Answers in Arabic are laid out right to left. */
export function isArabicText(text: string): boolean {
  return /[\u0600-\u06ff]/.test(text);
}
