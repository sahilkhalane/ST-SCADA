import { useId, type ReactNode } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import {
  X,
  Maximize,
  Radio,
  OctagonAlert,
  AlertTriangle,
  CheckCircle2,
  Unplug,
} from "lucide-react";
import type { Reading, Tag } from "../types";
import { live } from "../stores/live";
export function Modal({
  title,
  close,
  children,
  wide = false,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <Dialog.Root
      open
      onOpenChange={(x) => {
        if (!x) close();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="shade" />
        <Dialog.Content
          aria-describedby={undefined}
          className={"modal " + (wide ? "wide" : "")}
        >
          <Dialog.Title>
            {title}
            <Dialog.Close aria-label="Close" className="ghost">
              <X />
            </Dialog.Close>
          </Dialog.Title>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
export function Title({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="title">
      <h1>{title}</h1>
      <div className="tools">{children}</div>
    </div>
  );
}
export function Fullscreen() {
  return (
    <button
      className="icon"
      aria-label="Fullscreen"
      title="Fullscreen"
      onClick={() =>
        document.fullscreenElement
          ? document.exitFullscreen()
          : document.documentElement.requestFullscreen()
      }
    >
      <Maximize />
    </button>
  );
}
export function Status({ state }: { state: string }) {
  const Icon =
    state === "critical"
      ? OctagonAlert
      : state === "warning"
        ? AlertTriangle
        : ["normal", "online", "good", "running"].includes(state)
          ? CheckCircle2
          : state === "live"
            ? Radio
            : Unplug;
  return (
    <span className={"badge " + state}>
      <Icon size={13} />
      {state}
    </span>
  );
}
export const stateOf = (x: Reading | undefined, online: boolean) =>
  !online
    ? "disconnected"
    : !x
      ? "offline"
      : x.quality !== "good"
        ? x.quality
        : x.status;
export const valueOf = (x: Reading | undefined, t?: Tag, decimals?: number) =>
  x?.value == null
    ? "—"
    : t?.tag_type === "digital"
      ? x.value >= 0.5
        ? "ON"
        : "OFF"
      : x.value.toFixed(decimals ?? t?.precision ?? 2);
export function Spark({
  id,
  color = "currentColor",
}: {
  id: string;
  color?: string;
}) {
  const points = live((s) => s.history[id]) || [];
  const uid = useId();
  const data = points.filter((x) => x != null) as number[];
  const min = Math.min(...data),
    max = Math.max(...data);
  const xy = points.map((v, i) =>
    v === null
      ? ""
      : (100 * i) / (points.length - 1) +
        "," +
        (max === min ? 19 : 32 - ((v - min) * 26) / (max - min)),
  );
  return (
    <svg
      viewBox="0 0 100 40"
      width="100%"
      height="100%"
      preserveAspectRatio="none"
      aria-label="Recent history"
    >
      <defs>
        <linearGradient id={uid} x1="0" x2="0" y1="0" y2="1">
          <stop stopColor={color} stopOpacity=".24" />
          <stop offset="1" stopColor={color} stopOpacity=".01" />
        </linearGradient>
      </defs>
      {points.length > 1 &&
        xy.map((pt, i) =>
          pt && (!i || !xy[i - 1]) ? (
            <g key={i}>
              {(() => {
                const segment = xy
                  .slice(i)
                  .join("|")
                  .split("||")[0]
                  .split("|")
                  .filter(Boolean);
                return (
                  <>
                    <polygon
                      fill={"url(#" + uid + ")"}
                      points={
                        segment[0].split(",")[0] +
                        ",40 " +
                        segment.join(" ") +
                        " " +
                        segment.at(-1)!.split(",")[0] +
                        ",40"
                      }
                    />
                    <polyline
                      fill="none"
                      stroke={color}
                      strokeWidth="1.6"
                      vectorEffect="non-scaling-stroke"
                      points={segment.join(" ")}
                    />
                  </>
                );
              })()}
            </g>
          ) : null,
        )}
    </svg>
  );
}
