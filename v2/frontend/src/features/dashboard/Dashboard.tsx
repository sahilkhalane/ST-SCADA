import { preferences } from "../users/preferences";
import { useState, useRef, useMemo } from "react";
import { Link } from "react-router-dom";
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  LayoutGrid,
  Table2,
  Network,
  Gauge,
  Thermometer,
  Waves,
  Wind,
  Droplets,
  Expand,
  SlidersHorizontal,
  ChartNoAxesCombined,
  Search,
  Radio,
} from "lucide-react";
import { usePlant, useSparks } from "../../hooks/plant";
import { live } from "../../stores/live";
import { query } from "../../services/api";
import {
  Title,
  Modal,
  Status,
  Fullscreen,
  Spark,
  valueOf,
  stateOf,
} from "../../components/UI";
import { Scene } from "../mimics/Renderer";
import { normalize } from "../mimics/library";
import type { Tag, Diagram, Series } from "../../types";
import Alarms from "../alarms/Alarms";
const icons = [Gauge, Wind, Thermometer, Waves, Droplets];
const palette = [
  "var(--accent)",
  "var(--flow)",
  "var(--thermal)",
  "var(--tank)",
  "var(--violet)",
];
export function Detail({ tag, close }: { tag: Tag; close: () => void }) {
  const { time, can, prefs } = usePlant(),
    x = live((s) => s.data[tag.id]),
    online = live((s) => s.online);
  const data = query<Series>(
    can("trends.view")
      ? "tags/" + tag.id + "/history?minutes=15&points=200"
      : "",
    4000,
  ).data;
  useSparks(tag.id);
  return (
    <Modal title={tag.name} close={close}>
      <div className="title">
        <h1 className="mono">
          {valueOf(x, tag)} {tag.unit}
        </h1>
        <Status state={stateOf(x, online)} />
      </div>
      <div style={{ height: 112 }}>
        <Spark id={tag.id} color="var(--accent)" />
      </div>
      <p>
        15 min &nbsp; Min {data?.stats.min?.toFixed(prefs.precision ?? 2)}{" "}
        &nbsp; Max {data?.stats.max?.toFixed(prefs.precision ?? 2)} &nbsp; Avg{" "}
        {data?.stats.avg?.toFixed(prefs.precision ?? 2)}
      </p>
      <dl>
        {Object.entries({
          Equipment: tag.equipment,
          "Tag ID": tag.id,
          Range: tag.min_value + " – " + tag.max_value + " " + tag.unit,
          "Warning limits":
            (tag.warning_low ?? "—") + " / " + (tag.warning_high ?? "—"),
          "Critical limits":
            (tag.critical_low ?? "—") + " / " + (tag.critical_high ?? "—"),
          Quality: online ? x?.quality : "disconnected",
          Source: x?.source,
          "Last update": time(x?.ts, true),
        }).map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      {can("trends.view") && (
        <Link className="btn" to={"/trends?tag=" + tag.id} onClick={close}>
          <ChartNoAxesCombined />
          Open trends
        </Link>
      )}
    </Modal>
  );
}
function Metric({
  tag,
  index,
  full = false,
}: {
  tag: Tag;
  index: number;
  full?: boolean;
}) {
  const { detail, time } = usePlant();
  const x = live((s) => s.data[tag.id]),
    online = live((s) => s.online),
    state = stateOf(x, online);
  const Icon = icons[index % 5];
  const color =
    state === "critical"
      ? "var(--alarm-text)"
      : state === "warning"
        ? "var(--caution)"
        : state === "normal"
          ? palette[index % 5]
          : "var(--dim)";
  return (
    <button className="metric" onClick={() => detail(tag.id)}>
      <div>
        <Icon size={16} color={color} />
        {tag.name}
        {state === "normal" ? (
          <i className={state} title={state} />
        ) : (
          <span className={state + " statusText"} title={state}>
            {state === "critical" ? "!!" : state === "warning" ? "!" : state}
          </span>
        )}
      </div>
      <section>
        <strong className="mono" style={{ color }}>
          {!online || x?.quality !== "good" ? "—" : valueOf(x, tag)}{" "}
          <small>{tag.unit}</small>
        </strong>
        <div>
          <Spark id={tag.id} color={color} />
        </div>
      </section>
      {full && (
        <div>
          <Status state={state} />
          <small>{time(x?.ts)}</small>
        </div>
      )}
    </button>
  );
}
function TagTable({ tags }: { tags: Tag[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const vt = useVirtualizer({
    count: tags.length,
    getScrollElement: () => ref.current,
    estimateSize: () => 42,
    overscan: 6,
  });
  const { detail, time } = usePlant(),
    data = live((s) => s.data),
    online = live((s) => s.online);
  return (
    <div className="panel scroll">
      <div className="tagline headerline">
        {[
          "Tag",
          "Equipment",
          "Value",
          "Status",
          "Quality",
          "Last update",
          "History",
        ].map((x) => (
          <span key={x}>{x}</span>
        ))}
      </div>
      <div
        ref={ref}
        style={{ height: "55vh", overflowY: "auto", minWidth: 870 }}
      >
        <div style={{ height: vt.getTotalSize(), position: "relative" }}>
          {vt.getVirtualItems().map((r) => {
            const t = tags[r.index],
              x = data[t.id];
            return (
              <div
                key={t.id}
                className="tagline click"
                onClick={() => detail(t.id)}
                style={{ position: "absolute", top: r.start, height: r.size }}
              >
                <span>{t.name}</span>
                <span>{t.equipment}</span>
                <strong className="mono">
                  {valueOf(x, t)} {t.unit}
                </strong>
                <span>
                  <Status state={stateOf(x, online)} />
                </span>
                <span>{online ? x?.quality : "disconnected"}</span>
                <span>{time(x?.ts)}</span>
                <div>
                  <Spark id={t.id} color="var(--accent)" />
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
function TagBrowser({ table }: { table: boolean }) {
  const { tags, devices } = usePlant();
  const [search, set] = useState(""),
    [device, pick] = useState(""),
    [status, filter] = useState(""),
    [n, more] = useState(60);
  const data = live((s) => s.data),
    online = live((s) => s.online);
  const view = tags.filter(
    (t) =>
      (!device || t.device_id === device) &&
      (!status || stateOf(data[t.id], online) === status) &&
      [t.name, t.id, t.param_name]
        .join(" ")
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  useSparks(
    view
      .slice(0, 60)
      .map((x) => x.id)
      .join(","),
  );
  return (
    <>
      <div className="tools mb-3">
        <Search />
        <input
          type="search"
          placeholder="Find a tag…"
          value={search}
          onChange={(e) => set(e.target.value)}
        />
        <select onChange={(e) => pick(e.target.value)}>
          <option value="">All devices</option>
          {devices.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
        <select onChange={(e) => filter(e.target.value)}>
          <option value="">All states</option>
          {[
            "normal",
            "warning",
            "critical",
            "bad",
            "offline",
            "stale",
            "lost",
            "disconnected",
          ].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        {view.length} tags
      </div>
      {table ? (
        <TagTable tags={view} />
      ) : (
        <>
          <div className="cards">
            {view.slice(0, n).map((t, i) => (
              <Metric full index={i} key={t.id} tag={t} />
            ))}
          </div>
          {view.length > n && (
            <button onClick={() => more(n + 60)}>Show more</button>
          )}
        </>
      )}
    </>
  );
}
function Process({ id }: { id: string }) {
  const data = query<Diagram>(id ? "mimics/" + id + "?runtime=true" : "").data;
  const doc = useMemo(() => data && normalize(data), [data]);
  useSparks(
    doc?.widgets
      .filter((w) => w.kind === "Mini trend chart")
      .map((w) => w.tag_id)
      .join(",") || "",
  );
  return doc ? (
    <section className="panel process">
      <div className="panelHead">
        <Network />
        {doc.name}
        <div className="grow" />
        {doc.id === "steam-distribution" && (
          <div className="legend">
            <span>Feedwater</span>
            <span>Steam</span>
            <span>Condensate</span>
          </div>
        )}
        <Link to={"/mimics/view/" + id} className="icon" title="Open runtime">
          <Expand />
        </Link>
      </div>
      <div
        className="canvas"
        style={{ aspectRatio: doc.bg_width + "/" + doc.bg_height }}
      >
        <Scene doc={doc} grid />
      </div>
    </section>
  ) : (
    <div className="empty">Loading process…</div>
  );
}
function Summary() {
  const stats = live((s) => s.stats);
  return (
    <div className="summary">
      <span>
        <Radio size={15} />
        {stats?.devices_online || 0}/{stats?.device_count || 0} devices online
      </span>
      <span>
        {(stats?.device_count || 0) - (stats?.devices_online || 0)} offline
      </span>
      <b>{stats?.tag_count || 0} tags</b>
      <span>
        <i className="normal" />
        {stats?.normal_tags || 0} normal
      </span>
      <span>
        <i className="warning" />
        {stats?.warning_tags || 0} warning
      </span>
      <span>
        <i className="critical" />
        {stats?.critical_tags || 0} critical
      </span>
    </div>
  );
}
export default function Dashboard() {
  const { tags, map, site, screens, user, can, prefs } = usePlant(),
    key = "layout-" + user.id + site.id;
  type Layout = { layout?: string; screen?: string; pins?: string[] };
  const [pref, save] = useState<Layout>(
    () =>
      prefs.dashboards?.[site.id] ??
      (user.preferences?.layout
        ? {}
        : JSON.parse(localStorage.getItem(key) || "{}")),
  );
  const persist = (v: Layout) =>
    preferences({
      ...prefs,
      dashboards: { ...prefs.dashboards, [site.id]: v },
    });
  const update = (patch: Layout) => {
    const v = { ...pref, ...patch };
    save(v);
    if (patch.layout) void persist(v);
  };
  const [customize, toggle] = useState(false);
  const pins = (
    pref.pins ||
    (site.id === "boiler-house"
      ? ["pressure", "steam-flow", "steam-temp", "feed-level", "return-temp"]
      : tags.slice(0, 5).map((x) => x.id))
  ).filter((id) => map[id]);
  const screen =
    screens.find(
      (x) =>
        x.id ===
        (pref.screen ||
          (prefs.factory === site.id && prefs.mimic) ||
          site.default_mimic),
    ) || screens[0];
  const layout =
    pref.layout ||
    (prefs.layout === "process"
      ? can("mimics.view")
        ? "Process"
        : "Table"
      : prefs.layout === "cards"
        ? "Cards"
        : "Table");
  useSparks(pins.join(","));
  return (
    <div className="overview">
      <Title title={site.dashboard_title || "Plant overview"}>
        <div className="seg">
          {[
            ["Process", Network],
            ["Cards", LayoutGrid],
            ["Table", Table2],
          ]
            .filter(([x]) => x !== "Process" || can("mimics.view"))
            .map(([x, I]) => {
              const Icon = I as typeof Network;
              return (
                <button
                  key={String(x)}
                  className={layout === x ? "on" : ""}
                  onClick={() => update({ layout: String(x) })}
                >
                  <Icon />
                  {String(x)}
                </button>
              );
            })}
        </div>
        <button
          title="Configure overview"
          className="icon"
          onClick={() => toggle(true)}
        >
          <SlidersHorizontal />
        </button>
        <Fullscreen />
      </Title>
      {layout === "Process" ? (
        <>
          {!!pins.length && (
            <section className="panel metrics">
              {pins.map((id, i) => (
                <Metric key={id} tag={map[id]} index={i} />
              ))}
            </section>
          )}
          {screen ? (
            <Process id={screen.id} />
          ) : (
            <div className="empty">No published screens</div>
          )}
          {can("alarms.view") && <Alarms compact />}
          <Summary />
        </>
      ) : (
        <>
          <Summary />
          <TagBrowser table={layout === "Table"} />
        </>
      )}
      {customize && (
        <Modal title="Configure overview" close={() => toggle(false)}>
          <label>
            Published mimic
            <select
              value={screen?.id}
              onChange={(e) => update({ screen: e.target.value })}
            >
              {screens.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <p>Pin up to five live measurements</p>
          {tags.map((t) => (
            <label key={t.id} className="check">
              <input
                type="checkbox"
                checked={pins.includes(t.id)}
                disabled={!pins.includes(t.id) && pins.length >= 5}
                onChange={(e) =>
                  update({
                    pins: e.target.checked
                      ? [...pins, t.id]
                      : pins.filter((x) => x !== t.id),
                  })
                }
              />
              {t.name}
            </label>
          ))}
          <button
            className="primary"
            onClick={async () => {
              await persist(pref);
              toggle(false);
            }}
          >
            Done
          </button>
        </Modal>
      )}
    </div>
  );
}
