import { test, expect } from "@playwright/test";

test.use({ viewport: { width: 1440, height: 900 } });

const thumbTop = (page, i) =>
  page
    .locator(".images-thumb")
    .nth(i)
    .evaluate((el) => el.getBoundingClientRect().top);

test("open image panel scrolls with the page and never jumps it", async ({
  page,
  isMobile,
}) => {
  test.skip(isMobile, "Phones use a full-screen panel.");
  await page.goto("/images", { waitUntil: "networkidle" });
  await page.mouse.move(400, 500);
  await page.mouse.wheel(0, 600);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(600);

  const index = await page.evaluate(() =>
    [...document.querySelectorAll(".images-thumb")].findIndex((el) => {
      const r = el.getBoundingClientRect();
      return r.top > 200 && r.bottom < 800;
    })
  );
  const before = await thumbTop(page, index);
  await page.locator(".images-thumb").nth(index).click();

  const panel = page.locator(".images-panel");
  await expect(panel).toBeVisible();
  await expect(page).toHaveURL(/\?img=/);
  expect(Math.abs((await thumbTop(page, index)) - before)).toBeLessThan(3);
  await expect(page.locator(".images-panel-actions")).toBeInViewport();

  /* No inner scroller: the wheel over the panel moves the page. */
  expect(
    await panel.evaluate((el) => el.scrollHeight - el.clientHeight)
  ).toBeLessThanOrEqual(1);
  const y = await page.evaluate(() => window.scrollY);
  await page.mouse.move(1200, 400);
  await page.mouse.wheel(0, -100);
  await expect
    .poll(() => page.evaluate(() => window.scrollY))
    .toBeLessThan(y);

  await page.getByRole("button", { name: "Close", exact: true }).click();
  await expect(page).not.toHaveURL(/\?img=/);
  await expect(panel).toHaveCount(0);
});
