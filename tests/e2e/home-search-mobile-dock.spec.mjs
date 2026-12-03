import { test, expect, devices } from "@playwright/test";

test.use({ ...devices["Pixel 5"] });

test.describe("home search mobile dock", () => {
  test("search shell moves to top when focused", async ({ page }) => {
    await page.goto("/home", { waitUntil: "domcontentloaded" });

    const shell = page.locator(".searchbar-container--home .searchbar-shell");
    const input = page.locator(".searchbar-container--home .searchbar-input");

    await expect(shell).toBeVisible();

    const beforeTop = await shell.evaluate((el) => el.getBoundingClientRect().top);
    expect(beforeTop).toBeGreaterThan(80);

    await input.click();
    await expect(page.locator("body")).toHaveClass(/search-home-docked/);
    await expect(page.locator(".searchbar-container--home-docked")).toBeVisible();

    const afterTop = await shell.evaluate((el) => el.getBoundingClientRect().top);
    expect(afterTop).toBeLessThan(48);
    expect(beforeTop - afterTop).toBeGreaterThan(40);

    await page.keyboard.press("Escape");
    await expect(page.locator("body")).not.toHaveClass(/search-home-docked/);

    const restoredTop = await shell.evaluate((el) => el.getBoundingClientRect().top);
    expect(restoredTop).toBeGreaterThan(80);
  });
});