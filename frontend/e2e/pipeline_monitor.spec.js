import { expect, test } from "@playwright/test";
import { login } from "./helpers.js";

test("pipeline monitoring page shows the golden run with plain-language steps", async ({ page }) => {
  await login(page);
  await expect(page.getByRole("heading", { name: "خط پردازش داده" })).toBeVisible();

  // The golden reference pipeline run should be listed.
  await expect(page.getByText("خط پردازش مرجع").first()).toBeVisible({ timeout: 10000 });
  await expect(page.getByText("موفق").first()).toBeVisible();

  // Step narration is Persian/plain-language by default.
  await expect(page.getByText("بارگذاری و پاک‌سازی مشتریان")).toBeVisible();

  // Technical detail is hidden until the toggle is checked.
  const technicalToggle = page.getByText("نمایش جزئیات فنی");
  await expect(technicalToggle).toBeVisible();
  await technicalToggle.click();
  await expect(page.locator("pre").first()).toBeVisible();
});
