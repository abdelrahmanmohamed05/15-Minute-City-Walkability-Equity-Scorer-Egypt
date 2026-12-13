import type { ModuleDefinition } from "@/types";

export const modules = {
  home: {
    href: "/",
    title: "Home",
    description: "Pick a city and see how walkable it is.",
  },
  cityExplorer: {
    href: "/city-explorer",
    title: "Explore the map",
    description: "See walkability and nearby services on a map of the city.",
  },
  cityInsights: {
    href: "/city-insights",
    title: "City insights",
    description: "How walkable the city is, what you can reach on foot, and who has access.",
  },
  simulator: {
    href: "/simulator",
    title: "What if?",
    description: "See who could reach a new service on foot if it opened somewhere in the city.",
  },
  compareCities: {
    href: "/compare-cities",
    title: "Compare cities",
    description: "Put cities side by side and compare how walkable they are.",
  },
  neighborhoodTypes: {
    href: "/neighborhood-types",
    title: "Neighborhood types",
    description: "Groups of neighborhoods that walk and reach services in similar ways.",
  },
  aboutTheData: {
    href: "/about-the-data",
    title: "About the data",
    description: "Where the numbers come from and how they are put together.",
  },
} as const satisfies Record<string, ModuleDefinition>;

export const moduleList: ModuleDefinition[] = Object.values(modules);
