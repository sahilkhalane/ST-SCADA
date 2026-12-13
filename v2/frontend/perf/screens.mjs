import { chromium } from "playwright";
const browser = await chromium.launch({
  executablePath: process.env.CHROME || "/usr/bin/chromium",
});
const p = await browser.newPage({ viewport: { width: 1440, height: 900 } });
p.on("pageerror", (e) => console.log("error", e.message));
p.on("console", (m) => {
  if (m.type() === "error") console.log(m.text().slice(0, 200));
});
p.on("response", (r) => {
  if (r.status() >= 400) console.log(r.status(), r.url().slice(0, 100));
});
const url = process.env.BASE_URL || "http://127.0.0.1:3000";
try {
  await p.goto(url);
  await p.getByLabel("Email address").fill(process.env.ADMIN_EMAIL);
  await p.getByLabel("Password").fill(process.env.ADMIN_PASSWORD);
  await p.getByText("Sign in", { exact: true }).click();
  await p.waitForSelector(".process svg", { timeout: 15000 });
  const capture = async (name) => {
    await p.waitForTimeout(1250);
    await p.screenshot({ path: "../docs/screenshots/" + name + ".png" });
  };
  await capture("overview");
  for (const [width, height] of [
    [1366, 768],
    [1920, 1080],
    [2560, 1440],
    [3840, 2160],
    [768, 1024],
    [390, 844],
  ]) {
    await p.setViewportSize({ width, height });
    console.log(
      width,
      await p.evaluate(() => [
        document.body.scrollWidth,
        document.querySelector("main").scrollWidth,
        document.querySelector("main").clientWidth,
      ]),
    );
    if ([390, 1366, 1920].includes(width)) await capture("overview-" + width);
  }
  await p.setViewportSize({ width: 1540, height: 930 });
  for (const [route, name] of [
    ["mimics/edit/steam-distribution", "designer"],
    ["mimics/view/steam-distribution", "runtime"],
    ["alarms", "alarms"],
    ["trends", "trends"],
    ["reports", "reports"],
    ["ingestion", "ingestion"],
  ]) {
    await p.goto(url + "/" + route);
    await p.waitForSelector("main");
    if (name === "reports") await p.getByText("Generate report").click();
    if (name === "designer") await p.waitForSelector(".stage");
    if (name === "trends") await p.waitForSelector("canvas");
    await capture(name);
  }
} finally {
  await browser.close();
}
