import { expect, test, type Page } from "@playwright/test";

const API_BASE_URL = process.env.PLAYWRIGHT_API_URL ?? "http://localhost:8000";
const AREAS = ["nasr_city", "heliopolis", "obour_city"] as const;
const areaLabels = {
  nasr_city: "Nasr City, Cairo",
  heliopolis: "Heliopolis, Cairo",
  obour_city: "Obour City, Qalyubia",
} as const;

type Overview = {
  walkability: { mean_walkability_score: number };
  accessibility: { avg_reachable_pois_cumulative: { "15m": number } };
};

async function getOverview(areaId: string): Promise<Overview> {
  const response = await fetch(`${API_BASE_URL}/api/v1/areas/${areaId}/overview`);
  expect(response.ok).toBeTruthy();
  return (await response.json()) as Overview;
}

function wholeNumber(value: number): string {
  return Math.round(value).toLocaleString("en-US");
}

function gradeLabel(score: number): string {
  if (score >= 80) return "Excellent";
  if (score >= 65) return "Good";
  if (score >= 50) return "Fair";
  if (score >= 35) return "Poor";
  return "Very poor";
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

  test("home page shows a friendly hero and pickable cities", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "How walkable is your city?" })).toBeVisible();
    await expect(page.getByText("Nasr City, Cairo")).toBeVisible();
    await expect(page.getByText("Obour City, Qalyubia")).toBeVisible();
    await expect(page.getByRole("link", { name: /See city insights/ }).first()).toHaveAttribute(
      "href",
      /city-insights\?area=/
    );
    await expect(page.locator("body")).not.toContainText(/Phase|WorldPop|ADM2|POI|Gini/);
  });

  test("city insights renders the walkability grade and plain-language access sections", async ({ page }) => {
    const overview = await getOverview("nasr_city");
    const mean = overview.walkability.mean_walkability_score;

    await page.goto("/city-insights?area=nasr_city");
    await expect(page.getByRole("heading", { name: "Nasr City, Cairo" })).toBeVisible();
    await expect(page.getByText("Walkability", { exact: true })).toBeVisible();
    await expect(page.getByText(wholeNumber(mean), { exact: true })).toBeVisible();
    await expect(page.getByText(gradeLabel(mean), { exact: true })).toBeVisible();
    await expect(page.getByText("What you can reach in 15 minutes", { exact: true })).toBeVisible();
    await expect(page.getByText("Who has access", { exact: true })).toBeVisible();
    await expect(page.getByText("Fairness of access", { exact: true })).toBeVisible();
    await expect(page.locator("body")).not.toContainText(/NaN/);
    await expect(page.locator("body")).not.toContainText(/Phase|WorldPop|ADM2|Gini|Theil|Atkinson|Voronoi/);

    await page.locator("#city-select").selectOption("heliopolis");
    await expect(page).toHaveURL(/area=heliopolis/);
    await expect(page.getByRole("heading", { name: "Heliopolis, Cairo" })).toBeVisible();

    await page.goto("/city-insights?area=nasr_city");
    await page.goto("/city-insights?area=heliopolis");
    await page.goBack();
    await expect(page).toHaveURL(/area=nasr_city/);
    await expect(page.getByRole("heading", { name: "Nasr City, Cairo" })).toBeVisible();
  });

  test("city explorer shows the map, friendly layers, and hides areas without walking data", async ({ page }) => {
    const failedRequests: Array<{ url: string; reason: string }> = [];
    page.on("requestfailed", (request) =>
      failedRequests.push({ url: request.url(), reason: request.failure()?.errorText ?? "unknown" })
    );

    await page.goto("/city-explorer?area=nasr_city");
    await expect(page.getByRole("heading", { name: "Explore the map" })).toBeVisible();
    await expect(page.getByText("Nasr City, Cairo")).toBeVisible();
    await expect(page.locator('[aria-label="Interactive city map"]')).toBeVisible();
    await expect(page.getByText("Map layers", { exact: true })).toBeVisible();
    await expect(page.getByText("Everyday services", { exact: true })).toBeVisible();

    // Walkability is on by default; switching layers is available.
    await expect(page.getByLabel("Walkability", { exact: true })).toBeChecked();
    await page.getByLabel("Access to daily needs", { exact: true }).check();
    await expect(page.getByLabel("Access to daily needs", { exact: true })).toBeChecked();

    for (const areaId of AREAS) {
      await page.locator("#city-select").selectOption(areaId);
      await expect(page).toHaveURL(new RegExp(`area=${areaId}`));
      await expect(page.getByText(areaLabels[areaId])).toBeVisible();
    }

    const nucaOption = page.locator('#city-select option[value="obour_city_nuca"]');
    await expect(nucaOption).toHaveCount(0);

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

  test("compare cities shows a side-by-side table with friendly labels", async ({ page }) => {
    const overview = await getOverview("nasr_city");

    await page.goto("/compare-cities?area=nasr_city");
    await expect(page.getByRole("heading", { name: "Compare cities" })).toBeVisible();
    await expect(page.getByRole("columnheader", { name: "City" })).toBeVisible();
    await expect(page.getByRole("columnheader", { name: "Access to daily needs" })).toBeVisible();
    await expect(
      page.getByRole("columnheader", { name: "Average services reachable in 15 minutes" })
    ).toBeVisible();

    const row = page.locator("tbody tr").filter({ hasText: "Nasr City, Cairo" }).first();
    await expect(row).toBeVisible();
    await expect(row.getByText(wholeNumber(overview.walkability.mean_walkability_score), { exact: true })).toBeVisible();
    await expect(
      row.getByText(wholeNumber(overview.accessibility.avg_reachable_pois_cumulative["15m"]), { exact: true })
    ).toBeVisible();
    await expect(page.locator("body")).not.toContainText(/Gini|Theil|Atkinson/);
  });

  test("reports page offers a printable city summary with data credits", async ({ page }) => {
    await page.goto("/reports?area=nasr_city");
    await expect(page.getByRole("heading", { name: "Download city summary" })).toBeVisible();
    await expect(page.getByText("Nasr City, Cairo").first()).toBeVisible();
    await expect(page.getByText("Average services reachable in 15 minutes", { exact: true })).toBeVisible();
    await expect(page.getByText(/OpenStreetMap contributors/)).toBeVisible();

    await page.evaluate(() => {
      window.print = () => document.body.setAttribute("data-print-called", "true");
    });
    await page.getByRole("button", { name: "Print or save as PDF" }).click();
    await expect(page.locator("body")).toHaveAttribute("data-print-called", "true");
  });

  test("about the data explains the source of the information in plain language", async ({ page }) => {
    await page.goto("/about-the-data");
    await expect(page.getByRole("heading", { name: "About the data" })).toBeVisible();
    await expect(page.getByText(/public map data and population estimates/)).toBeVisible();
    await expect(page.getByText(/OpenStreetMap contributors/)).toBeVisible();
    await expect(page.getByText(/WorldPop/)).toBeVisible();
    await expect(page.getByText(/geoBoundaries/)).toBeVisible();
  });

  test("neighborhood types page describes areas in plain words", async ({ page }) => {
    await page.goto("/neighborhood-types?area=nasr_city");
    await expect(page.getByRole("heading", { name: "Neighborhood types" })).toBeVisible();
    await expect(page.locator("body")).not.toContainText(/cluster|silhouette|SHAP|ML|bundle|provenance/i);
  });

  test("primary pages do not overflow at a mobile viewport", async ({ page }) => {
    test.setTimeout(180_000);
    const overflows: string[] = [];
    const widths = [320, 360, 390, 430, 768, 1024, 1440];
    const routes = [
      "/",
      "/city-explorer",
      "/city-insights",
      "/simulator",
      "/compare-cities",
      "/neighborhood-types",
      "/about-the-data",
      "/reports",
    ];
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
    await page.goto("/");
    await expect(page.locator('link[rel="icon"]')).toHaveAttribute("href", "/icon.svg");
  });
});
