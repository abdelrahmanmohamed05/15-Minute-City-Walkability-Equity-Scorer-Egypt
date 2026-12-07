import { expect, test, type Page } from "@playwright/test";

const API_BASE_URL = process.env.PLAYWRIGHT_API_URL ?? "http://localhost:8000";
const AREAS = ["nasr_city", "heliopolis", "obour_city"] as const;
const areaNames = {
  nasr_city: "Nasr City",
  heliopolis: "Heliopolis",
  obour_city: "Obour City",
} as const;

type Overview = {
  walkability: { mean_walkability_score: number };
  accessibility: { avg_reachable_pois_cumulative: { "15m": number } };
  equity: {
    population_weighted_accessibility_score: number;
    zero_access_population_pct: number;
    gini_accessibility_score: number;
    standard_theil_t: number;
    theil_positive_access_only: number;
  };
};

async function getOverview(areaId: string): Promise<Overview> {
  const response = await fetch(`${API_BASE_URL}/api/v1/areas/${areaId}/overview`);
  expect(response.ok).toBeTruthy();
  return (await response.json()) as Overview;
}

function metric(value: number, decimals: number): string {
  return value.toFixed(decimals);
}

test.describe("live application integration", () => {
  const browserErrors = new WeakMap<Page, string[]>();

  test.beforeEach(({ page }) => {
    const errors: string[] = [];
    browserErrors.set(page, errors);
    page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(`console: ${message.text()}`);
    });
    page.on("response", (response) => {
      if (response.status() >= 400 && !/tile\.openstreetmap\.org/.test(response.url())) {
        errors.push(`http ${response.status()}: ${response.url()}`);
      }
    });
  });

  test.afterEach(({ page }, testInfo) => {
    const errors = browserErrors.get(page) ?? [];
    if (errors.length > 0) {
      console.log(`[browser diagnostics] ${testInfo.title}: ${errors.join(" | ")}`);
    }
    expect(errors).toEqual([]);
  });

  test("dashboard renders API-backed KPIs and restores area URL state", async ({ page }) => {
    const overview = await getOverview("nasr_city");

    await page.goto("/dashboard?area=nasr_city");
    await expect(page.getByRole("heading", { name: "Nasr City" })).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Key performance indicators" }).getByText(
        metric(overview.walkability.mean_walkability_score, 2),
        { exact: true }
      )
    ).toBeVisible();
    await expect(page.getByText("Mean Walkability Score", { exact: true })).toBeVisible();
    await expect(page.getByText("Walkability Dimension Averages", { exact: true })).toBeVisible();
    await expect(page.getByText("Cumulative Walking Accessibility (5 / 10 / 15 min)", { exact: true })).toBeVisible();
    await expect(page.locator("body")).not.toContainText("NaN");

    await page.getByLabel("Study Area").selectOption("heliopolis");
    await expect(page).toHaveURL(/area=heliopolis/);
    await expect(page.getByRole("heading", { name: "Heliopolis" })).toBeVisible();
    await page.goto("/dashboard?area=nasr_city");
    await page.goto("/dashboard?area=heliopolis");
    await page.goBack();
    await expect(page).toHaveURL(/area=nasr_city/);
    await expect(page.getByRole("heading", { name: "Nasr City" })).toBeVisible();
    await page.goForward();
    await expect(page).toHaveURL(/area=heliopolis/);
    await expect(page.getByRole("heading", { name: "Heliopolis" })).toBeVisible();

    await page.getByRole("button", { name: "Refresh cached API data" }).click();
    await expect(page.getByRole("button", { name: /Refresh cached API data|Refreshing/ })).toBeVisible();
  });

  test("City Explorer initializes MapLibre and keeps heavy layers opt-in", async ({ page }) => {
    const failedRequests: Array<{ url: string; reason: string }> = [];
    const isochroneRequests: string[] = [];
    page.on("requestfailed", (request) =>
      failedRequests.push({ url: request.url(), reason: request.failure()?.errorText ?? "unknown" })
    );
    page.on("request", (request) => {
      if (request.url().includes("/isochrones")) isochroneRequests.push(request.url());
    });

    await page.goto("/city-explorer");
    await expect(page.getByRole("heading", { name: /City Explorer — Nasr City/ })).toBeVisible();
    await expect(page.locator('[aria-label="Interactive study area map"]')).toBeVisible();
    await expect(page.getByText(/OpenStreetMap contributors/)).toBeVisible();
    await expect(page.getByText("Feature Inspector", { exact: true })).toBeVisible();
    await expect(page.getByText("Unavailable", { exact: true })).toBeVisible();
    expect(isochroneRequests).toEqual([]);

    await page.getByLabel("15-Min Accessibility").check();
    await expect(page.getByText("15-Min Accessibility", { exact: true })).toBeVisible();
    await page.getByLabel("Essential POIs Overlay").check();
    await expect(page.getByRole("button", { name: "Healthcare" })).toBeVisible();
    await page.getByRole("button", { name: "Healthcare" }).click();
    await page.getByLabel("Walking Isochrones (Opt-In)").check();
    await expect.poll(() => isochroneRequests.length).toBeGreaterThan(0);

    for (const areaId of AREAS) {
      await page.getByLabel("Study Area", { exact: true }).selectOption(areaId);
      await expect(page).toHaveURL(new RegExp(`area=${areaId}`));
      await expect(page.getByRole("heading", { name: new RegExp(`City Explorer — ${areaNames[areaId]}`) })).toBeVisible();
    }

    const nucaOption = page.getByLabel("Study Area").locator('option[value="obour_city_nuca"]');
    await expect(nucaOption).toBeDisabled();
    const tileFailures = failedRequests.filter(({ url }) => /tile\.openstreetmap\.org/.test(url));
    const unexpectedFailures = failedRequests.filter(
      ({ url, reason }) => !/tile\.openstreetmap\.org/.test(url) && !/ABORTED|abort/i.test(reason)
    );
    expect(unexpectedFailures).toEqual([]);
    test.info().annotations.push({
      type: "environment",
      description: tileFailures.length > 0 ? `OSM tile requests failed: ${tileFailures.length}` : "OSM tiles loaded",
    });
  });

  test("Accessibility and Equity pages expose their documented metrics and caveats", async ({ page }) => {
    await page.goto("/accessibility?area=obour_city");
    await expect(page.getByRole("heading", { name: /Accessibility Analysis — Obour City/ })).toBeVisible();
    await expect(page.getByText("5-Min Reachable POIs", { exact: true })).toBeVisible();
    await expect(page.getByText("10-Min Reachable POIs", { exact: true })).toBeVisible();
    await expect(page.getByText("15-Min Reachable POIs", { exact: true })).toBeVisible();
    await expect(page.getByText("4.8 km/h", { exact: true })).toBeVisible();
    await expect(page.getByText(/19 mapped OSM POIs/)).toBeVisible();
    await expect(page.getByRole("link", { name: /View Spatial Layers in City Explorer/ })).toHaveAttribute(
      "href",
      /city-explorer\?area=obour_city/
    );

    await page.goto("/equity?area=nasr_city");
    await expect(page.getByRole("heading", { name: /Spatial Equity Analysis — Nasr City/ })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Zero-Access Population (15m)" })).toBeVisible();
    await expect(page.getByText("Low-Accessibility Population", { exact: true })).toBeVisible();
    await expect(page.getByText("WorldPop 2020", { exact: true })).toBeVisible();
    await expect(page.getByText(/standard_theil_t/)).toBeVisible();
    await expect(page.getByText(/theil_positive_access_only/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "VORONOI UNASSIGNED POPULATION" })).toBeVisible();
  });

  test("Reports shows all areas, pending NUCA, API-consistent metrics, and print action", async ({ page }) => {
    const overview = await getOverview("nasr_city");
    await page.goto("/reports?area=nasr_city");
    await expect(page.getByRole("heading", { name: "Analytical Reports & Cross-Area Comparison" })).toBeVisible();
    await expect(page.getByText("Three-Area Verified Comparison", { exact: true })).toBeVisible();
    await expect(page.getByRole("cell", { name: /Obour City \(NUCA Urban Community\)/ })).toBeVisible();
    await expect(page.getByRole("cell", { name: /Pending Boundary/ })).toBeVisible();
    await expect(page.getByRole("cell", { name: metric(overview.walkability.mean_walkability_score, 2) })).toBeVisible();
    await expect(page.getByText(/Generated \d{4}-\d{2}-\d{2}/)).toBeVisible();

    await page.evaluate(() => {
      window.print = () => document.body.setAttribute("data-print-called", "true");
    });
    await page.getByRole("button", { name: "Print / Save PDF" }).click();
    await expect(page.locator("body")).toHaveAttribute("data-print-called", "true");
  });

  test("Reports comparison preserves representative API metrics for every active area", async ({ page }) => {
    await page.goto("/reports?area=nasr_city");
    await expect(page.getByText("Three-Area Verified Comparison", { exact: true })).toBeVisible();

    for (const areaId of AREAS) {
      const overview = await getOverview(areaId);
      const row = page.locator("tbody tr").filter({ hasText: areaNames[areaId] }).first();
      await expect(row).toBeVisible();
      await expect(row.getByRole("cell", { name: metric(overview.walkability.mean_walkability_score, 2) })).toBeVisible();
      await expect(row.getByRole("cell", { name: metric(overview.accessibility.avg_reachable_pois_cumulative["15m"], 2) })).toBeVisible();
      await expect(row.getByRole("cell", { name: `${metric(overview.equity.zero_access_population_pct, 2)}%` })).toBeVisible();
      await expect(row.getByRole("cell", { name: metric(overview.equity.gini_accessibility_score, 4) })).toBeVisible();
      await expect(row.getByRole("cell", { name: metric(overview.equity.standard_theil_t, 4) })).toBeVisible();
      await expect(row.getByRole("cell", { name: metric(overview.equity.theil_positive_access_only, 4) })).toBeVisible();
    }
  });

  test("primary pages do not overflow at a mobile viewport", async ({ page }) => {
    test.setTimeout(120_000);
    const overflows: string[] = [];
    const widths = [320, 360, 390, 430, 768, 1024, 1440];
    const routes = ["/dashboard", "/city-explorer", "/accessibility", "/equity", "/reports"];
    for (const width of widths) {
      await page.setViewportSize({ width, height: 844 });
      for (const path of routes) {
        await page.goto(`${path}?area=nasr_city`);
        await expect(page.locator("main")).toBeVisible();
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth
        );
        if (overflow > 1) overflows.push(`${path}@${width}px: ${overflow}px`);
      }
    }
    expect(overflows).toEqual([]);
  });

  test("configured favicon is served successfully", async ({ page, request }) => {
    const icon = await request.get("/icon.svg");
    expect(icon.status()).toBe(200);
    await page.goto("/dashboard?area=nasr_city");
    await expect(page.locator('link[rel="icon"]')).toHaveAttribute("href", "/icon.svg");
  });
});
