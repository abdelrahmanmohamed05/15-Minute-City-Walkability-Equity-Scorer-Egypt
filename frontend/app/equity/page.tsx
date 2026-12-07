import type { Metadata } from "next";
import { EquityClient } from "@/features/equity/EquityClient";

export const metadata: Metadata = { title: "Equity" };

export default function EquityPage() {
  return <EquityClient />;
}
