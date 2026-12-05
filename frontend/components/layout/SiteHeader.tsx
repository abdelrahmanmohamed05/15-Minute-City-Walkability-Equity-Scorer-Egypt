import Link from "next/link";
import { moduleList } from "@/config/modules";
import { site } from "@/lib/site";

export function SiteHeader() {
  return (
    <header className="border-b border-stone-200 bg-white">
      <div className="mx-auto flex max-w-5xl flex-col gap-4 px-6 py-4 md:flex-row md:items-center md:justify-between">
        <div>
          <Link href="/" className="text-base font-semibold text-stone-900">
            {site.name}
          </Link>
          <p className="text-sm text-stone-500">{site.place}</p>
        </div>
        <nav className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
          {moduleList.map((module) => (
            <Link key={module.href} href={module.href} className="text-stone-700 hover:text-teal-800">
              {module.title}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
