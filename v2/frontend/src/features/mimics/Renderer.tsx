import {
  memo,
  useMemo,
  type ReactNode,
  type PointerEvent,
  type Ref,
} from "react";
import { live } from "../../stores/live";
import { usePlant } from "../../hooks/plant";
import { Spark, stateOf, valueOf } from "../../components/UI";
import type { Widget, Diagram } from "../../types";
import { groups, route } from "./library";
import { Value } from "./Value";
import { Materials, Vessel, Thermal, Rotor, Valve } from "./Machinery";
const colors: Record<string, string> = {
  critical: "#ff5a60",
  warning: "#ffb547",
  normal: "#22d3ee",
};
type Events = {
  down?: (e: PointerEvent<SVGGElement>, w: Widget, handle?: string) => void;
};
export const ObjectView = memo(function ObjectView({
  w,
  from,
  to,
  selected,
  down,
  highlight,
  preview = false,
}: {
  w: Widget;
  from?: Widget;
  to?: Widget;
  selected?: boolean;
  highlight?: boolean;
  preview?: boolean;
} & Events) {
  const { map, detail } = usePlant();
  const id = w.tag_id || "",
    t = map[id];
  const x = live((s) => s.data[id]),
    online = live((s) => s.online);
  const fault = live((s) => s.data[w.fault || ""]),
    visible = live((s) => s.data[w.visible || ""]);
  if (
    !down &&
    w.visible &&
    online &&
    visible?.quality === "good" &&
    !visible.value
  )
    return null;
  const k = w.kind,
    reading = stateOf(x, online),
    badFault = w.fault && (!fault || fault.quality !== "good");
  const state = badFault ? "bad" : fault?.value ? "critical" : reading;
  const ok = !id || !!colors[state],
    valid = ok && state !== "critical";
  const on =
    valid &&
    (id
      ? (x?.value ?? 0) >= (t?.tag_type === "digital" ? 0.5 : 0.00001)
      : preview);
  const ratio =
    ok && t
      ? Math.min(
          1,
          Math.max(
            0,
            ((x?.value ?? 0) - t.min_value) / (t.max_value - t.min_value || 1),
          ),
        )
      : !id
        ? 0.6
        : 0;
  const motion = !!id && on && w.animate !== false && !preview;
  const isValve = groups.Valves.includes(k),
    pipe = groups.Piping.includes(k) && k !== "Direction arrow";
  const rotor = groups["Rotating equipment"].includes(k),
    machine =
      rotor ||
      k === "state" ||
      k === "Process consumer" ||
      k === "Steam boiler";
  const color = !ok
    ? "#8494a5"
    : id && state !== "normal"
      ? w.alarmColor || colors[state]
      : w.color ||
        (machine
          ? on
            ? "#38dc86"
            : "#8696a7"
          : isValve
            ? "#fbb042"
            : "#36cee9");
  const num = ok ? valueOf(x, t, w.decimals) : "—",
    unit = w.unit || t?.unit || "";
  const value = num + (unit ? " " + unit : ""),
    label = w.label || t?.name || "";
  const props = { k, ratio, on, color, motion, label, value, ok };
  const width = w.w,
    height = w.h;
  const path = pipe
    ? route(w, from, to)
        .map(([x, y], i) => (i ? "L" : "M") + (x - w.x) + " " + (y - w.y))
        .join(" ")
    : "";
  const draw = () => {
    if (pipe)
      return (
        <>
          <path
            d={path}
            stroke="#0a1015"
            strokeWidth="14"
            fill="none"
            strokeLinejoin="round"
          />
          <path
            d={path}
            stroke={color}
            strokeOpacity=".42"
            strokeWidth="10"
            fill="none"
            strokeLinejoin="round"
          />
          <path
            d={path}
            stroke={color}
            strokeWidth="5"
            fill="none"
            strokeLinejoin="round"
            opacity={on ? 1 : 0.23}
          />
          <path
            d={path}
            stroke="#e0faff"
            strokeWidth="2"
            strokeDasharray="12 25"
            fill="none"
            opacity={on ? 0.95 : 0.15}
            className={motion ? "flow" : ""}
          />
          {route(w, from, to)
            .slice(1)
            .map(([a, b], i) => {
              const [x, y] = route(w, from, to)[i];
              return Math.hypot(a - x, b - y) > 100 ? (
                <path
                  key={i}
                  transform={`translate(${(x + a) / 2 - w.x} ${(y + b) / 2 - w.y}) rotate(${(Math.atan2(b - y, a - x) * 180) / Math.PI})`}
                  d="M-6 -8L5 0L-6 8"
                  stroke={on ? "#edffff" : color}
                  strokeWidth="3"
                  fill="none"
                />
              ) : null;
            })}
        </>
      );
    if (groups["Tanks & vessels"].includes(k)) return <Vessel {...props} />;
    if (rotor) return <Rotor {...props} />;
    if (isValve) return <Valve {...props} />;
    if (groups["Thermal equipment"].includes(k)) return <Thermal {...props} />;
    if (k === "Direction arrow")
      return (
        <path
          d={`M0 ${height * 0.35}H${width * 0.65}V0L${width} ${height / 2}L${width * 0.65} ${height}V${height * 0.65}H0Z`}
          fill={color}
        />
      );
    if (k === "Mini trend chart")
      return (
        <svg width={width} height={height}>
          <Spark id={id} color={color} />
        </svg>
      );
    if (k === "text" || k === "readout" || k === "state") {
      const stateText = !id
        ? "Unbound"
        : !ok
          ? state
          : state === "critical" && id
            ? "Fault"
            : on
              ? "Running"
              : "Stopped";
      const isState = k === "state",
        numeric = k === "readout";
      const text = isState ? stateText : numeric ? value : label;
      const alert = id && ok && state !== "normal";
      return (
        <>
          {(isState || numeric) && (
            <rect
              width={width}
              height={height}
              rx="4"
              fill="#101922"
              stroke={alert || isState ? color : "#354558"}
              strokeOpacity={isState ? 0.48 : 1}
            />
          )}
          {isState && <circle cx="15" cy={height / 2} r="4" fill={color} />}
          <text
            x={width / 2 + (isState ? 6 : 0)}
            y={height * 0.5}
            dominantBaseline="central"
            textAnchor="middle"
            className={
              numeric
                ? "mono"
                : k === "text" && !w.color
                  ? "mimic-label"
                  : undefined
            }
            fontWeight={numeric ? 600 : 500}
            fontSize={Math.min(
              height * 0.74,
              width / (Math.max(2, text.length) * 0.64 + 1),
            )}
            fill={numeric || isState ? color : w.color || undefined}
          >
            {text}
          </text>
        </>
      );
    }
    if (k === "gauge" || k === "Analog gauge")
      return (
        <svg width={width} height={height} viewBox="0 0 130 112">
          <rect
            x="1"
            y="1"
            width="128"
            height="110"
            rx="4"
            fill="#17232e"
            stroke="#46596a"
          />
          <path
            d="M13 65A52 52 0 0 1 117 65"
            stroke="#43515f"
            strokeWidth="9"
            fill="none"
          />
          <path
            d="M13 65A52 52 0 0 1 117 65"
            stroke={color}
            strokeWidth="9"
            fill="none"
            strokeDasharray={ratio * 164 + " 164"}
          />
          {ok && (
            <path
              d="M65 65H17"
              stroke="#e4effa"
              strokeWidth="3"
              transform={`rotate(${ratio * 180} 65 65)`}
            />
          )}
          <circle cx="65" cy="65" r="5" fill={color} />
          <text
            x="65"
            y="86"
            textAnchor="middle"
            className="mono"
            fill={color}
            fontSize="16"
          >
            {value}
          </text>
          <text x="65" y="102" textAnchor="middle" fill="#b3bfcd" fontSize="11">
            {label}
          </text>
        </svg>
      );
    if (k === "Vertical level bar")
      return (
        <>
          <rect width={width} height={height} fill="#263442" />
          <rect
            y={height * (1 - ratio)}
            width={width}
            height={height * ratio}
            fill={color}
          />
        </>
      );
    if (
      [
        "indicator",
        "Alarm indicator",
        "Status lamp",
        "Horizontal progress bar",
        "bar",
      ].includes(k)
    )
      return (
        <>
          <rect
            width={width}
            height={height}
            fill="#14202b"
            stroke="#435260"
            rx="3"
          />
          <text
            x={width / 2}
            y={height * 0.33}
            fill="#dce7f2"
            fontSize={height * 0.22}
            textAnchor="middle"
          >
            {label}
          </text>
          <text
            x={width * 0.57}
            y={height * 0.72}
            fill={color}
            fontSize={height * 0.29}
            textAnchor="middle"
            className="mono"
          >
            {k === "Alarm indicator" ? state : value}
          </text>
          {k.toLowerCase().includes("bar") ? (
            <rect
              width={width * ratio}
              height={height * 0.1}
              y={height * 0.9}
              fill={color}
            />
          ) : (
            <circle
              cx={width * 0.13}
              cy={height * 0.62}
              r={height * 0.13}
              fill={on ? color : "#748799"}
            />
          )}
        </>
      );
    return (
      <svg width={width} height={height}>
        <Value name={label} value={num} color={color} unit={unit} />
      </svg>
    );
  };
  return (
    <g
      data-object={w.id}
      data-status={id ? state : undefined}
      transform={`translate(${w.x},${w.y}) rotate(${w.rotation || 0} ${width / 2} ${height / 2})`}
      onPointerDown={down ? (e) => down(e, w) : undefined}
      onClick={!down && id && !preview ? () => detail(id) : undefined}
      style={{
        cursor: down
          ? w.locked
            ? "not-allowed"
            : "move"
          : id && !preview
            ? "pointer"
            : undefined,
      }}
    >
      <title>
        {[w.equipment, label || k, id && value, id && state]
          .filter(Boolean)
          .join(" · ")}
      </title>
      {!pipe && <rect width={width} height={height} fill="transparent" />}
      <svg overflow="visible" width={width} height={height}>
        {draw()}
      </svg>
      {!pipe &&
        w.label &&
        w.showLabel !== false &&
        (rotor ||
          isValve ||
          groups["Tanks & vessels"].includes(k) ||
          (groups["Thermal equipment"].includes(k) &&
            k !== "Process consumer")) && (
          <text
            x={width / 2}
            y={height + 17}
            fontSize="14"
            textAnchor="middle"
            className="mimic-label"
          >
            {w.label}
          </text>
        )}
      {!ok && !pipe && k !== "state" && (
        <g>
          <rect width={width} height="19" fill="#374352" stroke="#9cabbe" />
          <text
            x={width / 2}
            y="14"
            textAnchor="middle"
            fill="white"
            fontSize="13"
          >
            {state.toUpperCase()}
          </text>
        </g>
      )}
      {(selected || highlight) && (
        <g>
          {pipe ? (
            <path
              d={path}
              stroke="#fff"
              strokeDasharray="4 4"
              fill="none"
              strokeWidth="2"
            />
          ) : (
            <rect
              x="-4"
              y="-4"
              width={width + 8}
              height={height + 8}
              stroke={highlight ? "#ffcf58" : "#22d3ee"}
              fill="none"
              strokeDasharray={highlight ? "7 4" : undefined}
              strokeWidth={highlight ? 4 : 2}
            />
          )}
          {selected && !w.locked && down && !from && (
            <>
              <rect
                x={width - 5}
                y={height - 5}
                width="12"
                height="12"
                fill="#22d3ee"
                cursor="nwse-resize"
                onPointerDown={(e) => down(e, w, "resize")}
              />
              <circle
                cx={width / 2}
                cy="-16"
                r="7"
                fill="#22d3ee"
                stroke="#141c24"
                cursor="grab"
                onPointerDown={(e) => down(e, w, "rotate")}
              />
            </>
          )}
        </g>
      )}
    </g>
  );
});
const SceneMaterials = memo(Materials);
export function Scene({
  doc,
  selected,
  down,
  grid,
  highlight,
  children,
  svgRef,
}: {
  doc: Diagram;
  selected?: string[];
  grid?: boolean;
  highlight?: string;
  children?: ReactNode;
  svgRef?: Ref<SVGSVGElement>;
} & Events) {
  const objects = useMemo(
    () => new Map(doc.widgets.map((w) => [w.id, w])),
    [doc.widgets],
  );
  return (
    <svg
      className="scene"
      data-testid="mimic-canvas"
      ref={svgRef}
      viewBox={`0 0 ${doc.bg_width} ${doc.bg_height}`}
      width="100%"
      height="100%"
      style={{ display: "block" }}
    >
      <SceneMaterials />
      {doc.background_url && (
        <image
          href={doc.background_url}
          width="100%"
          height="100%"
          opacity={1 - doc.bg_opacity}
          preserveAspectRatio="xMinYMin slice"
        />
      )}
      {grid && <rect width="100%" height="100%" fill="url(#mesh)" />}
      {doc.widgets.map((w) => (
        <ObjectView
          key={w.id}
          w={w}
          from={objects.get(w.start || "")}
          to={objects.get(w.end || "")}
          selected={selected?.includes(w.id)}
          highlight={!!highlight && w.tag_id === highlight}
          down={down}
        />
      ))}
      {children}
    </svg>
  );
}
