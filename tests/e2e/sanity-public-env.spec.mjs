import { test, expect } from "@playwright/test";

const LOAD_FAILURE = /this page couldn['’]t load/i;
const vercelShare = process.env.PLAYWRIGHT_VERCEL_SHARE?.trim();
const isRemoteBase = !/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?\/?$/.test(
  process.env.PLAYWRIGHT_BASE_URL?.trim() || "http://127.0.0.1:3000",
);

function urlWithShare(path) {
  if (!vercelShare) return path;
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}_vercel_share=${encodeURIComponent(vercelShare)}`;
}

const gotoWaitUntil = isRemoteBase ? "domcontentloaded" : "networkidle";

function trackPageFailures(page) {
  const pageErrors = [];
  page.on("pageerror", (err) => {
    pageErrors.push(String(err));
  });
  return { pageErrors };
}

async function assertPageHealthy(page, path) {
  const { pageErrors } = trackPageFailures(page);
  await page.goto(urlWithShare(path), {
    waitUntil: gotoWaitUntil,
    timeout: isRemoteBase ? 90_000 : 30_000,
  });
  await expect(page.getByText(LOAD_FAILURE)).toHaveCount(0);
  expect(
    pageErrors,
    `pageerror on ${path}: ${pageErrors.join("; ")}`,
  ).toEqual([]);
}

test.describe("sanity NEXT_PUBLIC_* inlined for client bundles", () => {
  test.describe.configure({ timeout: isRemoteBase ? 120_000 : 60_000 });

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
    await page.goto(urlWithShare("/lyrics"), {
      waitUntil: gotoWaitUntil,
      timeout: isRemoteBase ? 90_000 : 30_000,
    });
    expect(pageErrors).toEqual([]);

    const lyricLink = page.locator('a[href^="/lyrics/"]').first();
    await expect(lyricLink).toBeVisible({ timeout: 60_000 });
    const href = await lyricLink.getAttribute("href");
    expect(href).toMatch(/^\/lyrics\/.+/);
    pageErrors.length = 0;

    await page.goto(urlWithShare(href), {
      waitUntil: gotoWaitUntil,
      timeout: isRemoteBase ? 90_000 : 30_000,
    });
    await expect(page.getByText(LOAD_FAILURE)).toHaveCount(0);
    expect(pageErrors, `pageerror on ${href}`).toEqual([]);
  });
});