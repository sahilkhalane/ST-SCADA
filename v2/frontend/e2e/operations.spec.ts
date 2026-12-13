import { test, expect } from "@playwright/test";
test("operations dashboard, policy, authenticated sessions and scoped audit", async ({
  page,
}) => {
  const failures: string[] = [];
  page.on("pageerror", (e) => failures.push(e.message));
  page.on("response", (r) => {
    if (r.status() >= 500) failures.push(r.url().split("?")[0]);
  });
  await page.goto("/");
  await page.getByLabel("Email address").fill(process.env.ADMIN_EMAIL!);
  await page.getByLabel("Password").fill(process.env.ADMIN_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByTitle("System Settings").click();
  await expect(page.getByLabel("Default timezone")).toBeVisible();
  const timeout = page.getByLabel("Gateway timeout");
  await timeout.fill((await timeout.inputValue()) === "75" ? "60" : "75");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(
    page.getByText("System settings saved", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "System information" }).click();
  await expect(
    page.getByText("Acquisition worker", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Personal", exact: true }).click();
  await page.getByRole("button", { name: "Security", exact: true }).click();
  await expect(page.getByText(/Authenticator app/)).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByTitle("Gateway Ingestion").click();
  await expect(page.getByText("Mapping errors", { exact: true })).toBeVisible();
  await page.getByTitle("Audit Logs").click();
  await page
    .getByPlaceholder("User, action, customer or resource")
    .fill("update settings");
  await expect(page.locator("tbody").first()).toContainText("update settings");
  await expect(page.getByText("Export CSV")).toBeVisible();
  expect(failures).toEqual([]);
});
