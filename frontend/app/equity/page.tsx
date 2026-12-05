import type { Metadata } from "next";
import { ModulePage } from "@/components/layout/ModulePage";
import { modules } from "@/config/modules";

export const metadata: Metadata = { title: "Equity" };

export default function EquityPage() {
  return <ModulePage module={modules.equity} />;
}
