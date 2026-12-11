import type { Metadata } from "next";
import { NeighborhoodTypesClient } from "@/features/neighborhood-types/NeighborhoodTypesClient";

export const metadata: Metadata = { title: "Neighborhood types" };

export default function NeighborhoodTypesPage() {
  return <NeighborhoodTypesClient />;
}
