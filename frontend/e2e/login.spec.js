import { expect, test } from "@playwright/test";

test("org admin can log in and lands on the pipeline monitor page", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByText("دیدار اینسایت")).toBeVisible();

  await page.fill('input[type="text"], input:not([type])', "");
  const usernameInput = page.locator("input").first();
  const passwordInput = page.locator('input[type="password"]');
  await usernameInput.fill("ref_admin");
  await passwordInput.fill("DidarDemo2026!");
  await page.getByRole("button", { name: "ورود" }).click();

  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { name: "خط پردازش داده" })).toBeVisible({ timeout: 10000 });
});

test("wrong password shows a Persian error, does not navigate", async ({ page }) => {
  await page.goto("/login");
  await page.locator("input").first().fill("ref_admin");
  await page.locator('input[type="password"]').fill("wrong-password");
  await page.getByRole("button", { name: "ورود" }).click();

  await expect(page.getByText("نام کاربری یا رمز عبور نادرست است.")).toBeVisible();
  await expect(page).toHaveURL(/login/);
});
