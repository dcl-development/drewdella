import { test, expect } from "@playwright/test";

const LOAD_FAILURE = /this page couldn['’]t load/i;

function trackPageFailures(page) {
  const pageErrors = [];
  page.on("pageerror", (err) => {
    pageErrors.push(String(err));
  });
  return { pageErrors };
}

async function assertPageHealthy(page, path) {
  const { pageErrors } = trackPageFailures(page);
  await page.goto(path, { waitUntil: "networkidle" });
  await expect(page.getByText(LOAD_FAILURE)).toHaveCount(0);
  expect(
    pageErrors,
    `pageerror on ${path}: ${pageErrors.join("; ")}`,
  ).toEqual([]);
}

test.describe("sanity NEXT_PUBLIC_* inlined for client bundles", () => {
  test.beforeEach(({ browserName }) => {
    test.skip(browserName !== "chromium", "chromium-only regression guard");
  });

  test("home, images, blog load without client env errors", async ({ page }) => {
    await assertPageHealthy(page, "/");
    await assertPageHealthy(page, "/images");
    await assertPageHealthy(page, "/blog");
  });

  test("a lyrics detail page loads without client env errors", async ({
    page,
  }) => {
    const { pageErrors } = trackPageFailures(page);
    await page.goto("/lyrics", { waitUntil: "networkidle" });
    expect(pageErrors).toEqual([]);

    const lyricLink = page.locator('a[href^="/lyrics/"]').first();
    await expect(lyricLink).toBeVisible({ timeout: 60_000 });
    const href = await lyricLink.getAttribute("href");
    expect(href).toMatch(/^\/lyrics\/.+/);
    pageErrors.length = 0;

    await page.goto(href, { waitUntil: "networkidle" });
    await expect(page.getByText(LOAD_FAILURE)).toHaveCount(0);
    expect(pageErrors, `pageerror on ${href}`).toEqual([]);
  });
});