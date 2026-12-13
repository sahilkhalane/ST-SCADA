import { useState } from "react";
import {
  UserRound,
  Settings2,
  Palette,
  Bell,
  KeyRound,
  Monitor,
  BookOpen,
  Moon,
  Sun,
  MonitorCog,
} from "lucide-react";
import { toast } from "sonner";
import { usePlant } from "../../hooks/plant";
import { api, client, query, scoped } from "../../services/api";
import { Modal } from "../../components/UI";
import { Picture, Sessions, label } from "./Common";
import { preferences, appearance } from "./preferences";
import type { Listing, User, Preferences } from "../../types";
import Authenticator from "../operations/Authenticator";
export const panels = [
  ["My Profile", UserRound],
  ["Personal Settings", Settings2],
  ["Appearance", Palette],
  ["Notifications", Bell],
  ["Security", KeyRound],
  ["Active Sessions", Monitor],
  ["Help and Documentation", BookOpen],
] as const;
const landing =
  "dashboard mimics designer alarms trends reports devices tags ingestion sites users roles settings audit".split(
    " ",
  );
export default function Profile({
  which,
  close,
}: {
  which: string;
  close: () => void;
}) {
  const { user, prefs, sites, can, select, site, time } = usePlant();
  const [d, set] = useState(prefs),
    [photo, picture] = useState(user.picture || "");
  const update = (v: Partial<Preferences>) => set({ ...d, ...v });
  const list = query<Listing[]>(
    d.factory && can("mimics.view")
      ? scoped("mimics?runtime=true", d.factory)
      : "",
  ).data;
  const choice = (
    title: string,
    key: keyof Preferences,
    items: (string | number)[],
  ) => (
    <label>
      {title}
      <select
        value={String(d[key] ?? "")}
        onChange={(e) =>
          update({
            [key]:
              key === "trend" || key === "precision"
                ? e.target.value === ""
                  ? null
                  : +e.target.value
                : e.target.value,
          })
        }
      >
        {items.map((v) => (
          <option key={v} value={v}>
            {key === "trend"
              ? v + " min"
              : key === "clock"
                ? v + " hour"
                : key === "date"
                  ? v
                  : key === "precision" && v === ""
                    ? "Instrument default"
                    : label(String(v))}
          </option>
        ))}
      </select>
    </label>
  );
  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    if (which === "My Profile")
      client.setQueryData(
        ["auth/me"],
        await api<User>("me/profile", "PUT", { ...body, picture: photo }),
      );
    else if (which === "Security") {
      if (body.password !== body.confirm) {
        toast.error("Passwords must match");
        return;
      }
      await api("me/password", "PUT", body);
    } else {
      if (
        which === "Personal Settings" &&
        (d.layout !== prefs.layout || d.mimic !== prefs.mimic)
      ) {
        d.dashboards = Object.fromEntries(
          Object.entries(d.dashboards || {}).map(([k, v]) => [
            k,
            {
              ...v,
              layout: d.layout !== prefs.layout ? undefined : v.layout,
              screen:
                k === d.factory && d.mimic !== prefs.mimic
                  ? undefined
                  : v.screen,
            },
          ]),
        );
      }
      await preferences(d);
      if (d.factory && d.factory !== site.id && which === "Personal Settings")
        select(d.factory);
    }
    toast.success("Changes saved");
    close();
  }
  return (
    <Modal
      title={which}
      close={close}
      wide={which === "Personal Settings" || which === "Active Sessions"}
    >
      {which === "Active Sessions" ? (
        <Sessions />
      ) : which === "Help and Documentation" ? (
        <div className="help">
          <h3>Monitoring</h3>
          <p>
            Choose a factory in the header. Select a measurement to inspect its
            quality and history. Disconnected or stale values are unsuitable for
            operational decisions.
          </p>
          <h3>Mimic screens</h3>
          <p>
            Open a published screen and use Fit or Fullscreen. In the designer,
            bind equipment to tags, preview the draft and publish when ready.
          </p>
          <h3>Alarms and security</h3>
          <p>
            Use Alarms to inspect a transition and enter an acknowledgement
            note. Acknowledging records your response and does not change
            equipment. Review signed-in devices under Active Sessions.
          </p>
          <small>ST-SCADA 2.0 · Steam Tech Controls Pvt. Ltd.</small>
        </div>
      ) : (
        <form onSubmit={save}>
          {which === "My Profile" && (
            <>
              <Picture src={photo} name={user.name} change={picture} />
              <label>
                Full name
                <input name="name" required defaultValue={user.name} />
              </label>
              <label>
                Mobile number
                <input type="tel" name="mobile" defaultValue={user.mobile} />
              </label>
              <dl>
                {[
                  ["Email", user.email],
                  ["Role", user.role_label],
                  ["Employee ID", user.employee_id],
                  ["Department", user.department],
                  ["Designation", user.designation],
                  ["Last login", time(user.last_login, true)],
                ].map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>{v || "—"}</dd>
                  </div>
                ))}
              </dl>
            </>
          )}
          {which === "Personal Settings" && (
            <div className="formgrid">
              <label>
                Default factory
                <select
                  value={d.factory}
                  onChange={(e) =>
                    update({ factory: e.target.value, mimic: "" })
                  }
                >
                  <option value="">First available</option>
                  {sites.map((s) => (
                    <option value={s.id} key={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </label>
              {choice(
                "Default landing page",
                "landing",
                landing.filter((k) => can(k + ".view")),
              )}
              <label>
                Default mimic screen
                <select
                  value={d.mimic}
                  disabled={!d.factory || !can("mimics.view")}
                  onChange={(e) => update({ mimic: e.target.value })}
                >
                  <option value="">Factory default</option>
                  {list?.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Timezone
                <input
                  list="zones"
                  value={d.timezone}
                  placeholder="Factory timezone"
                  onChange={(e) => update({ timezone: e.target.value })}
                />
                <datalist id="zones">
                  {[
                    "UTC",
                    "Asia/Kolkata",
                    ...Intl.supportedValuesOf("timeZone"),
                  ].map((z) => (
                    <option key={z}>{z}</option>
                  ))}
                </datalist>
              </label>
              {choice("Date format", "date", [
                "dd MMM yyyy",
                "dd/MM/yyyy",
                "MM/dd/yyyy",
                "yyyy-MM-dd",
              ])}
              {choice("Clock", "clock", ["24", "12"])}
              {choice("Numerical precision", "precision", [
                "",
                0,
                1,
                2,
                3,
                4,
                5,
                6,
              ])}
              {choice("Sidebar", "sidebar", ["auto", "expanded", "collapsed"])}
              {choice("Dashboard layout", "layout", [
                "process",
                "cards",
                "table",
              ])}
              {choice(
                "Default trend duration",
                "trend",
                [5, 15, 60, 240, 720, 1440],
              )}
              {choice("Table density", "density", ["comfortable", "compact"])}
            </div>
          )}
          {which === "Security" && (
            <>
              <p>Changing your password signs out other sessions.</p>
              {["current", "password", "confirm"].map((k, i) => (
                <label key={k}>
                  {["Current password", "New password", "Confirm password"][i]}
                  <input
                    type="password"
                    name={k}
                    required
                    autoComplete={i ? "new-password" : "current-password"}
                    minLength={i ? 10 : 1}
                  />
                </label>
              ))}
            </>
          )}
          {which === "Notifications" && (
            <>
              <label className="check">
                <input
                  type="checkbox"
                  checked={d.notifications}
                  onChange={(e) => update({ notifications: e.target.checked })}
                />
                Show the header alarm indicator and count
              </label>
              <p>The alarm strip remains visible for authorized operators.</p>
            </>
          )}
          {which === "Appearance" && (
            <>
              <div className="appearance">
                {(
                  [
                    ["dark", "Dark Mode", Moon],
                    ["light", "Light Mode", Sun],
                    ["system", "Follow System", MonitorCog],
                  ] as const
                ).map(([theme, title, Icon]) => (
                  <button
                    type="button"
                    key={theme}
                    aria-pressed={prefs.theme === theme}
                    onClick={async () => {
                      appearance(theme);
                      try {
                        await preferences({ ...prefs, theme });
                        toast.success("Appearance saved");
                      } catch {
                        appearance(prefs.theme);
                      }
                    }}
                  >
                    <Icon />
                    {title}
                  </button>
                ))}
              </div>
              <p>
                Your selection applies immediately and follows your account
                across devices.
              </p>
            </>
          )}
          {which !== "Appearance" && (
            <div className="tools mt-4">
              <div className="grow" />
              <button type="button" onClick={close}>
                Cancel
              </button>
              <button className="primary">Save changes</button>
            </div>
          )}
        </form>
      )}
      {which === "Security" && <Authenticator />}
    </Modal>
  );
}
