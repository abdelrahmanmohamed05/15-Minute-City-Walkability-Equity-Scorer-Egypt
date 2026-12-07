import type { Metadata } from "next";
import { AccessibilityClient } from "@/features/accessibility/AccessibilityClient";

export const metadata: Metadata = { title: "Accessibility" };

export default function AccessibilityPage() {
  return <AccessibilityClient />;
}
