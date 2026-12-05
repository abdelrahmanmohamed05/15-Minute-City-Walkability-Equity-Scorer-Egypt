import type { Metadata } from "next";
import { ModulePage } from "@/components/layout/ModulePage";
import { modules } from "@/config/modules";

export const metadata: Metadata = { title: "Reports" };

export default function ReportsPage() {
  return <ModulePage module={modules.reports} />;
}
