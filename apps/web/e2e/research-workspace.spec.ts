import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";

const releasePath = process.env.ATLAS_E2E_RELEASE_PATH;
if (!releasePath) throw new Error("ATLAS_E2E_RELEASE_PATH must point to a generated atlas release");
const visualDirectory = process.env.ATLAS_E2E_ARTIFACT_DIR ?? "test-results/visual";
const release = JSON.parse(readFileSync(releasePath, "utf8")) as {
  release_id: string;
  synthetic: boolean;
  [key: string]: unknown;
};
const digest = JSON.parse(readFileSync(`${releasePath}.manifest.json`, "utf8")).sha256 as string;

async function mockPublishedRelease(page: Page) {
  await page.route(/\/api\/releases\/current$/, (route) => route.fulfill({
    json: { release_id: release.release_id, sha256: digest },
  }));
  await page.route(/\/api\/releases\/[^/]+\/[a-f0-9]{64}\/atlas\.json$/, (route) => route.fulfill({ json: release }));
}

test("generated release renders, can be saved, restored, and exported", async ({ page }) => {
  await mockPublishedRelease(page);
  await page.goto("/");

  await page.getByLabel("Select atlas release").selectOption("published");
  await expect(page.locator(".overline")).toContainText("browser-e2e");
  await page.getByRole("navigation", { name: "Workspace views" }).getByRole("button", { name: "Topic trends" }).click();
  await page.getByLabel("Search topics").fill("Alpha");
  await expect(page.locator(".meta-stat").first()).toContainText("1");

  await page.locator("details.collection-menu > summary").click();
  await page.getByLabel("New collection").fill("Release review");
  await page.getByRole("button", { name: "Create", exact: true }).click();
  await page.getByRole("button", { name: "Save current view" }).click();
  await expect(page.getByText("View saved on this device.")).toBeVisible();

  await page.getByRole("navigation", { name: "Workspace views" }).getByRole("button", { name: "Field mix" }).click();
  await page.getByRole("button", { name: "Open", exact: true }).click();
  await expect(page.getByRole("navigation", { name: "Workspace views" }).getByRole("button", { name: "Topic trends" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByLabel("Search topics")).toHaveValue("Alpha");

  await page.locator("details.export-menu > summary").click();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Dataset JSON" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("browser-e2e-dataset.json");
  await expect(page.getByRole("status").filter({ hasText: "Dataset JSON downloaded" })).toBeVisible();
});

test("research views render across themes and fit a narrow viewport", async ({ page }) => {
  await mockPublishedRelease(page);
  await page.route("**/api/openalex/works**", (route) => route.fulfill({
    json: { meta: { count: 1 }, results: [{
      id: "https://openalex.org/W1", doi: null, title: "Browser test work", publication_year: 2022,
      cited_by_count: 0, authorships: [], primary_topic: { display_name: "Alpha" },
    }] },
  }));
  await page.addInitScript(() => window.localStorage.setItem("research-pulse-theme", "dark"));
  await page.goto("/");
  await page.getByLabel("Select atlas release").selectOption("published");
  await expect(page.locator(".shell")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  const nav = page.getByRole("navigation", { name: "Workspace views" });
  const views = ["Atlas map", "Topic trends", "Field mix", "Growth signals", "Topic browser", "Concept migration", "Citation intelligence", "Live OpenAlex"];
  await mkdir(visualDirectory, { recursive: true });

  for (const theme of ["dark", "light"] as const) {
    if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    for (const [index, view] of views.entries()) {
      await nav.getByRole("button", { name: view, exact: true }).click();
      await expect(nav.getByRole("button", { name: view, exact: true })).toHaveAttribute("aria-pressed", "true");
      if (view === "Live OpenAlex") await expect(page.getByText("Browser test work")).toBeVisible();
      else if (view === "Concept migration") {
        await expect(page.getByRole("heading", { name: "Concept migration" })).toBeVisible();
        await page.getByRole("button", { name: /quantum sensing/ }).click();
        await expect(page.getByRole("heading", { name: /quantum sensing/i })).toBeVisible();
      }
      else if (view === "Citation intelligence") {
        await expect(page.getByRole("heading", { name: "Attention gap by topic and year" })).toBeVisible();
        await page.getByLabel("Select a work").selectOption({ label: "Alpha one" });
        await expect(page.locator(".citation-neighborhood li").filter({ hasText: "Beta one" })).toBeVisible();
      }
      else await expect(page.locator(".map-stage")).toBeVisible();
      const image = await page.screenshot({
        path: resolve(visualDirectory, `${theme}-${String(index + 1).padStart(2, "0")}.png`),
        fullPage: true,
        animations: "disabled",
      });
      expect(image.byteLength).toBeGreaterThan(10_000);
    }
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await nav.getByRole("button", { name: "Concept migration", exact: true }).click();
  const widths = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    content: document.documentElement.scrollWidth,
  }));
  const overflowingElements = await page.locator("body *").evaluateAll((elements) => elements
    .map((element) => {
      const rect = element.getBoundingClientRect();
      return { tag: element.tagName, className: typeof element.className === "string" ? element.className : "", right: Math.round(rect.right), width: Math.round(rect.width), clientWidth: element.clientWidth, scrollWidth: element.scrollWidth };
    })
    .filter((element) => element.right > window.innerWidth + 1 || element.scrollWidth > element.clientWidth + 1)
    .slice(0, 12));
  expect(widths.content, `Overflowing elements: ${JSON.stringify(overflowingElements)}`).toBeLessThanOrEqual(widths.viewport);
  const mobile = await page.screenshot({ path: resolve(visualDirectory, "mobile-concept-migration.png"), fullPage: true, animations: "disabled" });
  expect(mobile.byteLength).toBeGreaterThan(5_000);
});
