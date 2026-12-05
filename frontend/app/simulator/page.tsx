import type { Metadata } from "next";
import { ModulePage } from "@/components/layout/ModulePage";
import { modules } from "@/config/modules";

export const metadata: Metadata = { title: "Simulator" };

export default function SimulatorPage() {
  return <ModulePage module={modules.simulator} />;
}
