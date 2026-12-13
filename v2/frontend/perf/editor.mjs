import { chromium } from "playwright";
import fs from "node:fs";
const browser = await chromium.launch({
  executablePath: process.env.CHROME || "/usr/bin/chromium",
});
const p = await browser.newPage({
  baseURL: process.env.BASE_URL || "http://127.0.0.1:3000",
  viewport: { width: 1920, height: 1080 },
});
let id;
try {
  const res = await p.request.post("/api/auth/login", {
    data: {
      email: process.env.ADMIN_EMAIL,
      password: process.env.ADMIN_PASSWORD,
    },
  });
  if (!res.ok()) throw Error(await res.text());
  const widgets = Array.from({ length: 150 }, (_, i) => ({
    id: "object-" + i,
    kind: "value",
    x: (i % 15) * 100,
    y: Math.floor(i / 15) * 68,
    w: 95,
    h: 52,
    tag_id: "feed-level",
  }));
  const created = await p.request.post("/api/mimics", {
    data: {
      site_id: "boiler-house",
      name: "Temporary 150 object editor measurement",
      widgets,
      bg_width: 1500,
      bg_height: 680,
    },
  });
  if (!created.ok()) throw Error(await created.text());
  id = (await created.json()).id;
  await p.goto("/mimics/edit/" + id);
  const selector = '.stage [data-object="object-67"]';
  await p.locator(selector).click();
  await p.waitForSelector(".properties fieldset");
  const result = await p.evaluate(async (selector) => {
    const target = document.querySelector(selector),
      values = [];
    let start;
    window.addEventListener("keydown", () => (start = performance.now()), true);
    for (let i = 0; i < 100; i++) {
      await new Promise((resolve, reject) => {
        const observer = new MutationObserver(() => {
          observer.disconnect();
          requestAnimationFrame(() =>
            requestAnimationFrame(() => {
              values.push(performance.now() - start);
              resolve();
            }),
          );
        });
        observer.observe(target, {
          attributes: true,
          attributeFilter: ["transform"],
        });
        window.dispatchEvent(
          new KeyboardEvent("keydown", {
            key: i % 2 ? "ArrowLeft" : "ArrowRight",
            bubbles: true,
          }),
        );
        setTimeout(() => reject(Error("No transform")), 2500);
      });
    }
    return values.sort((a, b) => a - b);
  }, selector);
  const report = {
    samples: result.length,
    median: result[49],
    p95: result[94],
    max: result.at(-1),
  };
  console.log(report);
  fs.writeFileSync(
    process.env.RESULTS || "../benchmarks/editor.json",
    JSON.stringify(report, null, 2),
  );
} finally {
  if (id) await p.request.delete("/api/mimics/" + id);
  await browser.close();
}
