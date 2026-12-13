import React from "react";
import { createRoot } from "react-dom/client";
import { flushSync } from "react-dom";
import { Value } from "../src/features/mimics/Value";
const root = createRoot(document.querySelector("main")!);
const ids = Array.from({ length: 150 }, (_, i) => "tag" + i);
const socket = new WebSocket(
  "ws://" + location.host + "/api/ws?site_id=load&ids=" + ids.join(","),
);
const perf = {
  commits: [] as number[],
  times: [] as number[],
  gaps: 0,
  last: 0,
  status: "starting",
  seq: 0,
};
Object.assign(window, { perf });
socket.onclose = () => (perf.status = "closed");
socket.onmessage = ({ data }) => {
  const { values, seq } = JSON.parse(data);
  if (seq !== ++perf.seq) perf.gaps++;
  if (!values.length) return;
  perf.status = "ready";
  const ts = Date.parse(values[0].ts);
  if (!ts || ts === perf.last) return;
  perf.last = ts;
  flushSync(() =>
    root.render(
      <svg width="1500" height="900" style={{ background: "#11161c" }}>
        {values.map((x: { id: string; value: number }, i: number) => (
          <svg
            key={x.id}
            x={(i % 10) * 150}
            y={Math.floor(i / 10) * 60}
            width={150}
            height={56}
          >
            <Value
              name={x.id}
              color="#22d3ee"
              value={x.value.toFixed(2)}
              unit="bar"
            />
          </svg>
        ))}
      </svg>,
    ),
  );
  perf.commits.push(Date.now() - ts);
  requestAnimationFrame(() =>
    requestAnimationFrame(() => perf.times.push(Date.now() - ts)),
  );
};
