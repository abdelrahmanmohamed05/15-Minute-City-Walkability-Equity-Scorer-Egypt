import type { Metadata } from "next";
import { ModulePage } from "@/components/layout/ModulePage";
import { modules } from "@/config/modules";

export const metadata: Metadata = { title: "Accessibility" };

export default function AccessibilityPage() {
  return <ModulePage module={modules.accessibility} />;
}
