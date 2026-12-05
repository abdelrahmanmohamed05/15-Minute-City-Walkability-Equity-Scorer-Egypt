import type { Metadata } from "next";
import { ModulePage } from "@/components/layout/ModulePage";
import { modules } from "@/config/modules";

export const metadata: Metadata = { title: "City explorer" };

export default function CityExplorerPage() {
  return <ModulePage module={modules.cityExplorer} />;
}
