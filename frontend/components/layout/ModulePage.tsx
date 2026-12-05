import type { ModuleDefinition } from "@/types";

export function ModulePage({ module }: { module: ModuleDefinition }) {
  return (
    <section className="mx-auto max-w-5xl px-6 py-10">
      <p className="text-sm font-medium uppercase tracking-wide text-teal-800">
        Initial development phase
      </p>
      <h1 className="mt-2 text-3xl font-semibold text-stone-900">{module.title}</h1>
      <p className="mt-4 max-w-3xl text-stone-600">{module.description}</p>
      <div className="mt-8 rounded-lg border border-stone-200 bg-white p-6">
        <h2 className="text-lg font-medium text-stone-900">Status</h2>
        <p className="mt-2 text-stone-600">
          This screen is a placeholder. Maps, charts, scores, and analysis workflows are not
          implemented yet.
        </p>
      </div>
    </section>
  );
}
