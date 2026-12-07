"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { AreaSelector } from "@/components/layout/AreaSelector";
import { HealthIndicator } from "@/components/layout/HealthIndicator";
import { moduleList } from "@/config/modules";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { site } from "@/lib/site";
import { cn } from "@/lib/utils";

const PLANNED_ROUTES = new Set(["/city-explorer", "/accessibility", "/equity", "/simulator", "/reports"]);

export function SiteHeader() {
  const pathname = usePathname();
  const { selectedAreaId } = useSelectedArea();

  const withAreaParam = (href: string) => {
    if (!selectedAreaId) return href;
    return `${href}?area=${encodeURIComponent(selectedAreaId)}`;
  };

  return (
    <header className="border-b border-stone-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-3.5 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <Link href="/" className="text-base font-semibold text-stone-900 hover:text-teal-800">
              {site.name}
            </Link>
            <p className="text-xs text-stone-500">{site.place}</p>
          </div>
          <div className="lg:hidden">
            <HealthIndicator />
          </div>
        </div>

        <nav aria-label="Primary navigation" className="flex flex-wrap items-center gap-1.5 text-sm">
          {moduleList.map((mod) => {
            const active = pathname === mod.href;
            const isPlanned = PLANNED_ROUTES.has(mod.href);
            return (
              <Link
                key={mod.href}
                href={withAreaParam(mod.href)}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                  active
                    ? "bg-teal-50 text-teal-900 ring-1 ring-teal-200"
                    : "text-stone-700 hover:bg-stone-100 hover:text-stone-900"
                )}
              >
                <span>{mod.title}</span>
                {isPlanned && (
                  <span className="rounded bg-stone-100 px-1 py-0.5 text-[10px] text-stone-500">
                    Planned
                  </span>
                )}
              </Link>
            );
          })}
        </nav>

        <div className="flex flex-wrap items-center gap-3">
          <AreaSelector />
          <div className="hidden lg:block">
            <HealthIndicator />
          </div>
        </div>
      </div>
    </header>
  );
}
