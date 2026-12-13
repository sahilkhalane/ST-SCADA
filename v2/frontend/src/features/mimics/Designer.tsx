import {
  useMemo,
  useEffect,
  useState,
  useRef,
  useCallback,
  type PointerEvent as PE,
} from "react";
import { useParams, Link } from "react-router-dom";
import {
  MousePointer2,
  Hand,
  Waypoints,
  Copy,
  Clipboard,
  CopyPlus,
  Trash2,
  Group,
  Ungroup,
  AlignStartVertical,
  AlignStartHorizontal,
  Undo2,
  Redo2,
  Grid3X3,
  Magnet,
  Save,
  Eye,
  MonitorPlay,
  Upload,
  Download,
  History,
  Lock,
  LockOpen,
  ArrowUp,
  ArrowDown,
  Plus,
  Minus,
  Scan,
  Send,
  ArrowLeft,
} from "lucide-react";
import { toast } from "sonner";
import { api, query, invalidate, download } from "../../services/api";
import { usePlant } from "../../hooks/plant";
import { Modal } from "../../components/UI";
import { ObjectView, Scene } from "./Renderer";
import { Drawing } from "./Mimics";
import { groups, names, dimension, normalize, uid, center } from "./library";
import type { Diagram, Widget } from "../../types";
export default function Designer() {
  const { id } = useParams(),
    { site } = usePlant();
  const { data, isError } = query<Diagram>("mimics/" + id);
  return data?.site_id === site.id ? (
    <Editor source={data!} />
  ) : (
    <div className="empty">
      {isError || data
        ? "Screen unavailable for this factory"
        : "Loading designer…"}
    </div>
  );
}
type Mode = "Select" | "Pan" | "Connect";
type Gesture = {
  x: number;
  y: number;
  doc: Diagram;
  ids: string[];
  kind: string;
  pan: number[];
  index?: number;
};
function Editor({ source }: { source: Diagram }) {
  const { tags, time, site, user, can } = usePlant();
  const [doc, set] = useState(() => normalize(source)),
    [sel, select] = useState<string[]>([]),
    [mode, tool] = useState<Mode>("Select"),
    [page, tab] = useState("Symbols"),
    [filter, find] = useState("");
  const [hasCopy, copied] = useState(false);
  const [grid, show] = useState(true),
    [snap, enable] = useState(true),
    [scale, zoom] = useState(1),
    [pan, move] = useState([0, 0]),
    [guides, guide] = useState<number[]>([]);
  const [dialog, open] = useState(""),
    [saved, mark] = useState("Saved"),
    [revision, version] = useState(doc.revision);
  const versions = query<{ revision: number; ts: string; author: string }[]>(
    dialog === "History" ? "mimics/" + doc.id + "/versions" : "",
  );
  const svg = useRef<SVGSVGElement>(null),
    drag = useRef<Gesture | null>(null);
  const undo = useRef<Diagram[]>([]),
    redo = useRef<Diagram[]>([]),
    buffer = useRef<Widget[]>([]),
    last = useRef(doc),
    pending = useRef(false);
  const current = useRef(doc);
  current.current = doc;
  const meta = useRef({ sel, mode, pan });
  meta.current = { sel, mode, pan };
  const templateKey = "templates-" + site.id + "-" + user.id;
  const [templates, store] = useState<{ name: string; items: Widget[] }[]>(() =>
    JSON.parse(localStorage.getItem(templateKey) || "[]"),
  );
  const w = doc.widgets.find((x) => x.id === sel[0]);
  const remember = (before: Diagram) => {
    undo.current = [...undo.current.slice(-69), before];
    redo.current = [];
  };
  function change(p: Partial<Diagram>) {
    remember(doc);
    set({ ...doc, ...p });
  }
  function edit(p: Partial<Widget>) {
    change({
      widgets: doc.widgets.map((x) =>
        sel.includes(x.id) && (!x.locked || "locked" in p) ? { ...x, ...p } : x,
      ),
    });
  }
  function step(back: boolean) {
    const a = back ? undo : redo,
      b = back ? redo : undo;
    const prev = a.current.pop();
    if (prev) {
      b.current.push(doc);
      set(prev);
      select([]);
    }
  }
  const save = useCallback(async (publish = false, manual = false) => {
    if (pending.current || (publish && !can("designer.publish"))) return;
    pending.current = true;
    const target = current.current;
    mark("Saving…");
    try {
      const result = await api<Diagram>(
        "mimics/" + target.id + "?publish=" + publish,
        "PUT",
        { ...target, revision: last.current.revision },
      );
      last.current = { ...target, revision: result.revision };
      version(result.revision);
      mark("Saved");
      void invalidate("mimics");
      if (manual || publish)
        toast.success(publish ? "Screen published" : "Draft saved");
    } catch {
      mark("Save failed");
    } finally {
      pending.current = false;
    }
  }, []);
  useEffect(() => {
    if (
      last.current.widgets === doc.widgets &&
      last.current.name === doc.name &&
      last.current.bg_width === doc.bg_width &&
      last.current.bg_height === doc.bg_height &&
      last.current.bg_opacity === doc.bg_opacity &&
      last.current.background_url === doc.background_url
    )
      return;
    if (!pending.current) mark("Unsaved");
    const timer = setTimeout(() => {
      if (!drag.current) void save();
    }, 1600);
    return () => clearTimeout(timer);
  }, [doc, revision, save]);
  useEffect(() => {
    function guard(e: BeforeUnloadEvent) {
      if (saved !== "Saved") {
        e.preventDefault();
        e.returnValue = true;
      }
    }
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, [saved]);
  const point = (e: { clientX: number; clientY: number }) =>
    new DOMPoint(e.clientX, e.clientY).matrixTransform(
      svg.current!.getScreenCTM()!.inverse(),
    );
  function add(
    kind: string,
    x = doc.bg_width / 2,
    y = doc.bg_height / 2,
    tag_id = "",
  ) {
    if (!Object.values(groups).flat().includes(kind)) return;
    const [a, b] = dimension(kind),
      id = uid();
    change({
      widgets: [
        ...doc.widgets,
        {
          id,
          kind,
          w: a,
          h: b,
          x: Math.round(x - a / 2),
          y: Math.round(y - b / 2),
          tag_id,
          points:
            kind === "pipe"
              ? [
                  [0, 0],
                  [a / 2, 0],
                  [a / 2, b],
                  [a, b],
                ]
              : undefined,
          label: kind === "text" ? "Label" : "",
        },
      ],
    });
    select([id]);
    tool("Select");
  }
  function copy(items = doc.widgets.filter((x) => sel.includes(x.id))) {
    buffer.current = items;
    copied(!!items.length);
    return items;
  }
  function paste(items = buffer.current) {
    if (!items.length) return;
    const map = new Map(
      items.flatMap((x) => [x.id, x.group || ""]).map((k) => [k, uid()]),
    );
    const next = items.map((x) => ({
      ...x,
      x: x.x + 20,
      y: x.y + 20,
      id: map.get(x.id)!,
      group: x.group ? map.get(x.group) : "",
      start: x.start ? map.get(x.start) || x.start : "",
      end: x.end ? map.get(x.end) || x.end : "",
    }));
    change({ widgets: [...doc.widgets, ...next] });
    select(next.map((x) => x.id));
  }
  function remove() {
    const ids = doc.widgets
      .filter((x) => sel.includes(x.id) && !x.locked)
      .map((x) => x.id);
    change({
      widgets: doc.widgets.filter(
        (x) => ![x.id, x.start || "", x.end || ""].some((i) => ids.includes(i)),
      ),
    });
    select([]);
  }
  function arrange(delta: number) {
    const list = doc.widgets.slice(),
      i = list.findIndex((x) => x.id === w?.id),
      j = i + delta;
    if (i < 0 || !list[j] || w?.locked) return;
    [list[i], list[j]] = [list[j], list[i]];
    change({ widgets: list });
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (
        dialog ||
        ["INPUT", "SELECT", "TEXTAREA"].includes(
          (e.target as HTMLElement).tagName,
        )
      )
        return;
      const k = e.key.toLowerCase(),
        ctrl = e.ctrlKey || e.metaKey;
      if (ctrl && "szxycdvag".includes(k)) {
        e.preventDefault();
        if (k === "s") save(false, true);
        if (k === "z" || k === "y") step(k === "z" && !e.shiftKey);
        if (k === "a") select(doc.widgets.map((x) => x.id));
        if (k === "c" || k === "x") copy();
        if (k === "x") remove();
        if (k === "d") paste(copy());
        if (k === "v") paste();
        if (k === "g") edit({ group: e.shiftKey ? "" : uid() });
      } else if (k === "delete" || k === "backspace") {
        e.preventDefault();
        remove();
      } else if (k === "escape") {
        select([]);
        tool("Select");
      } else if (k.startsWith("arrow")) {
        e.preventDefault();
        const d = e.shiftKey ? 10 : 1;
        change({
          widgets: doc.widgets.map((x) =>
            sel.includes(x.id) && !x.locked
              ? {
                  ...x,
                  x:
                    x.x + (k === "arrowleft" ? -d : k === "arrowright" ? d : 0),
                  y: x.y + (k === "arrowup" ? -d : k === "arrowdown" ? d : 0),
                }
              : x,
          ),
        });
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  const down = useCallback(
    (e: PE<SVGGElement>, item: Widget, handle = "move") => {
      const { mode, sel, pan } = meta.current,
        doc = current.current;
      if (mode === "Pan") return;
      e.stopPropagation();
      e.preventDefault();
      if (mode === "Connect") {
        if (item.kind === "pipe") return;
        const first = doc.widgets.find((x) => x.id === sel[0]);
        if (!first || first.id === item.id) {
          select([item.id]);
          return;
        }
        const id = uid();
        remember(doc);
        set({
          ...doc,
          widgets: [
            {
              id,
              kind: "pipe",
              start: first.id,
              end: item.id,
              x: 0,
              y: 0,
              w: 10,
              h: 10,
            },
            ...doc.widgets,
          ],
        });
        select([id]);
        tool("Select");
        return;
      }
      const group = doc.widgets
        .filter((x) => (item.group ? x.group === item.group : x.id === item.id))
        .map((x) => x.id);
      const ids =
        e.shiftKey || e.ctrlKey
          ? sel.includes(item.id)
            ? sel.filter((x) => !group.includes(x))
            : Array.from(new Set([...sel, ...group]))
          : sel.includes(item.id)
            ? sel
            : group;
      select(ids);
      if (item.locked || item.start || item.end) return;
      const p = point(e);
      svg.current!.parentElement!.setPointerCapture(e.pointerId);
      drag.current = { doc, ids, x: p.x, y: p.y, kind: handle, pan };
    },
    [],
  );
  function moving(e: PE) {
    const g = drag.current;
    if (!g) return;
    if (g.kind === "pan") {
      move([g.pan[0] + e.clientX - g.x, g.pan[1] + e.clientY - g.y]);
      return;
    }
    const pos = point(e),
      dx = pos.x - g.x,
      dy = pos.y - g.y;
    const round = (v: number) =>
      snap ? Math.round(v / 10) * 10 : Math.round(v);
    const group = g.doc.widgets.filter((x) => g.ids.includes(x.id));
    if (!group.length) return;
    const lead = group[0];
    let mx = round(lead.x + dx) - lead.x,
      my = round(lead.y + dy) - lead.y;
    const others = g.doc.widgets.filter(
      (x) => !g.ids.includes(x.id) && x.kind !== "pipe",
    );
    const gx = others.find((x) => Math.abs(x.x - lead.x - mx) < 4)?.x,
      gy = others.find((x) => Math.abs(x.y - lead.y - my) < 4)?.y;
    if (gx != null) mx = gx - lead.x;
    if (gy != null) my = gy - lead.y;
    guide([gx ?? -1000, gy ?? -1000]);
    set({
      ...g.doc,
      widgets: g.doc.widgets.map((x) => {
        if (!g.ids.includes(x.id) || x.locked) return x;
        if (g.kind === "resize") {
          const a = Math.max(10, round(x.w + dx)),
            b = Math.max(10, round(x.h + dy));
          return {
            ...x,
            w: a,
            h: b,
            points: x.points?.map(
              ([u, v]) => [(u * a) / x.w, (v * b) / x.h] as [number, number],
            ),
          };
        }
        if (g.kind === "rotate") {
          const [cx, cy] = center(x);
          return {
            ...x,
            rotation:
              Math.round((Math.atan2(pos.y - cy, pos.x - cx) * 180) / Math.PI) +
              90,
          };
        }
        return { ...x, x: x.x + mx, y: x.y + my };
      }),
    });
  }
  function end() {
    if (drag.current && drag.current.doc !== doc) remember(drag.current.doc);
    drag.current = null;
    guide([]);
  }
  const number = (
    key: "x" | "y" | "w" | "h" | "rotation" | "decimals" | "bend",
    title: string,
    min = -32000,
  ) => (
    <label>
      {title}
      <input
        type="number"
        min={min}
        value={Math.round(w?.[key] ?? (key === "decimals" ? 2 : 0))}
        onChange={(e) =>
          edit({
            [key]: Math.max(
              min,
              Math.min(key === "decimals" ? 6 : 32000, Number(e.target.value)),
            ),
          })
        }
      />
    </label>
  );
  async function upload(file: File) {
    const reader = new FileReader();
    reader.onload = async () => {
      const r = await api<{ url: string; width: number; height: number }>(
        "upload/image",
        "POST",
        { data_url: reader.result, site_id: site.id },
      );
      change({ background_url: r.url, bg_width: r.width, bg_height: r.height });
    };
    reader.readAsDataURL(file);
  }
  async function importDoc(file: File) {
    try {
      const data = JSON.parse(await file.text());
      if (
        !data.name ||
        !Number.isFinite(data.bg_width ?? 0) ||
        !Number.isFinite(data.bg_height ?? 0) ||
        !Array.isArray(data.widgets) ||
        data.widgets.some(
          (x: Widget) =>
            !x.id ||
            !Object.values(groups).flat().includes(x.kind) ||
            !Number.isFinite(x.x) ||
            !Number.isFinite(x.y) ||
            !Number.isFinite(x.w ?? 1) ||
            !Number.isFinite(x.h ?? 1) ||
            !Number.isInteger(x.decimals ?? 2) ||
            (x.decimals ?? 2) > 6 ||
            (x.decimals ?? 2) < 0 ||
            !Array.isArray(x.points || []) ||
            x.points?.some(
              (p) =>
                !Array.isArray(p) ||
                p.length !== 2 ||
                p.some((n) => !Number.isFinite(n)),
            ),
        )
      )
        throw Error();
      if (
        data.background_url &&
        !/^https:\/\/|^\/api\/images\//.test(data.background_url)
      )
        throw Error();
      const parsed = normalize({
        ...data,
        site_id: site.id,
        id: doc.id,
        revision,
      });
      if (confirm("Replace current draft with this screen?")) {
        change(parsed);
        select([]);
      }
    } catch {
      toast.error("Invalid mimic JSON");
    }
  }
  const action = (
    title: string,
    Icon: typeof Copy,
    fn: () => void,
    disabled = false,
    on = false,
  ) => (
    <button
      key={title}
      title={title}
      aria-label={title}
      className={on ? "on icon" : "ghost icon"}
      disabled={disabled}
      onClick={fn}
    >
      <Icon />
    </button>
  );
  const candidates = Object.entries(groups).map(([group, kinds]) => ({
    group,
    kinds: kinds.filter((k) =>
      (names[k] || k).toLowerCase().includes(filter.toLowerCase()),
    ),
  }));
  function addBend() {
    if (!w?.points?.length) return;
    const next = structuredClone(w.points);
    const [x, y] = next.at(-1)!;
    next.push([x, y + 40], [x + 50, y + 40]);
    edit({ points: next });
  }
  const addRef = useRef(add);
  addRef.current = add;
  const symbols = useMemo(
    () =>
      candidates.map(({ group, kinds }) =>
        kinds.length ? (
          <details
            key={group}
            open={
              filter !== "" ||
              group === "Tanks & vessels" ||
              group === "Rotating equipment"
            }
          >
            <summary>{group}</summary>
            <div className="symbols">
              {kinds.map((k) => {
                const [a, b] = dimension(k);
                return (
                  <button
                    key={k}
                    draggable
                    onDragStart={(e) => e.dataTransfer.setData("text/plain", k)}
                    onClick={() => addRef.current(k)}
                  >
                    <svg viewBox={`-5 -5 ${a + 10} ${b + 10}`}>
                      <ObjectView
                        preview
                        w={{
                          id: "sample",
                          kind: k,
                          w: a,
                          h: b,
                          x: 0,
                          y: 0,
                          label: names[k] || k,
                        }}
                      />
                    </svg>
                    {names[k] || k}
                  </button>
                );
              })}
            </div>
          </details>
        ) : null,
      ),
    [filter],
  );
  const tagOptions = useMemo(
    () =>
      tags.map((t) => (
        <option key={t.id} value={t.id}>
          {t.name}
        </option>
      )),
    [tags],
  );
  const available = useMemo(() => new Set(tags.map((t) => t.id)), [tags]);
  const missing = doc.widgets.reduce(
    (n, x) => n + Number(!!x.tag_id && !available.has(x.tag_id)),
    0,
  );
  const tagSelect = (key: "tag_id" | "fault" | "visible", title: string) => (
    <label>
      {title}
      <select
        value={w?.[key] || ""}
        onChange={(e) => edit({ [key]: e.target.value })}
      >
        <option value="">None</option>
        {w?.[key] && !available.has(w[key]!) && (
          <option value={w[key]} disabled>
            Unavailable · rebind signal
          </option>
        )}
        {tagOptions}
      </select>
    </label>
  );
  const fit = () => {
    zoom(1);
    move([0, 0]);
  };
  return (
    <div className="editor">
      <div className="tools editTop">
        <Link to="/designer" title="Back to screens">
          <ArrowLeft />
        </Link>
        <input
          aria-label="Screen name"
          value={doc.name}
          onChange={(e) => change({ name: e.target.value })}
        />
        <small>
          v{revision} · {saved}
        </small>
        <div className="grow" />
        {action("Version history", History, () => open("History"))}
        {can("designer.import") &&
          action("Import JSON", Upload, () =>
            document.getElementById("json")?.click(),
          )}
        <input
          id="json"
          disabled={!can("designer.import")}
          type="file"
          accept=".json"
          style={{ display: "none" }}
          onChange={(e) => {
            if (e.target.files?.[0]) importDoc(e.target.files[0]);
          }}
        />
        {can("designer.export") &&
          action("Export JSON", Download, () =>
            download(
              doc.name + ".json",
              new Blob([JSON.stringify(doc, null, 2)], {
                type: "application/json",
              }),
            ),
          )}
        <button onClick={() => open("Preview")}>
          <Eye />
          Preview
        </button>
        {can("mimics.view") && (
          <Link className="btn" to={"/mimics/view/" + doc.id}>
            <MonitorPlay />
            Runtime
          </Link>
        )}
        <button
          onClick={() => save(false, true)}
          disabled={saved === "Saving…"}
        >
          <Save />
          Save
        </button>
        <button
          className="primary"
          disabled={!can("designer.publish") || saved === "Saving…"}
          onClick={() => save(true)}
        >
          <Send />
          Publish
        </button>
      </div>
      <div className="tools editBar">
        {(["Select", "Pan", "Connect"] as Mode[]).map((m, i) =>
          action(
            m,
            [MousePointer2, Hand, Waypoints][i],
            () => {
              tool(m);
              select([]);
            },
            false,
            mode === m,
          ),
        )}
        <hr />
        {action("Undo", Undo2, () => step(true), !undo.current.length)}
        {action("Redo", Redo2, () => step(false), !redo.current.length)}
        {action(
          "Copy",
          Copy,
          () => {
            copy();
            toast.success("Selection copied");
          },
          !w,
        )}
        {action("Paste", Clipboard, () => paste(), !hasCopy)}
        {action("Duplicate", CopyPlus, () => paste(copy()), !w)}
        {action("Delete", Trash2, remove, !w)}
        <hr />
        {action("Group", Group, () => edit({ group: uid() }), sel.length < 2)}
        {action("Ungroup", Ungroup, () => edit({ group: "" }), !w?.group)}
        {action(
          "Align left",
          AlignStartVertical,
          () => edit({ x: w?.x }),
          sel.length < 2,
        )}
        {action(
          "Align top",
          AlignStartHorizontal,
          () => edit({ y: w?.y }),
          sel.length < 2,
        )}
        <hr />
        {action("Grid", Grid3X3, () => show(!grid), false, grid)}
        {action("Snap", Magnet, () => enable(!snap), false, snap)}
        <div className="grow" />
        {action("Zoom out", Minus, () => zoom(Math.max(0.2, scale - 0.2)))}
        {Math.round(scale * 100)}%
        {action("Zoom in", Plus, () => zoom(Math.min(6, scale + 0.2)))}
        {action("Zoom to fit", Scan, fit)}
      </div>
      <div className="workspace">
        <section className="library">
          <div className="tabs">
            {["Symbols", "Tags", "Layers", "Templates"].map((p) => (
              <button
                className={page === p ? "on" : "ghost"}
                key={p}
                onClick={() => {
                  tab(p);
                  find("");
                }}
              >
                {p}
              </button>
            ))}
          </div>
          <input
            placeholder={"Search " + page.toLowerCase()}
            value={filter}
            onChange={(e) => find(e.target.value)}
          />
          {page === "Symbols" && symbols}
          {page === "Layers" &&
            doc.widgets
              .slice()
              .reverse()
              .filter((x) =>
                (x.label || x.kind)
                  .toLowerCase()
                  .includes(filter.toLowerCase()),
              )
              .map((x, i) => (
                <button
                  key={x.id}
                  onClick={() => select([x.id])}
                  className={sel.includes(x.id) ? "on" : "ghost"}
                >
                  {x.locked ? <Lock /> : doc.widgets.length - i}{" "}
                  {x.label || x.kind}
                </button>
              ))}
          {page === "Tags" &&
            tags
              .filter((t) =>
                t.name.toLowerCase().includes(filter.toLowerCase()),
              )
              .map((t) => (
                <button
                  className="ghost"
                  key={t.id}
                  onClick={() =>
                    w
                      ? edit({ tag_id: t.id })
                      : add("value", undefined, undefined, t.id)
                  }
                >
                  {t.name}
                </button>
              ))}
          {page === "Templates" && (
            <>
              <button
                disabled={!w}
                onClick={() => {
                  const name = prompt("Template name");
                  if (name) {
                    const next = [...templates, { name, items: copy() }];
                    localStorage.setItem(templateKey, JSON.stringify(next));
                    store(next);
                  }
                }}
              >
                Save selection
              </button>
              {templates
                .filter((x) => x.name.includes(filter))
                .map((t, i) => (
                  <button
                    className="ghost"
                    key={i}
                    onClick={() => paste(t.items)}
                  >
                    {t.name}
                  </button>
                ))}
            </>
          )}
        </section>
        <div
          className="stage"
          onWheel={(e) =>
            zoom((x) => Math.max(0.2, Math.min(6, x - e.deltaY * 0.001)))
          }
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            const p = point(e);
            add(e.dataTransfer.getData("text/plain"), p.x, p.y);
          }}
          onPointerMove={moving}
          onPointerUp={end}
          onPointerCancel={end}
          onPointerDown={(e) => {
            if (mode === "Pan" || e.button === 1) {
              e.currentTarget.setPointerCapture(e.pointerId);
              drag.current = {
                kind: "pan",
                x: e.clientX,
                y: e.clientY,
                pan,
                doc,
                ids: [],
              };
            } else select([]);
          }}
        >
          <div
            style={{
              width: "100%",
              height: "100%",
              transform: `translate(${pan[0]}px,${pan[1]}px) scale(${scale})`,
            }}
          >
            <Scene
              doc={doc}
              down={down}
              selected={sel}
              grid={grid}
              svgRef={svg}
            >
              {guides.length > 0 && (
                <path
                  d={`M${guides[0]} 0V${doc.bg_height}M0 ${guides[1]}H${doc.bg_width}`}
                  stroke="#f9c454"
                  strokeDasharray="6 6"
                />
              )}
            </Scene>
          </div>
          <small>
            {doc.bg_width} × {doc.bg_height} &nbsp; · &nbsp;{" "}
            {doc.widgets.length} objects{" "}
            {missing > 0 && (
              <span className="warning">· {missing} missing tag bindings </span>
            )}{" "}
            &nbsp; · &nbsp;{" "}
            {mode === "Connect"
              ? sel.length
                ? "Select destination"
                : "Select source"
              : mode + " · Shift for multi-select"}
          </small>
        </div>
        <section className="properties">
          {w ? (
            <>
              <h2>
                {sel.length > 1
                  ? sel.length + " selected"
                  : names[w.kind] || w.kind}
              </h2>
              <div className="tools">
                {action(
                  w.locked ? "Unlock" : "Lock",
                  w.locked ? Lock : LockOpen,
                  () => edit({ locked: !w.locked }),
                )}
                {action("Bring forward", ArrowUp, () => arrange(1))}
                {action("Send backward", ArrowDown, () => arrange(-1))}
              </div>
              <fieldset disabled={w.locked}>
                <label>
                  Symbol
                  <select
                    value={w.kind}
                    onChange={(e) => edit({ kind: e.target.value })}
                  >
                    {Object.values(groups)
                      .flat()
                      .map((k) => (
                        <option key={k} value={k}>
                          {names[k] || k}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Equipment ID
                  <input
                    value={w.equipment || ""}
                    onChange={(e) => edit({ equipment: e.target.value })}
                  />
                </label>
                <label>
                  Label
                  <input
                    value={w.label || ""}
                    onChange={(e) => edit({ label: e.target.value })}
                  />
                </label>
                <div className="formgrid">
                  {number("x", "X")}
                  {number("y", "Y")}
                  {number("w", "Width", 1)}
                  {number("h", "Height", 1)}
                  {number("rotation", "Rotation °")}
                  {number("decimals", "Decimals", 0)}
                </div>
                {w.start && !w.points?.length && (
                  <>
                    {number("bend", "Pipe bend")}
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={!!w.vertical}
                        onChange={(e) =>
                          edit({ vertical: e.target.checked, bend: undefined })
                        }
                      />
                      Vertical routing
                    </label>
                  </>
                )}
                {w.points?.map(([a, b], i) => (
                  <div className="formgrid" key={i}>
                    {[a, b].map((v, j) => (
                      <label key={j}>
                        Node {i + 1} {"XY"[j]}
                        <input
                          type="number"
                          value={v}
                          onChange={(e) => {
                            const points = structuredClone(w.points!);
                            points[i][j] = Number(e.target.value);
                            edit({ points });
                          }}
                        />
                      </label>
                    ))}
                  </div>
                ))}
                {!!w.points?.length && (
                  <button onClick={addBend}>Extend path</button>
                )}
                {tagSelect("tag_id", "Tag binding")}
                {tagSelect("fault", "Fault when active")}
                {tagSelect("visible", "Visible when active")}
                <label>
                  Unit override
                  <input
                    value={w.unit || ""}
                    onChange={(e) => edit({ unit: e.target.value })}
                  />
                </label>
                <div className="formgrid">
                  <label>
                    Color
                    <input
                      type="color"
                      value={w.color || "#22d3ee"}
                      onChange={(e) => edit({ color: e.target.value })}
                    />
                  </label>
                  <label>
                    Alarm
                    <input
                      type="color"
                      value={w.alarmColor || "#ef4444"}
                      onChange={(e) => edit({ alarmColor: e.target.value })}
                    />
                  </label>
                </div>
                <button onClick={() => edit({ color: "", alarmColor: "" })}>
                  Auto colors
                </button>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={w.animate !== false}
                    onChange={(e) => edit({ animate: e.target.checked })}
                  />
                  Animate with feedback
                </label>
              </fieldset>
            </>
          ) : (
            <>
              <h2>Canvas</h2>
              <div className="formgrid">
                {(["bg_width", "bg_height"] as const).map((key, i) => (
                  <label key={key}>
                    {i ? "Height" : "Width"}
                    <input
                      type="number"
                      value={doc[key]}
                      onChange={(e) =>
                        change({ [key]: Math.max(1, +e.target.value) })
                      }
                    />
                  </label>
                ))}
              </div>
              <label>
                Background URL
                <input
                  value={doc.background_url || ""}
                  onChange={(e) => change({ background_url: e.target.value })}
                />
              </label>
              <label>
                Upload background
                <input
                  disabled={!can("designer.import")}
                  type="file"
                  accept="image/*"
                  onChange={(e) => {
                    if (e.target.files?.[0]) upload(e.target.files[0]);
                  }}
                />
              </label>
              <label>
                Image opacity
                <input
                  type="range"
                  min="0"
                  max="1"
                  step=".01"
                  value={1 - doc.bg_opacity}
                  onChange={(e) =>
                    change({ bg_opacity: 1 - Number(e.target.value) })
                  }
                />
              </label>
              <button
                disabled={!doc.background_url}
                onClick={() => change({ background_url: "" })}
              >
                Clear image
              </button>
              <p>
                Drag a symbol onto the canvas or select an object to edit its
                properties.
              </p>
            </>
          )}
        </section>
      </div>
      {dialog === "Preview" && (
        <div className="preview">
          <button onClick={() => open("")}>Exit preview</button>
          <Drawing d={doc} />
        </div>
      )}
      {dialog === "History" && (
        <Modal title="Version history" close={() => open("")}>
          {versions.data?.map((v) => (
            <div className="title" key={v.revision}>
              <span>
                v{v.revision} · {time(v.ts, true)}
                <br />
                {v.author}
              </span>
              <button
                onClick={async () => {
                  const d = await api<Diagram>(
                    "mimics/" + doc.id + "?revision=" + v.revision,
                  );
                  change({ ...normalize(d), revision });
                  select([]);
                  open("");
                }}
              >
                Restore draft
              </button>
            </div>
          ))}
        </Modal>
      )}
    </div>
  );
}
