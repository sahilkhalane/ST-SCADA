import type { Preferences, User } from "../../types";
import { api, client } from "../../services/api";
export const defaults: Preferences = {
  theme: "dark",
  factory: "",
  landing: "dashboard",
  mimic: "",
  timezone: "",
  date: "dd MMM yyyy",
  clock: "24",
  precision: null,
  sidebar: "auto",
  layout: "process",
  trend: 15,
  density: "comfortable",
  notifications: true,
};
export function appearance(theme: string) {
  const root = document.documentElement;
  root.dataset.theme =
    theme === "system"
      ? matchMedia("(prefers-color-scheme: light)").matches
        ? "light"
        : "dark"
      : theme;
  localStorage.setItem("scada-theme", theme);
}
export async function preferences(prefs: Preferences) {
  const r = await api<User>("me/preferences", "PUT", prefs);
  client.setQueryData(["auth/me"], r);
}
export function brandAccent(color?: string) {
  const root = document.documentElement;
  root.style.removeProperty("--accent");
  root.style.removeProperty("--contrast");
  if (!color || !/^#[a-f\d]{6}$/i.test(color)) return;
  const [r, g, b] = color
    .slice(1)
    .match(/../g)!
    .map((x) => parseInt(x, 16));
  const light = root.dataset.theme === "light";
  const brightness = (r * 299 + g * 587 + b * 114) / 1000;
  const adapt = light ? brightness > 125 : brightness < 155;
  root.style.setProperty(
    "--accent",
    adapt
      ? "color-mix(in srgb, " +
          color +
          " 44%, " +
          (light ? "black" : "white") +
          ")"
      : color,
  );
  root.style.setProperty("--contrast", light ? "white" : "#061921");
}
