import { test, expect, type Page } from "@playwright/test";
async function signIn(
  page: Page,
  email = process.env.ADMIN_EMAIL!,
  password = process.env.ADMIN_PASSWORD!,
) {
  await page.goto("/");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.locator(".profile")).toBeVisible();
}
async function profile(page: Page, title: string) {
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", { name: title, exact: true }).click();
}
test("create a custom role, provision a restricted viewer, persist settings and revoke sessions", async ({
  page,
  browser,
  baseURL,
}) => {
  page.setDefaultTimeout(9000);
  const stamp = Date.now();
  const label = "Boiler Operator " + stamp;
  const email = "boiler-" + stamp + "@example.com";
  const pw = "Demo!" + stamp;
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await signIn(page);
  await page.getByTitle("Roles & Permissions").click();
  await page.getByText("Create role", { exact: true }).click();
  await page.getByLabel("Role name").fill(label);
  for (const k of ["mimics.view", "dashboard.view", "alarms.view"])
    await page.getByLabel(k, { exact: true }).check();
  await page.getByText("Save role", { exact: true }).click();
  await expect(page.getByText("Role saved", { exact: true })).toBeVisible();
  await page.getByTitle("Users", { exact: true }).click();
  await page.getByRole("button", { name: "Create user" }).click();
  await page.getByLabel("Full name").fill("Test engineer");
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Employee ID").fill("BO-" + stamp);
  await page.getByLabel("Initial password").fill(pw);
  await page.getByLabel("Assigned role").selectOption({ label });
  await dialog
    .getByRole("combobox", { name: "Customer", exact: true })
    .selectOption({ label: "Apex Industries" });
  await dialog.getByLabel("Pune Plant 01").check();
  await dialog.getByLabel("Restrict access", { exact: false }).check();
  await dialog.getByLabel("Boiler House & Steam Distribution").check();
  await page.getByRole("button", { name: "Save user" }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByPlaceholder("Name, email or employee ID").fill(email);
  await expect(page.locator(".directory tbody tr")).toHaveCount(1);
  await expect(page.locator(".directory tbody")).toContainText(email);
  const p = await browser.newPage({ baseURL });
  p.setDefaultTimeout(9000);
  p.on("pageerror", (e) => errors.push(e.message));
  try {
    await signIn(p, email, pw);
    await expect(p.locator(".process .scene [data-object]")).toHaveCount(51);
    await expect(p.getByTitle("Mimic Designer")).toHaveCount(0);
    await expect(p.getByTitle("Users", { exact: true })).toHaveCount(0);
    const overview = p.locator(".process .canvas");
    const title = overview.locator('[data-object="tank-title"] text');
    await expect(overview).toHaveCSS("background-color", "rgb(17, 26, 34)");
    await expect(title).toHaveCSS("fill", "rgb(217, 226, 236)");
    await profile(p, "Appearance");
    await p.getByRole("button", { name: "Light Mode" }).click();
    await expect(p.getByRole("button", { name: "Light Mode" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await p.getByLabel("Close", { exact: true }).click();
    await expect(overview).toHaveCSS("background-color", "rgb(248, 250, 252)");
    await expect(title).toHaveCSS("fill", "rgb(23, 32, 51)");
    await profile(p, "Personal Settings");
    await p.getByLabel("Default factory").selectOption("boiler-house");
    await p.getByLabel("Default landing page").selectOption("mimics");
    await p
      .getByLabel("Default mimic screen")
      .selectOption("steam-distribution");
    await p
      .getByRole("combobox", { name: "Clock", exact: true })
      .selectOption("12");
    await p.getByLabel("Table density").selectOption("compact");
    await p.getByText("Save changes", { exact: true }).click();
    await expect(p.getByRole("dialog")).toHaveCount(0);
    const second = await browser.newPage({ baseURL });
    try {
      await signIn(second, email, pw);
      await expect(second.locator(".viewer .scene [data-object]")).toHaveCount(
        51,
      );
      await expect(second.locator("html")).toHaveAttribute(
        "data-theme",
        "light",
      );
      await expect(second.locator("html")).toHaveAttribute(
        "data-density",
        "compact",
      );
      const label = second.locator('.viewer [data-object="tank-title"] text');
      await expect(label).toHaveCSS("fill", "rgb(23, 32, 51)");
      await profile(second, "Appearance");
      await second.getByRole("button", { name: "Dark Mode" }).click();
      await expect(label).toHaveCSS("fill", "rgb(217, 226, 236)");
      await page
        .locator(".directory tbody tr")
        .filter({ hasText: email })
        .getByTitle("History & sessions")
        .click();
      await dialog.getByText("Sessions", { exact: true }).click();
      await expect(dialog.getByText("2 active sessions")).toBeVisible();
      page.once("dialog", (d) => d.accept());
      await dialog.getByText("Revoke all", { exact: true }).click();
      await expect(second.getByLabel("Email address")).toBeVisible({
        timeout: 12000,
      });
      await expect(p.getByLabel("Email address")).toBeVisible();
    } finally {
      await second.close();
    }
    await page.getByLabel("Close", { exact: true }).click();
    page.once("dialog", (d) => d.accept());
    await page
      .locator(".directory tbody tr")
      .filter({ hasText: email })
      .getByTitle("Archive Test engineer")
      .click();
    await expect(page.locator(".directory tbody")).toContainText("Archived");
    expect(errors).toEqual([]);
  } finally {
    await p.close();
  }
});
