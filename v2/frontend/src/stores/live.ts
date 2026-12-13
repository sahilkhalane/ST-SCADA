import { create } from "zustand";
import type { Reading, Stat } from "../types";
export type Feed = {
  site: string;
  online: boolean;
  data: Record<string, Reading>;
  history: Record<string, (number | null)[]>;
  stats?: Stat;
  last?: string;
};
export const empty: Feed = { site: "", online: false, data: {}, history: {} };
export const live = create<Feed>(() => empty);
export function apply(msg: {
  values: Reading[];
  removed: string[];
  summary: Stat;
  type: string;
}) {
  const old = live.getState();
  const data = msg.type === "snapshot" ? {} : { ...old.data };
  const history = { ...old.history };
  let last = old.last;
  for (const x of msg.values) {
    data[x.id] = x;
    if (x.ts && (!last || Date.parse(x.ts) > Date.parse(last))) last = x.ts;
    if (x.ts !== old.data[x.id]?.ts)
      history[x.id] = [
        ...(history[x.id] || []).slice(-59),
        x.quality === "good" ? x.value : null,
      ];
  }
  for (const id of msg.removed) {
    delete data[id];
    delete history[id];
  }
  live.setState({ data, history, online: true, stats: msg.summary, last });
}
