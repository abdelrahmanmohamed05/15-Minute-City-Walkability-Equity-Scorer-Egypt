import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Not ready yet" };

export default function SimulatorPage() {
  return (
    <section className="mx-auto max-w-2xl px-6 py-16 text-center">
      <h1 className="text-2xl font-semibold tracking-tight text-stone-900">
        This page isn&apos;t ready yet
      </h1>
      <p className="mt-3 text-stone-600">
        We&apos;re still building this feature. In the meantime, you can see how walkable a city is
        right now.
      </p>
      <Link
        href="/"
        className="mt-6 inline-flex items-center rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800"
      >
        Back to home
      </Link>
    </section>
  );
}
