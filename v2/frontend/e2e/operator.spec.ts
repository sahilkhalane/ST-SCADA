import { test, expect, type Page } from "@playwright/test";
async function login(p: Page) {
  await p.goto("/");
  await p.getByLabel("Email address").fill(process.env.ADMIN_EMAIL!);
  await p.getByLabel("Password").fill(process.env.ADMIN_PASSWORD!);
  await p.getByText("Sign in", { exact: true }).click();
  await expect(p.locator(".connection")).toHaveText("Connected", {
    timeout: 15000,
  });
}
test("monitor, trends, report, reconnect and sign out", async ({
  page: p,
  context,
}) => {
  const errors: string[] = [];
  p.on("pageerror", (e) => errors.push(e.message));
  let sockets = 0;
  p.on("websocket", (w) => {
    if (w.url().includes("/api/ws")) sockets++;
  });
  await login(p);
  await expect(p.locator(".process .scene [data-object]")).toHaveCount(51);
  await expect(p.locator('[data-object="pumppump-a"] .turn')).toHaveCount(1);
  await p.locator(".metric").first().click();
  await p.getByText("Open trends").click();
  await expect(p.locator("canvas").first()).toBeVisible({ timeout: 15000 });
  await expect(p.locator("tbody")).toContainText("Steam pressure");
  await p.getByTitle("Reports").click();
  await p.getByText("Generate report").click();
  await expect(p.getByText("XLSX")).toBeVisible();
  await p.getByTitle("Overview", { exact: true }).click();
  await expect(p.locator(".process")).toBeVisible();
  const before = sockets;
  await context.setOffline(true);
  await expect(p.locator(".connection")).toHaveText("Disconnected", {
    timeout: 13000,
  });
  await expect(p.locator('[data-object="pumppump-a"] .turn')).toHaveCount(0);
  await context.setOffline(false);
  await expect(p.locator(".connection")).toHaveText("Connected", {
    timeout: 18000,
  });
  expect(sockets).toBeGreaterThan(before);
  await p.locator(".profile").click();
  await p.getByText("Sign out").click();
  await expect(p.getByLabel("Email address")).toBeVisible();
  expect(errors).toEqual([]);
});
test("draft, bind, connected objects, publish, runtime, reopen and restore", async ({
  page: p,
}) => {
  await login(p);
  await p.getByTitle("Mimic Designer", { exact: true }).click();
  await p.getByText("Create mimic", { exact: true }).click();
  const name = "E2E " + Date.now();
  await p.getByLabel("Screen name").fill(name);
  await p.getByText("Create & edit").click();
  await p.waitForSelector(".editor");
  const id = p.url().split("/").at(-1)!;
  const object = p.locator(".stage [data-object]");
  try {
    await p.getByRole("button", { name: "Vertical tank", exact: true }).click();
    await p.getByLabel("Tag binding").selectOption("feed-level");
    await p.getByLabel("X", { exact: true }).fill("150");
    await p.getByRole("button", { name: "Water pump", exact: true }).click();
    await p.getByLabel("Tag binding").selectOption("pump-a");
    await p.getByTitle("Connect", { exact: true }).click();
    await object.first().click();
    await object.last().click();
    await expect(object).toHaveCount(3);
    await p.getByTitle("Undo").click();
    await expect(object).toHaveCount(2);
    await p.getByTitle("Redo").click();
    await expect(object).toHaveCount(3);
    await p.getByRole("button", { name: "Publish", exact: true }).click();
    await expect(p.getByText("Screen published")).toBeVisible();
    await p.getByText("Runtime", { exact: true }).click();
    await expect(p.locator(".viewer .scene [data-object]")).toHaveCount(3);
    await p.getByText("Designer", { exact: true }).click();
    await expect(object).toHaveCount(3);
    await p.getByTitle("Version history").click();
    await p.getByText("Restore draft").last().click();
    await expect(object).toHaveCount(0);
  } finally {
    await p.request.delete("/api/mimics/" + id);
  }
});
test("onboard a factory, configure mapping, receive gateway data and acknowledge", async ({
  page: p,
}) => {
  await login(p);
  const name = "Test plant " + Date.now();
  await p.getByTitle("Customers & Sites").click();
  await p.getByRole("button", { name: "Add site" }).click();
  await p.getByLabel("Name", { exact: true }).fill(name);
  await p.getByLabel("Customer", { exact: true }).fill("Apex Industries");
  const created = p.waitForResponse(
    (r) => r.url().endsWith("/api/sites") && r.request().method() === "POST",
  );
  await p.getByRole("button", { name: "Save site" }).click();
  const id = (await (await created).json()).id;
  expect(id).toBeTruthy();
  try {
    await p.getByLabel("Factory", { exact: true }).selectOption(id);
    await p.getByTitle("Devices", { exact: true }).click();
    await p.getByRole("button", { name: "Add device" }).click();
    await p.getByLabel("Name", { exact: true }).fill("Test meter");
    await p.getByLabel("External DeviceID").fill("100");
    await p.getByText("Save device", { exact: true }).click();
    await expect(p.locator("tbody")).toContainText("Test meter");
    await p.getByTitle("Tags", { exact: true }).click();
    await p.getByRole("button", { name: "Add tag" }).click();
    await p.getByLabel("Name", { exact: true }).fill("Test pressure");
    await p.getByLabel("Parameter (P1…Pn)").fill("P1");
    await p.getByLabel("Critical high").fill("20");
    await p.getByLabel("Scale", { exact: true }).fill("2");
    await p.getByLabel("Offset", { exact: true }).fill("1");
    await p.getByText("Save tag", { exact: true }).click();
    await expect(p.locator("tbody")).toContainText("Test pressure");
    const token = await p.request.post("/api/ingest/keys/rotate?site_id=" + id);
    const key = (await token.json()).key;
    await p.getByTitle("Overview", { exact: true }).click();
    await p.getByText("Table", { exact: true }).click();
    async function send(value: number) {
      const result = await p.request.post("/api/log", {
        headers: { "X-API-Key": key },
        data: { DeviceID: "100", P1: value },
      });
      expect((await result.json()).accepted).toBe(1);
    }
    await send(12);
    await expect(p.locator(".tagline.click")).toContainText("25.00");
    await p.getByTitle("Alarms", { exact: true }).click();
    await p.getByText("Acknowledge", { exact: true }).click();
    await p.getByLabel("Operator note").fill("Training");
    await p.getByText("Confirm acknowledgement").click();
    await expect(p.locator("tbody")).toContainText("Training");
    await expect(p.locator("tbody")).toContainText("Active");
    await send(1);
    await p.getByText("Cleared", { exact: true }).first().click();
    await expect(p.locator("tbody")).toContainText("Training");
    await p.reload();
    await expect(p.getByLabel("Factory", { exact: true })).toHaveValue(id);
  } finally {
    await p.request.delete("/api/sites/" + id);
  }
});
