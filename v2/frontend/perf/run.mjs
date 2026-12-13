import { chromium } from "playwright";
import { build } from "vite";
import fs from "node:fs";
const host = "http://127.0.0.1:8102";
const result = await build({
  configFile: false,
  esbuild: { jsx: "automatic" },
  logLevel: "error",
  build: {
    write: false,
    lib: { entry: "perf/viewer.tsx", formats: ["iife"], name: "Perf" },
  },
  define: { "process.env.NODE_ENV": '"production"' },
});
const script = result[0].output[0].code;
const browser = await chromium.launch({
  executablePath: process.env.CHROME || "/usr/bin/chromium",
  args: [
    "--disable-background-timer-throttling",
    "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
    "--enable-precise-memory-info",
  ],
});
try {
  const session = await browser.newContext({
    viewport: { width: 1560, height: 960 },
  });
  const login = await session.request.post(host + "/api/auth/login", {
    data: { email: "test@example.com", password: process.env.ADMIN_PASSWORD },
  });
  if (!login.ok()) throw Error(await login.text());
  const pages = await Promise.all(
    Array.from({ length: 10 }, async () => {
      const context = process.env.SEPARATE
        ? await browser.newContext({
            storageState: await session.storageState(),
            viewport: { width: 1560, height: 960 },
          })
        : session;
      const p = await context.newPage();
      p.on("pageerror", (e) => console.error(e));
      await p.goto(host + "/api/health");
      await p.evaluate(() => {
        document.body.innerHTML = "<main></main>";
      });
      await p.addScriptTag({ content: script });
      await p.waitForFunction(() => window.perf?.status === "ready");
      return p;
    }),
  );
  async function trends() {
    const started = Date.now();
    const counts = await Promise.all(
      Array.from({ length: 8 }, async (_, i) => {
        const res = await session.request.get(
          host + "/api/tags/tag" + i + "/history?minutes=1440&points=650",
        );
        if (!res.ok()) throw Error("Trend HTTP " + res.status());
        const data = await res.json();
        await res.dispose();
        if (!data.readings.length) throw Error("Empty trend");
        return data.stats.total;
      }),
    );
    return { trendMs: Date.now() - started, minPoints: Math.min(...counts) };
  }
  await trends();
  const start = Date.now();
  console.log("ready", new Date().toISOString());
  const history = [];
  for (let i = 0; i <= Number(process.env.MINUTES || 15); i++) {
    await new Promise((r) =>
      setTimeout(r, Math.max(0, start + 60000 * i - Date.now())),
    );
    const trend = await trends();
    const sample = await Promise.all(
      pages.map((p) =>
        p.evaluate(() => ({
          ...window.perf,
          heap: performance.memory.usedJSHeapSize,
          objects: document.querySelectorAll("rect").length,
        })),
      ),
    );
    const times = sample.flatMap((x) => x.times).sort((a, b) => a - b);
    const commits = sample.flatMap((x) => x.commits).sort((a, b) => a - b);
    const row = {
      ...trend,
      start: new Date(start).toISOString(),
      commitP95: commits[Math.floor(commits.length * 0.95)],
      seconds: (Date.now() - start) / 1000,
      frames: times.length,
      p95: times[Math.floor(times.length * 0.95)],
      gaps: sample.reduce((a, x) => a + x.gaps, 0),
      objects: sample.reduce((a, x) => a + x.objects, 0),
      active: sample.filter((x) => x.status === "ready").length,
      heap: Math.round(sample.reduce((a, x) => a + x.heap, 0) / 1e6),
    };
    history.push(row);
    console.log(row);
    fs.writeFileSync(
      process.env.RESULTS || "../benchmarks/results.json",
      JSON.stringify(history, null, 2),
    );
  }
} finally {
  await browser.close();
}
