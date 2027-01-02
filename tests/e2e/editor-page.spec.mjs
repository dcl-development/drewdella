import { test, expect } from "@playwright/test";

test("editor page loads without client errors", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));

  const res = await page.goto("/editor");
  expect(res.ok()).toBeTruthy();
  await expect(page.getByRole("heading", { name: /music video editor/i })).toBeVisible();
  expect(errors).toEqual([]);
});