import { useState } from "react";
import { DateTime } from "luxon";
import { Title } from "../../components/UI";
import { usePlant } from "../../hooks/plant";
import { api } from "../../services/api";
type Result = {
  headers: string[];
  rows: (string | number | null)[][];
  count: number;
  stats?: { count: number; min: number; max: number; avg: number };
};
export default function Reports() {
  const { site, at, tags, time, prefs, can } = usePlant(),
    zone = prefs.timezone || site.timezone;
  const local = (m = 0) =>
    DateTime.now()
      .setZone(zone)
      .minus({ minutes: m })
      .toFormat("yyyy-MM-dd'T'HH:mm:ss");
  const [a, start] = useState(local(60)),
    [b, end] = useState(local());
  const [kind, set] = useState("single"),
    [tag, pick] = useState("");
  const [data, show] = useState<Result>(),
    [url, save] = useState(""),
    [busy, wait] = useState(false);
  const date = (s: string) =>
    DateTime.fromISO(s, { zone }).toUTC().toISO() || "";
  async function run() {
    const path = at(
      "reports?" +
        new URLSearchParams({
          start: date(a),
          end: date(b),
          kind,
          tag_id: tag || tags[0]?.id || "",
        }),
    );
    wait(true);
    show(undefined);
    try {
      const result = await api<Result>(path + "&preview=true");
      show(result);
      save(path);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <Title title="Reports" />
      <form
        className="panel p-4 mb-4"
        onSubmit={(e) => {
          e.preventDefault();
          run();
        }}
        onChange={() => show(undefined)}
      >
        <div className="tools">
          <label>
            Report type
            <select value={kind} onChange={(e) => set(e.target.value)}>
              {Object.entries({
                single: "Single tag",
                matrix: "All tags matrix",
                hour: "Hourly",
                day: "Daily",
                month: "Monthly",
                alarms: "Alarm history",
                availability: "Equipment availability",
              })
                .filter(([k]) => k !== "alarms" || can("alarms.view"))
                .map(([k, n]) => (
                  <option key={k} value={k}>
                    {n}
                  </option>
                ))}
            </select>
          </label>
          {kind === "single" && (
            <label>
              Tag
              <select
                required
                value={tag || tags[0]?.id}
                onChange={(e) => pick(e.target.value)}
              >
                {tags.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Start · {zone}
            <input
              type="datetime-local"
              step="1"
              value={a}
              onChange={(e) => start(e.target.value)}
              required
            />
          </label>
          <label>
            End
            <input
              type="datetime-local"
              step="1"
              value={b}
              onChange={(e) => end(e.target.value)}
              required
            />
          </label>
        </div>
        <div className="tools">
          {[15, 60, 240, 720, 1440, 10080].map((x) => (
            <button
              type="button"
              key={x}
              onClick={() => {
                start(local(x));
                end(local());
                show(undefined);
              }}
            >
              {x === 15 ? "15m" : x === 10080 ? "7d" : x / 60 + "h"}
            </button>
          ))}
          <button className="primary" disabled={busy}>
            {busy ? "Generating…" : "Generate report"}
          </button>
        </div>
      </form>
      {data && (
        <section className="panel">
          {site.report_header && <h2 className="p-4">{site.report_header}</h2>}
          <div className="tools p-4">
            <strong>{data.count.toLocaleString()} rows</strong>
            {data.count > 100 && " · Preview of first 100"}
            {data.stats && (
              <span>
                Min {data.stats.min ?? "—"} · Max {data.stats.max ?? "—"} · Avg{" "}
                {data.stats.avg?.toFixed(prefs.precision ?? 3) ?? "—"}
              </span>
            )}
            <div className="grow" />
            {can("reports.export") &&
              ["csv", "xlsx", "pdf"].map((f) => (
                <a
                  key={f}
                  className="btn"
                  href={"/api/" + url + "&fmt=" + f}
                  download
                >
                  {f.toUpperCase()}
                </a>
              ))}
          </div>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {data.headers.map((x, i) => (
                    <th key={i}>{x}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.rows.map((r, i) => (
                  <tr key={i}>
                    {r.map((x, j) => (
                      <td className="mono" key={j}>
                        {typeof x === "string" && /^\d{4}-\d\d-\d\dT/.test(x)
                          ? time(x, true)
                          : typeof x === "number" && prefs.precision !== null
                            ? x.toFixed(prefs.precision)
                            : String(x ?? "—")}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {site.report_footer && <p className="p-4">{site.report_footer}</p>}
        </section>
      )}
    </>
  );
}
