import type { Metadata } from "next";
import { ModulePage } from "@/components/layout/ModulePage";
import { modules } from "@/config/modules";

export const metadata: Metadata = { title: "Dashboard" };

export default function DashboardPage() {
  return <ModulePage module={modules.dashboard} />;
}
