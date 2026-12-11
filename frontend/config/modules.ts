import type { ModuleDefinition } from "@/types";

export const modules = {
  dashboard: {
    href: "/dashboard",
    title: "Dashboard",
    description: "Overview of citywide walkability and equity indicators.",
  },
  cityExplorer: {
    href: "/city-explorer",
    title: "City explorer",
    description: "Map for browsing neighborhoods and nearby services.",
  },
  accessibility: {
    href: "/accessibility",
    title: "Accessibility",
    description: "Measures of access to daily destinations within a 15-minute walk.",
  },
  equity: {
    href: "/equity",
    title: "Equity",
    description: "Comparison of access across population groups.",
  },
  mlInsights: {
    href: "/ml-insights",
    title: "ML Insights",
    description: "Exploratory machine-learning views of walkability structure: availability, clusters, explainability, validation, and supervised-feasibility assessment.",
  },
  simulator: {
    href: "/simulator",
    title: "Simulator",
    description: "Planned scenarios for new facilities or changes to the walking network.",
  },
  reports: {
    href: "/reports",
    title: "Reports",
    description: "Export of scores, maps, and methodological notes.",
  },
} as const satisfies Record<string, ModuleDefinition>;

export const moduleList: ModuleDefinition[] = Object.values(modules);
