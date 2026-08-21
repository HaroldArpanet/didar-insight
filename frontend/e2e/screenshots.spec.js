import { test } from "@playwright/test";
import { login } from "./helpers.js";

// Not an assertion suite — captures reference screenshots into docs/screenshots
// for the demo materials, per section 10 of the master spec.
test("capture key screens", async ({ page }) => {
  await login(page);
  await page.waitForTimeout(500);
  await page.screenshot({ path: "../docs/screenshots/01-pipeline-monitor.png", fullPage: true });

  await page.getByText("موتور تصمیم").click();
  await page.waitForTimeout(500);
  await page.screenshot({ path: "../docs/screenshots/02-rule-engine-flow.png", fullPage: true });

  await page.getByText("نتایج و داشبورد").click();
  await page.waitForTimeout(800);
  await page.screenshot({ path: "../docs/screenshots/03-results-browser.png", fullPage: true });

  await page.getByPlaceholder("جستجوی مشتری با شناسه...").fill("CUST-00");
  await page.waitForTimeout(800);
  await page.screenshot({ path: "../docs/screenshots/04-results-search.png", fullPage: true });

  await page.locator("tbody tr").first().click();
  await page.waitForTimeout(500);
  await page.screenshot({ path: "../docs/screenshots/05-decision-trace.png", fullPage: true });
  await page.getByText("✕").click();

  await page.getByText("اتصالات").click();
  await page.waitForTimeout(300);
  await page.screenshot({ path: "../docs/screenshots/06-integrations-stub.png", fullPage: true });

  await page.locator('button[title="دستیار هوشمند"]').click();
  await page.getByPlaceholder("سوال خود را بپرسید...").fill("چند مشتری در دسته PROTECT هستند؟");
  await page.getByPlaceholder("سوال خود را بپرسید...").press("Enter");
  await page.waitForTimeout(6000);
  await page.screenshot({ path: "../docs/screenshots/07-assistant-chat.png", fullPage: true });
});
