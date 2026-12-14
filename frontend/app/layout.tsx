import type { Metadata } from "next";
import { Suspense } from "react";
import { QueryProvider } from "@/components/layout/QueryProvider";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { CityAssistant } from "@/features/assistant/CityAssistant";
import { SelectedAreaProvider } from "@/hooks/useSelectedArea";
import { site } from "@/lib/site";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: `${site.name} – ${site.place}`,
    template: `%s · ${site.name}`,
  },
  description: site.summary,
  icons: {
    icon: "/icon.svg",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-stone-50 text-stone-900 antialiased">
        <QueryProvider>
          <Suspense fallback={<div className="h-16 border-b border-stone-200 bg-white" />}>
            <SelectedAreaProvider>
              <SiteHeader />
              <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">{children}</main>
              <CityAssistant />
            </SelectedAreaProvider>
          </Suspense>
        </QueryProvider>
      </body>
    </html>
  );
}
