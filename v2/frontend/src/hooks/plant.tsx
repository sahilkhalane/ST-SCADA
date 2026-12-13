import { createContext, useContext, useEffect } from "react";
import type { Preferences, User, Tag, Site, Device, Listing } from "../types";
import { apply, empty, live } from "../stores/live";
import { client, api, scoped } from "../services/api";
import { DateTime } from "luxon";
type Plant = {
  user: User;
  root: boolean;
  can: (permission: string) => boolean;
  prefs: Preferences;
  engineer: boolean;
  site: Site;
  sites: Site[];
  tags: Tag[];
  devices: Device[];
  map: Record<string, Tag>;
  screens: Listing[];
  at: (path: string) => string;
  time: (ts?: string, full?: boolean) => string;
  select: (id: string) => void;
  detail: (id: string) => void;
  subscribe: (ids: string) => void;
};
export const Context = createContext<Plant | null>(null);
export function usePlant() {
  return useContext(Context)!;
}
export const format =
  (zone: string, prefs?: Preferences) =>
  (ts?: string, full = false) =>
    ts
      ? DateTime.fromMillis(Date.parse(ts))
          .setZone(prefs?.timezone || zone)
          .toFormat(
            (full ? (prefs?.date || "dd MMM yyyy") + ", " : "") +
              (prefs?.clock === "12" ? "hh:mm:ss a" : "HH:mm:ss"),
          )
      : "—";
export function useFeed(site: string, ids: string) {
  useEffect(() => {
    if (!site) return;
    if (site !== live.getState().site)
      live.setState(
        { ...empty, stats: undefined, last: undefined, site },
        true,
      );
    let closed = false,
      timer = 0,
      attempt = 0,
      last = Date.now(),
      ws: WebSocket;
    function start() {
      let seq = 0;
      last = Date.now();
      ws = new WebSocket(
        location.origin.replace(/^http/, "ws") +
          "/api/ws?site_id=" +
          encodeURIComponent(site) +
          "&ids=" +
          encodeURIComponent(ids),
      );
      ws.onmessage = (e) => {
        if (closed) return;
        const d = JSON.parse(e.data);
        last = Date.now();
        if (d.seq !== seq + 1 && d.type !== "snapshot") {
          ws.close();
          return;
        }
        attempt = 0;
        seq = d.seq;
        apply(d);
      };
      ws.onclose = () => {
        if (closed) return;
        live.setState({ online: false });
        void fetch("/api/auth/me")
          .then((r) => {
            if (r.status === 401) location.reload();
          })
          .catch(() => {});
        timer = window.setTimeout(start, Math.min(8000, 500 * 2 ** attempt++));
      };
    }
    start();
    const watch = setInterval(() => {
      if (Date.now() - last > 8500) {
        live.setState({ online: false });
        ws.close();
      }
    }, 1000);
    return () => {
      closed = true;
      clearTimeout(timer);
      clearInterval(watch);
      ws.close();
    };
  }, [site, ids]);
}
export function useSubscription(ids: string) {
  const { subscribe } = usePlant();
  useEffect(() => {
    subscribe(ids);
    return () => subscribe("");
  }, [ids, subscribe]);
}
export function useSparks(ids: string) {
  const { at, site, can } = usePlant();
  const online = live((s) => s.online);
  const allowed = ["dashboard", "trends", "designer", "mimics"].some((m) =>
    can(m + ".view"),
  );
  useEffect(() => {
    if (!ids || !site.id || !online || !allowed) return;
    let stop = false;
    api<{ id: string; points: (number | null)[] }[]>(
      at("sparks?ids=" + encodeURIComponent(ids)),
    )
      .then((r) => {
        if (stop) return;
        const history = { ...live.getState().history };
        for (const item of r)
          if ((history[item.id]?.length || 0) < item.points.length)
            history[item.id] = item.points.reverse();
        live.setState({ history });
      })
      .catch(() => {
        // Keep the last sparkline while offline. A fresh socket snapshot restarts this effect.
      });
    return () => {
      stop = true;
    };
  }, [ids, site.id, online, allowed]);
}
