import { expect, test } from "@playwright/test";
import { login } from "./helpers.js";

test("results browser: search a real customer, open decision trace, run AI analysis", async ({ page }) => {
  await login(page);
  await page.getByText("نتایج و داشبورد").click();
  await expect(page.getByText("آخرین دسته‌بندی هر مشتری")).toBeVisible();

  const search = page.getByPlaceholder("جستجوی مشتری با شناسه...");
  await search.fill("C_683666");
  await expect(page.getByText("C_683666")).toBeVisible({ timeout: 10000 });

  await page.getByText("C_683666").first().click();
  await expect(page.getByText("اقدام پیشنهادی:")).toBeVisible();
  await expect(page.getByText("روند استدلال")).toBeVisible();
  await page.getByText("✕").click();

  await page.getByRole("button", { name: "تحلیل داشبورد با هوش مصنوعی" }).click();
  await expect(page.getByText("مشاهده تحلیل هوش مصنوعی")).toBeVisible({ timeout: 30000 });
});

test("rule engine flow page shows the golden decision graph", async ({ page }) => {
  await login(page);
  await page.getByText("موتور تصمیم").click();
  await expect(page.getByText("دسته‌بندی GROW/PROTECT/FIX/REDUCE")).toBeVisible({ timeout: 10000 });
  await expect(page.getByText("توضیح تصمیم (LLM)")).toBeVisible();
});

test("integrations page shows NexaCall and RayanaCRM as coming soon", async ({ page }) => {
  await login(page);
  await page.getByText("اتصالات").click();
  await expect(page.getByText("نکسا‌کال", { exact: true })).toBeVisible();
  await expect(page.getByText("رایانا‌سی‌آرام", { exact: true })).toBeVisible();
  await expect(page.getByText("به‌زودی").first()).toBeVisible();
});
