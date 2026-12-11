"use client";

import { Info } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AreaSelector } from "@/components/layout/AreaSelector";
import { moduleList } from "@/config/modules";
import { useHealth } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { site } from "@/lib/site";
import { cn } from "@/lib/utils";

export function SiteHeader() {
  const pathname = usePathname();
  const { selectedAreaId } = useSelectedArea();
  const { data, isLoading, isError, isFetching, refetch } = useHealth();

  const apiDown = isError || (!isLoading && !data);

  const withAreaParam = (href: string) => {
    if (!selectedAreaId) return href;
    return `${href}?area=${encodeURIComponent(selectedAreaId)}`;
  };

  return (
    <header className="print:hidden border-b border-stone-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-3.5 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
        <Link href="/" className="shrink-0">
          <span className="text-base font-semibold text-stone-900 hover:text-teal-800">
            {site.name}
          </span>
          <span className="block text-xs text-stone-500">{site.place}</span>
        </Link>

        <nav
          aria-label="Primary navigation"
          className="flex flex-wrap items-center gap-1.5 text-sm"
        >
          {moduleList.map((mod) => {
            const active = pathname === mod.href;
            return (
              <Link
                key={mod.href}
                href={withAreaParam(mod.href)}
                className={cn(
                  "inline-flex items-center rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                  active
                    ? "bg-teal-50 text-teal-900 ring-1 ring-teal-200"
                    : "text-stone-700 hover:bg-stone-100 hover:text-stone-900"
                )}
              >
                {mod.title}
              </Link>
            );
          })}
        </nav>

        <AreaSelector />
      </div>

      {apiDown && (
        <div className="border-t border-stone-200 bg-stone-50">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
            <span className="inline-flex items-center gap-2 text-sm text-stone-700">
              <Info className="h-4 w-4 shrink-0 text-stone-400" aria-hidden="true" />
              We can&apos;t load city data right now. Please try again in a moment.
            </span>
            <button
              type="button"
              onClick={() => void refetch()}
              disabled={isFetching}
              className="inline-flex h-8 items-center rounded-lg border border-stone-300 bg-white px-3 text-xs font-medium text-stone-700 hover:bg-stone-100 disabled:opacity-60"
            >
              Try again
            </button>
          </div>
        </div>
      )}
    </header>
  );
}
