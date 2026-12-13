import type { Metadata } from "next";
import { SimulatorClient } from "@/features/simulator/SimulatorClient";

export const metadata: Metadata = { title: "What if?" };

export default function SimulatorPage() {
  return <SimulatorClient />;
}
