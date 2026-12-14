import type { Metadata } from "next";

export const metadata: Metadata = { title: "About the data" };

export default function AboutTheDataPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-stone-900">About the data</h1>
      </div>

      <section className="space-y-4 text-base leading-relaxed text-stone-700">
        <p>
          We use public map data and population estimates to measure how many everyday places people
          can walk to in 5, 10 and 15 minutes. Everyday places include healthcare, schools, food and
          groceries, parks and recreation, and public transport.
        </p>
        <p>
          For each city we calculate a walkability score out of 100. It combines how many services
          are within walking distance, how well the streets are connected, how varied those services
          are, and how dense the street network is. We also look at how evenly access is spread, so
          you can see whether some neighbourhoods can reach far more than others.
        </p>
        <p>
          The scores describe what is reachable on foot using the information available on public
          maps. If a place is missing from those maps, it will not be counted, so some areas may look
          less walkable than they are in reality. Population figures are estimates rather than
          official counts.
        </p>
        <p>
          Public transport in Obour City is mostly buses and minibuses, and their stops are not yet
          on open maps. Public transport is not counted for that city, and no values have been
          estimated. Any service category with no mapped places is shown as &ldquo;Not enough
          data&rdquo; instead of zero.
        </p>
        <p>
          The &ldquo;What if?&rdquo; page is a rough planning aid, not a measurement. You can mark
          spots where a new service of a chosen kind might open, and the page estimates how many
          more residents could reach one of them within a 15-minute walk. It measures straight
          lines with an allowance for following real streets, and cities vary in how well that
          matches actual routes, so treat the result as a guide. These estimates are shown for the
          current city only and do not change the walkability or fairness figures.
        </p>
        <p>
          &ldquo;Ask about your city&rdquo; is an optional helper that answers questions about the
          city you are viewing using only the figures on this site. It cannot look anything up
          elsewhere and will say when something is not known. Your written questions are sent to
          an external AI service to be answered; no personal information is included, and the
          questions are not stored on this site. Answers may quote estimates, for example the
          &ldquo;What if?&rdquo; results, and are labelled as such. The helper may be unavailable for
          a while when the service&rsquo;s free usage limit is reached; the rest of the site keeps
          working.
        </p>
      </section>

      <section className="rounded-2xl border border-stone-200 bg-white p-6">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Data credits</h2>
        <ul className="mt-3 space-y-2 text-sm text-stone-700">
          <li>
            Map data © OpenStreetMap contributors, available under the Open Database License (ODbL).
          </li>
          <li>Population estimates: WorldPop, available under CC BY 4.0.</li>
          <li>City boundaries: geoBoundaries, available under CC BY 4.0.</li>
        </ul>
      </section>
    </div>
  );
}
