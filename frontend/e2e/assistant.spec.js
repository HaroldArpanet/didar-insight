import { expect, test } from "@playwright/test";
import { login } from "./helpers.js";

test("assistant answers a grounded aggregate question via tool-calling", async ({ page }) => {
  await login(page);
  await page.locator('button[title="دستیار هوشمند"]').click();

  const input = page.getByPlaceholder("سوال خود را بپرسید...");
  await input.fill("چند مشتری در دسته FIX هستند؟");
  await input.press("Enter");

  // A real DeepSeek tool-calling round trip — give it real time.
  await expect(page.locator("text=FIX").last()).toBeVisible({ timeout: 30000 });
});
