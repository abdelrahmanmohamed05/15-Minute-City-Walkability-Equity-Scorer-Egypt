import type { Metadata } from "next";
import { CityInsightsClient } from "@/features/city-insights/CityInsightsClient";

export const metadata: Metadata = { title: "City insights" };

export default function CityInsightsPage() {
  return <CityInsightsClient />;
}
