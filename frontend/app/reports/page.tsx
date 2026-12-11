import type { Metadata } from "next";
import { ReportsClient } from "@/features/reports/ReportsClient";

export const metadata: Metadata = { title: "Download city summary" };

export default function ReportsPage() {
  return <ReportsClient />;
}
