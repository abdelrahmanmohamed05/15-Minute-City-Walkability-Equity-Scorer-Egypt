import type { Metadata } from "next";
import { CompareCitiesClient } from "@/features/compare-cities/CompareCitiesClient";

export const metadata: Metadata = { title: "Compare cities" };

export default function CompareCitiesPage() {
  return <CompareCitiesClient />;
}
