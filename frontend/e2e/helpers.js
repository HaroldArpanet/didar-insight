export async function login(page, username = "ref_admin", password = "DidarDemo2026!") {
  await page.goto("/login");
  await page.locator("input").first().fill(username);
  await page.locator('input[type="password"]').fill(password);
  await page.getByRole("button", { name: "ورود" }).click();
  await page.waitForURL("/");
}
