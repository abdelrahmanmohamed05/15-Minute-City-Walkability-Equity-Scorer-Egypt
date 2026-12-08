import Link from "next/link";
import { moduleList } from "@/config/modules";
import { env } from "@/config/env";
import { site } from "@/lib/site";

export default function HomePage() {
  return (
    <div className="mx-auto max-w-5xl px-6 py-12">
      <p className="text-sm font-medium uppercase tracking-wide text-teal-800">
        Egypt · Initial development phase
      </p>
      <h1 className="mt-3 text-4xl font-semibold tracking-tight text-stone-900">{site.name}</h1>
      <p className="mt-4 max-w-3xl text-lg text-stone-600">{site.summary}</p>
      <p className="mt-4 max-w-3xl text-sm text-stone-500">
        The Dashboard, City Explorer, Accessibility, Equity, and Reports views are available.
        The Simulator is planned. The configured API base URL is {env.apiUrl}.
      </p>
      <ul className="mt-10 grid gap-4 sm:grid-cols-2">
        {moduleList.map((module) => (
          <li key={module.href}>
            <Link
              href={module.href}
              className="block h-full rounded-lg border border-stone-200 bg-white p-5 hover:border-teal-800"
            >
              <h2 className="text-lg font-medium text-stone-900">{module.title}</h2>
              <p className="mt-2 text-sm text-stone-600">{module.description}</p>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
