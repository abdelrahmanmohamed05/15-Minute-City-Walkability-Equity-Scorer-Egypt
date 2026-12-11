import type { Metadata } from "next";
import { MlInsightsClient } from "@/features/ml-insights/MlInsightsClient";

export const metadata: Metadata = { title: "ML Insights" };

export default function MlInsightsPage() {
  return <MlInsightsClient />;
}
