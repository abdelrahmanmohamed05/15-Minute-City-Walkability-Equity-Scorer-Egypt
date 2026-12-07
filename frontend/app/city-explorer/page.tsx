import type { Metadata } from "next";
import { CityExplorerClient } from "@/features/city-explorer/CityExplorerClient";

export const metadata: Metadata = { title: "City Explorer" };

export default function CityExplorerPage() {
  return <CityExplorerClient />;
}
