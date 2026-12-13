import { useEffect, useRef, useState } from "react";
import { useQueries } from "@tanstack/react-query";
import { init } from "echarts/core";
import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import {
  GridComponent,
  DataZoomComponent,
  TooltipComponent,
  ToolboxComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { DateTime } from "luxon";
import { Download } from "lucide-react";
import { api, download } from "../../services/api";
import { Title } from "../../components/UI";
import { usePlant, useSubscription } from "../../hooks/plant";
import type { Series } from "../../types";
echarts.use([
  LineChart,
  GridComponent,
  DataZoomComponent,
  TooltipComponent,
  ToolboxComponent,
  CanvasRenderer,
]);
const css = (name: string) =>
  getComputedStyle(document.documentElement)
    .getPropertyValue("--" + name)
    .trim();
const darkPalette = [
  "#22d3ee",
  "#f9b151",
  "#3cda83",
  "#a991ff",
  "#ff7286",
  "#459bff",
  "#f196ed",
  "#e5e776",
];
const windows = [5, 15, 60, 240, 720, 1440];
export default function Trends() {
  const { site, tags, map, time, prefs, can } = usePlant();
  const [light, theme] = useState(
    document.documentElement.dataset.theme === "light",
  );
  useEffect(() => {
    const observer = new MutationObserver(() =>
      theme(document.documentElement.dataset.theme === "light"),
    );
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
    return () => observer.disconnect();
  }, []);
  const palette = light
    ? [
        "#0369a1",
        "#b45309",
        "#047857",
        "#7c3aed",
        "#be123c",
        "#1d4ed8",
        "#c2410c",
        "#657008",
      ]
    : darkPalette;
  const [picked, set] = useState<string[]>();
  const [minutes, choose] = useState(prefs.trend);
  const [search, find] = useState("");
  const zone = prefs.timezone || site.timezone;
  const [a, start] = useState(
    DateTime.now()
      .setZone(zone)
      .minus({ hours: 1 })
      .toFormat("yyyy-MM-dd'T'HH:mm"),
  );
  const [b, end] = useState(
    DateTime.now().setZone(zone).toFormat("yyyy-MM-dd'T'HH:mm"),
  );
  const custom =
    "start=" +
    encodeURIComponent(DateTime.fromISO(a, { zone }).toUTC().toISO() || "") +
    "&end=" +
    encodeURIComponent(DateTime.fromISO(b, { zone }).toUTC().toISO() || "");
  const param = minutes ? "minutes=" + minutes : custom;
  const tag = new URLSearchParams(location.search).get("tag");
  const selected = (
    picked ??
    (tag
      ? [tag]
      : map.pressure
        ? ["pressure", "steam-flow", "feed-level"]
        : tags.slice(0, 2).map((t) => t.id))
  ).filter((i) => map[i]);
  useSubscription(selected.join(",") || "-");
  const result = useQueries({
    queries: selected.map((i) => ({
      queryKey: ["trend", i, param],
      queryFn: () => api<Series>("tags/" + i + "/history?points=650&" + param),
      refetchInterval: minutes ? 4000 : (false as const),
    })),
  });
  const el = useRef<HTMLDivElement>(null),
    chart = useRef<echarts.EChartsType | null>(null);
  useEffect(() => {
    const instance = init(el.current!);
    chart.current = instance;
    const ro = new ResizeObserver(() => instance.resize());
    ro.observe(el.current!);
    return () => {
      ro.disconnect();
      instance.dispose();
    };
  }, []);
  const stamp = result.map((r) => r.dataUpdatedAt).join();
  useEffect(() => {
    const units = Array.from(new Set(selected.map((i) => map[i].unit)));
    const lines = result.map(({ data }, i) => {
      const points: (number | null)[][] = [];
      let last = 0;
      for (const x of data?.readings || []) {
        const ts = Date.parse(x.ts);
        const span = minutes ? minutes * 60000 : Date.parse(b) - Date.parse(a);
        if (last && ts - last > Math.max(6500, (span / 650) * 2.2))
          points.push([last + 1, null]);
        points.push([ts, x.quality === "good" ? x.value : null]);
        last = ts;
      }
      return {
        id: selected[i],
        name: map[selected[i]].name,
        type: "line",
        data: points,
        connectNulls: false,
        showSymbol: false,
        lineStyle: { width: 1.7 },
        yAxisIndex: units.indexOf(map[selected[i]].unit),
      };
    });
    const dataZoom = chart.current?.getOption()?.dataZoom as
      { start: number; end: number }[] | undefined;
    chart.current?.setOption(
      {
        animation: false,
        color: palette,
        backgroundColor: css("secondary"),
        grid: {
          left: 50 + Math.floor((units.length - 1) / 2) * 56,
          right:
            units.length > 1
              ? 52 + Math.floor((units.length - 2) / 2) * 56
              : 25,
          top: 55,
          bottom: 74,
        },
        tooltip: {
          trigger: "axis",
          renderMode: "richText",
          axisPointer: { type: "cross" },
          backgroundColor: css("panel"),
          textStyle: { color: css("fg") },
        },
        xAxis: {
          type: "time",
          axisLabel: {
            color: css("dim"),
            formatter: (n: number) => time(new Date(n).toISOString()),
          },
        },
        yAxis: (units.length ? units : [""]).map((u, i) => ({
          type: "value",
          name: u,
          position: i % 2 ? "right" : "left",
          offset: Math.floor(i / 2) * 56,
          scale: true,
          nameTextStyle: { color: css("fg") },
          axisLabel: { color: css("dim") },
          splitLine: { show: i === 0, lineStyle: { color: css("edge") } },
        })),
        dataZoom: [
          {
            type: "inside",
            start: dataZoom?.[0].start ?? 0,
            end: dataZoom?.[0].end ?? 100,
          },
          {
            type: "slider",
            height: 22,
            bottom: 14,
            textStyle: { color: css("dim") },
          },
        ],
        series: lines,
      },
      { notMerge: true },
    );
  }, [
    stamp,
    selected.join(),
    param,
    prefs.theme,
    light,
    prefs.clock,
    prefs.timezone,
  ]);
  async function csv() {
    const data = await Promise.all(
      selected.map((i) => api<Series>("tags/" + i + "/history?" + param)),
    );
    download(
      "trends.csv",
      new Blob([
        "timestamp,tag_id,value,quality\r\n" +
          data
            .flatMap((d, i) =>
              d.readings.map((x) =>
                [x.ts, selected[i], x.value, x.quality].join(","),
              ),
            )
            .join("\r\n"),
      ]),
    );
  }
  return (
    <>
      <Title title="Historical trends">
        {can("trends.export") && (
          <>
            <button disabled={!selected.length} onClick={csv}>
              <Download />
              CSV
            </button>
            <button
              onClick={() => {
                const a = document.createElement("a");
                a.download = "chart.png";
                a.href = chart.current!.getDataURL({ pixelRatio: 2 });
                a.click();
              }}
            >
              <Download />
              PNG
            </button>
          </>
        )}
      </Title>
      <div className="tools mb-4">
        <div className="seg">
          {[...windows, 0].map((x) => (
            <button
              className={minutes === x ? "on" : ""}
              key={x}
              onClick={() => choose(x)}
            >
              {x >= 60 ? x / 60 + "h" : x ? x + "m" : "Custom"}
            </button>
          ))}
        </div>
        {minutes ? (
          <span className="good">● Live</span>
        ) : (
          <>
            <input
              type="datetime-local"
              value={a}
              onChange={(e) => start(e.target.value)}
            />
            <input
              type="datetime-local"
              value={b}
              onChange={(e) => end(e.target.value)}
            />
          </>
        )}{" "}
        {zone}
      </div>
      <div className="trendArea">
        <section className="panel p-4 overflow-auto">
          <h3>Tags · {selected.length} / 8</h3>
          <input
            className="w-full my-3"
            placeholder="Search tags"
            onChange={(e) => find(e.target.value)}
          />
          {tags
            .filter((t) => t.name.toLowerCase().includes(search.toLowerCase()))
            .map((t) => (
              <label
                key={t.id}
                className="check"
                style={{ color: palette[selected.indexOf(t.id)] }}
              >
                <input
                  type="checkbox"
                  disabled={selected.length >= 8 && !selected.includes(t.id)}
                  checked={selected.includes(t.id)}
                  onChange={(e) =>
                    set(
                      e.target.checked
                        ? [...selected, t.id]
                        : selected.filter((i) => i !== t.id),
                    )
                  }
                />
                {t.name}
              </label>
            ))}
        </section>
        <section className="panel">
          <div ref={el} style={{ height: "48vh" }} />
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {["Tag", "Unit", "Min", "Max", "Average", "Samples"].map(
                    (k) => (
                      <th key={k}>{k}</th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {result.map(({ data }, i) => (
                  <tr key={selected[i]}>
                    <td style={{ color: palette[i] }}>
                      {map[selected[i]].name}
                    </td>
                    <td>{map[selected[i]].unit}</td>
                    {[data?.stats.min, data?.stats.max, data?.stats.avg].map(
                      (v, j) => (
                        <td className="mono" key={j}>
                          {v?.toFixed(prefs.precision ?? 2) ?? "—"}
                        </td>
                      ),
                    )}
                    <td>{data?.stats.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </>
  );
}
