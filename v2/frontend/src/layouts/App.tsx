import {
  useState,
  useLayoutEffect,
  useMemo,
  lazy,
  Suspense,
  useEffect,
  useCallback,
} from "react";
import {
  Routes,
  Route,
  NavLink,
  useNavigate,
  useLocation,
  Link,
  Navigate,
} from "react-router-dom";
import {
  LayoutDashboard,
  ShieldCheck,
  SunMoon,
  Network,
  Bell,
  ChartNoAxesCombined,
  FileChartColumn,
  PenTool,
  Cpu,
  Tags,
  RadioTower,
  Factory,
  Users,
  Settings,
  ScrollText,
  PanelLeft,
  ChevronDown,
  LogOut,
  FlaskConical,
  Menu,
  Signal,
  AlertTriangle,
  Clock3,
  OctagonAlert,
  Radio,
  Server,
  ArrowRight,
  SquareActivity,
  MapPin,
} from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { Button } from "../components/ui/button";
import { api, client, scoped, query } from "../services/api";
import { live, empty } from "../stores/live";
import type { User, Site, Tag, Device, Listing, Alarm } from "../types";
import { Context, format, useFeed, usePlant } from "../hooks/plant";
import Dashboard, { Detail } from "../features/dashboard/Dashboard";
import Alarms from "../features/alarms/Alarms";
import {
  Rotor,
  Thermal,
  Vessel,
  Materials,
} from "../features/mimics/Machinery";
const Trends = lazy(() => import("../features/trends/Trends"));
const Reports = lazy(() => import("../features/reports/Reports"));
const System = lazy(() => import("../features/operations/System"));
const Audit = lazy(() => import("../features/operations/Audit"));
const Config = lazy(() => import("../features/devices/Config"));
const Gateway = lazy(() => import("../features/ingestion/Gateway"));
const Designer = lazy(() => import("../features/mimics/Designer"));
const Mimics = lazy(() => import("../features/mimics/Mimics"));
import Profile, { panels } from "../features/users/Profile";
import {
  defaults,
  appearance,
  preferences,
  brandAccent,
} from "../features/users/preferences";
const Directory = lazy(() => import("../features/users/Users"));
const Roles = lazy(() => import("../features/users/Roles"));
const Organizations = lazy(() => import("../features/sites/Organizations"));
const sections = [
  [
    ["dashboard", "Overview", LayoutDashboard],
    ["mimics", "Mimic Screens", Network],
    ["alarms", "Alarms", Bell],
    ["trends", "Trends", ChartNoAxesCombined],
    ["reports", "Reports", FileChartColumn],
  ],
  [
    ["designer", "Mimic Designer", PenTool],
    ["devices", "Devices", Cpu],
    ["tags", "Tags", Tags],
    ["ingestion", "Gateway Ingestion", RadioTower],
  ],
  [
    ["sites", "Customers & Sites", Factory],
    ["users", "Users", Users],
    ["roles", "Roles & Permissions", ShieldCheck],
    ["settings", "System Settings", Settings],
    ["audit", "Audit Logs", ScrollText],
  ],
] as const;
function Brand({ logo, title }: { logo?: string; title?: string }) {
  return (
    <div className={"brand" + (logo ? " customBrand" : "")}>
      <div>
        <img alt="Steam Tech Controls" src={logo || "/st-logo.png"} />
      </div>
      <strong>{title || "ST-SCADA"}</strong>
      <small>2.0</small>
    </div>
  );
}
const credentials = z.object({ email: z.email(), password: z.string().min(1) });
function Login() {
  const {
    register,
    handleSubmit,
    formState: { isSubmitting, errors },
  } = useForm<z.infer<typeof credentials>>({
    resolver: zodResolver(credentials),
  });
  const [otp, askOTP] = useState(false),
    [replace, askReplace] = useState(false),
    [code, setCode] = useState(""),
    [replacement, setPassword] = useState("");
  const graphics = {
    ratio: 0.67,
    on: true,
    color: "#45dbde",
    label: "",
    motion: false,
    value: "67 %",
    ok: true,
  };
  return (
    <div className="login">
      <section>
        <Brand />
        <div className="blueprint">
          <div className="eyebrow">Steam Tech Controls Pvt. Ltd.</div>
          <h1>Industrial monitoring</h1>
          <svg viewBox="0 0 720 360">
            <Materials />
            <rect width="720" height="360" fill="url(#mesh)" />
            <path
              d="M145 200H420M615 140H675V315H100V270"
              stroke="#476b7f"
              strokeWidth="8"
              fill="none"
            />
            <path
              d="M145 200H420M615 140H675V315H100V270"
              stroke="#5fe6f2"
              strokeWidth="2"
              strokeDasharray="14 12"
              fill="none"
            />
            <svg x="22" y="70" width="160" height="218">
              <Vessel {...graphics} k="Feedwater tank" />
            </svg>
            <svg x="240" y="152" width="96" height="96">
              <Rotor {...graphics} k="Water pump" />
            </svg>
            <svg x="410" y="80" width="234" height="208">
              <Thermal {...graphics} k="Steam boiler" />
            </svg>
            <svg x="433" y="34" width="190" height="55">
              <Vessel {...graphics} k="Boiler drum" />
            </svg>
          </svg>
        </div>
        <small>ST-SCADA 2.0 &nbsp; / &nbsp; Monitoring only</small>
      </section>
      <form
        onSubmit={handleSubmit(async (input) => {
          try {
            const result = await api<{ user: User; challenge?: string }>(
              "auth/login",
              "POST",
              { ...input, code, replacement },
            );
            if (result.challenge === "otp") {
              askOTP(true);
              return;
            }
            if (result.challenge === "replace") {
              askReplace(true);
              return;
            }
            client.removeQueries({
              predicate: (q) => q.queryKey[0] !== "auth/me",
            });
            live.setState(empty, true);
            client.setQueryData(["auth/me"], result.user);
          } catch {}
        })}
      >
        <Brand />
        <button
          type="button"
          className="ghost loginMode"
          title="Switch appearance"
          onClick={() =>
            appearance(
              document.documentElement.dataset.theme === "light"
                ? "dark"
                : "light",
            )
          }
        >
          <SunMoon />
        </button>
        <h1>Operator sign in</h1>
        <p>Use your assigned Steam Tech Controls account.</p>
        <label>
          Email address
          <input
            {...register("email")}
            type="email"
            required
            autoComplete="username"
          />
        </label>
        <label>
          Password
          <input
            {...register("password")}
            type="password"
            required
            autoComplete="current-password"
          />
        </label>
        {replace && (
          <label>
            Choose a new password
            <input
              type="password"
              autoComplete="new-password"
              value={replacement}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>
        )}
        {otp && (
          <label>
            Authenticator code
            <input
              autoComplete="one-time-code"
              pattern="[0-9]{6}"
              inputMode="numeric"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              required
            />
          </label>
        )}
        {errors.email && <p>Enter a valid email address</p>}
        <Button disabled={isSubmitting}>
          Sign in <ArrowRight />
        </Button>
      </form>
    </div>
  );
}
export function App() {
  const account = query<User>("auth/me", 15000);
  useEffect(() => {
    if (
      account.data &&
      account.isError &&
      account.error.message === "Sign in required"
    )
      location.reload();
  }, [account.isError, account.data, account.error]);
  const sites = query<Site[]>(account.data ? "sites" : "", 30000);
  if (account.isLoading || sites.isLoading)
    return <div className="empty">Connecting to ST-SCADA…</div>;
  if (!account.data) return <Login />;
  if (!sites.data)
    return (
      <div className="empty">
        Could not load factories.{" "}
        <button onClick={() => sites.refetch()}>Retry</button>
      </div>
    );
  return <Shell user={account.data} sites={sites.data} />;
}
function Shell({ user, sites }: { user: User; sites: Site[] }) {
  const prefs = useMemo(
    () => ({ ...defaults, ...user.preferences }),
    [user.preferences],
  );
  const can = useCallback((k: string) => user.permissions.includes(k), [user]);
  const appDefaults = query<{ application: string }>("defaults").data;
  const root = ["super_admin", "admin"].includes(user.role),
    engineer = can("designer.view") && can("designer.edit");
  const visible = (k: string) =>
    k === "settings"
      ? root
      : can(k + ".view") || (k === "sites" && can("customers.view"));
  const start = visible(prefs.landing)
    ? prefs.landing
    : sections.flat().find(([k]) => visible(k))?.[0];
  const [id, setId] = useState(
    prefs.factory || sessionStorage.getItem("site-" + user.id) || "",
  );
  const [profile, showProfile] = useState("");
  const canStream = [
    "dashboard",
    "mimics",
    "designer",
    "trends",
    "devices",
    "tags",
    "alarms",
  ].some(visible);
  const siteKey = "site-" + user.id;
  const site: Site = sites.find((x) => x.id === id) ||
    sites[0] || {
      id: "",
      name: "No site assigned",
      timezone: "UTC",
      customer: "",
      branding: "",
      scenario: "",
      simulator_enabled: false,
      location: "",
    };
  const at = useCallback(
    (r: string) => (site.id ? scoped(r, site.id) : ""),
    [site.id],
  );
  const monitor = query<{ tags: Tag[]; devices: Device[] }>(
    canStream || visible("reports") || visible("ingestion")
      ? at("monitor")
      : "",
  ).data;
  const configTags = query<Tag[]>(can("tags.view") ? at("tags") : "").data;
  const tags = useMemo(
    () =>
      (configTags || monitor?.tags || []).map((t) =>
        prefs.precision == null ? t : { ...t, precision: prefs.precision },
      ),
    [configTags, monitor, prefs.precision],
  );
  const devices =
    query<Device[]>(can("devices.view") ? at("devices") : "").data ||
    monitor?.devices ||
    [];
  const screens =
    query<Listing[]>(can("mimics.view") ? at("mimics?runtime=true") : "")
      .data || [];
  useLayoutEffect(() => {
    const update = () => {
      appearance(prefs.theme);
      brandAccent(site.accent);
      document.documentElement.dataset.density = prefs.density;
    };
    update();
    const media = matchMedia("(prefers-color-scheme: light)");
    media.addEventListener("change", update);
    return () => {
      media.removeEventListener("change", update);
      brandAccent();
    };
  }, [prefs.theme, prefs.density, site.accent]);
  const landing =
    start === "mimics" &&
    prefs.mimic &&
    prefs.factory === site.id &&
    screens.some((m) => m.id === prefs.mimic)
      ? "mimics/view/" + prefs.mimic
      : start;
  const [tag, detail] = useState("");
  const [ids, subscribe] = useState("");
  const collapsed =
    prefs.sidebar === "auto" ? undefined : prefs.sidebar === "collapsed";
  const [drawer, setDrawer] = useState(false);
  const [menu, setMenu] = useState(false);
  useEffect(() => {
    if (!menu) return;
    const click = (e: PointerEvent) => {
      if (!(e.target as HTMLElement).closest(".profile,.profilemenu"))
        setMenu(false);
    };
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenu(false);
    };
    document.addEventListener("pointerdown", click);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", click);
      document.removeEventListener("keydown", key);
    };
  }, [menu]);
  const { pathname } = useLocation(),
    nav = useNavigate();
  const select = useCallback(
    (i: string) => {
      sessionStorage.setItem(siteKey, i);
      setId(i);
      detail("");
      if (pathname.startsWith("/mimics/")) nav("/mimics");
    },
    [pathname, siteKey],
  );
  const value = useMemo(
    () => ({
      user,
      site,
      sites,
      at,
      tags,
      devices,
      screens,
      engineer,
      root,
      can,
      prefs,
      map: Object.fromEntries(tags.map((t) => [t.id, t])),
      time: format(site.timezone, prefs),
      detail,
      select,
      subscribe,
    }),
    [tags, devices, screens, site, user, sites, at, select],
  );
  useFeed(canStream ? site.id : "", ids);
  const count = live((s) => s.stats?.active_alarms);
  const runtime = pathname.startsWith("/mimics/view");
  const editing = pathname.startsWith("/mimics/edit");
  const page = runtime
    ? "mimics"
    : editing
      ? "designer"
      : pathname.split("/")[1] || "dashboard";
  useEffect(() => {
    setDrawer(false);
    setMenu(false);
    document.title =
      (sections.flat().find((s) => s[0] === page)?.[1] || "Overview") +
      " · ST-SCADA 2.0";
  }, [pathname, page]);
  const logout = async () => {
    await api("auth/logout", "POST");
    client.clear();
    live.setState(empty, true);
    nav("/login");
    location.reload();
  };
  const toggle = () => {
    const next = !(collapsed ?? editing);
    void preferences({ ...prefs, sidebar: next ? "collapsed" : "expanded" });
    setDrawer((x) => !x && window.innerWidth <= 800);
  };
  return (
    <Context.Provider value={value}>
      <div
        className={
          "shell " +
          ((collapsed ?? editing) ? "collapsed " : "") +
          (drawer ? "open " : "") +
          (runtime ? "runtime" : "")
        }
      >
        {drawer && <div className="shade" onClick={() => setDrawer(false)} />}
        <aside>
          <Brand logo={site.customer_logo} title={appDefaults?.application} />
          <nav>
            {sections.map(
              (group, i) =>
                group.some(([k]) => visible(k)) && (
                  <div key={i}>
                    <h3>
                      {["Monitoring", "Engineering", "Administration"][i]}
                    </h3>
                    {group.map(
                      ([path, label, Icon]) =>
                        visible(path) && (
                          <NavLink
                            key={path}
                            to={"/" + path}
                            title={label}
                            className={page === path ? "active" : ""}
                          >
                            <Icon />
                            <span>{label}</span>
                            {path === "alarms" && !!count && <b>{count}</b>}
                          </NavLink>
                        ),
                    )}
                  </div>
                ),
            )}
          </nav>
          <button
            className="collapse ghost"
            onClick={toggle}
            title="Toggle navigation"
          >
            <PanelLeft />
            <span>Collapse menu</span>
          </button>
        </aside>
        <header>
          <button
            className="mobile ghost"
            onClick={() => setDrawer(true)}
            aria-label="Menu"
          >
            <Menu />
          </button>
          <div className="factory">
            {site.logo ? (
              <img className="logo" src={site.logo} alt="" />
            ) : (
              <Factory />
            )}
            <div>
              <small>{site.branding || site.customer}</small>
              <strong>{site.name}</strong>
            </div>
            <ChevronDown size={14} />
            <select
              aria-label="Factory"
              value={site.id}
              onChange={(e) => select(e.target.value)}
            >
              {sites.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.customer} · {s.name}
                </option>
              ))}
            </select>
          </div>
          <div className="screen-name">
            {sections.flat().find((s) => s[0] === page)?.[1]}
          </div>
          <div className="grow" />
          <Connection />
          <Clock />
          {can("alarms.view") && prefs.notifications && (
            <Link to="/alarms" aria-label="Notifications" className="bell">
              <Bell />
              {!!count && <b>{count}</b>}
            </Link>
          )}
          <button
            aria-label="Account menu"
            className="profile ghost"
            onClick={() => setMenu(!menu)}
          >
            {user.picture ? (
              <img className="avatar" alt="" src={user.picture} />
            ) : (
              <b>
                {user.name
                  .split(" ")
                  .slice(0, 2)
                  .map((x) => x[0])
                  .join("")}
              </b>
            )}
            <span>
              {user.name}
              <small>{user.role_label}</small>
            </span>
            <ChevronDown size={14} />
          </button>
          {menu && (
            <div className="profilemenu">
              <p>{user.email}</p>
              {panels.map(([name, Icon]) => (
                <button
                  className="ghost"
                  key={name}
                  onClick={() => {
                    setMenu(false);
                    showProfile(name);
                  }}
                >
                  <Icon />
                  {name}
                </button>
              ))}
              <button onClick={logout}>
                <LogOut />
                Sign out
              </button>
            </div>
          )}
        </header>
        <main
          key={
            site.id +
            pathname +
            (page === "dashboard" ? prefs.layout + prefs.mimic : "")
          }
        >
          <Suspense fallback={<div className="empty">Loading screen…</div>}>
            {!site.id &&
            !["users", "roles", "sites", "audit", "settings", "login"].includes(
              page,
            ) ? (
              <div className="empty">
                No factory assigned.{" "}
                {root && <Link to="/sites">Add a factory</Link>}
              </div>
            ) : !start ? (
              <div className="empty">
                No modules assigned. Contact your administrator.
              </div>
            ) : (
              <Routes>
                {visible("dashboard") && (
                  <Route path="dashboard" element={<Dashboard />} />
                )}
                {visible("alarms") && (
                  <Route path="alarms" element={<Alarms />} />
                )}
                {visible("trends") && (
                  <Route path="trends" element={<Trends />} />
                )}
                {visible("reports") && (
                  <Route path="reports" element={<Reports />} />
                )}
                {visible("mimics") && (
                  <Route path="mimics" element={<Mimics />} />
                )}
                {visible("mimics") && (
                  <Route path="mimics/view/:id" element={<Mimics />} />
                )}
                {visible("designer") && (
                  <Route path="designer" element={<Mimics design />} />
                )}
                {engineer && (
                  <Route path="mimics/edit/:id" element={<Designer />} />
                )}
                {visible("ingestion") && (
                  <Route path="ingestion" element={<Gateway />} />
                )}
                {visible("sites") && (
                  <Route path="sites" element={<Organizations />} />
                )}
                {visible("users") && (
                  <Route path="users" element={<Directory />} />
                )}
                {visible("roles") && <Route path="roles" element={<Roles />} />}
                {visible("settings") && (
                  <Route path="settings" element={<System />} />
                )}
                {visible("audit") && <Route path="audit" element={<Audit />} />}
                {["devices", "tags"].filter(visible).map((k) => (
                  <Route key={k} path={k} element={<Config kind={k} />} />
                ))}
                <Route
                  path="*"
                  element={
                    start === "mimics" &&
                    prefs.mimic &&
                    !screens.length &&
                    site.id &&
                    client.getQueryState([at("mimics?runtime=true")])
                      ?.status === "pending" ? null : (
                      <Navigate to={"/" + landing} replace />
                    )
                  }
                />
              </Routes>
            )}
          </Suspense>
        </main>
        {profile && <Profile which={profile} close={() => showProfile("")} />}
        <Footer />
        {tag && value.map[tag] && (
          <Detail tag={value.map[tag]} close={() => detail("")} />
        )}
      </div>
    </Context.Provider>
  );
}
function Connection() {
  const { site, can } = usePlant();
  const online = live((s) => s.online),
    sim = live((s) => s.stats?.simulator_enabled ?? site.simulator_enabled);
  const badge = (
    <span className="sim">
      <FlaskConical size={14} />
      Simulation
    </span>
  );
  return (
    <>
      {sim &&
        (can("ingestion.view") ? <Link to="/ingestion">{badge}</Link> : badge)}
      <span className={"connection " + (online ? "good" : "critical")}>
        <i />
        {online ? "Connected" : "Disconnected"}
      </span>
    </>
  );
}
function Clock() {
  const { time } = usePlant();
  const [tick, set] = useState(Date.now());
  useEffect(() => {
    const i = setInterval(() => set(Date.now()), 1000);
    return () => clearInterval(i);
  }, []);
  return (
    <time>{time(new Date(tick).toISOString(), true).replace(",", "  · ")}</time>
  );
}
function Footer() {
  const { time, site, at, can } = usePlant();
  const online = live((s) => s.online),
    stats = live((s) => s.stats),
    last = live((s) => s.last);
  const active =
    query<Alarm[]>(
      can("alarms.view") ? at("alarms?active_only=true") : "",
      3000,
    ).data || [];
  const a = active.find((x) => x.severity === "critical") || active[0];
  return (
    <footer>
      <span className={online ? "good" : "critical"}>
        <Signal />
        {!online
          ? "Disconnected"
          : stats?.devices_online === stats?.device_count && stats?.device_count
            ? "Comms healthy"
            : "Check comms"}
      </span>
      <span>
        <Server />
        {stats?.devices_online || 0}/{stats?.device_count || 0} online
      </span>
      {can("alarms.view") && (
        <Link to="/alarms" className="strip">
          <span className="warning">
            <AlertTriangle />
            {stats?.active_alarms || 0} active
          </span>
          <span className="critical">
            <OctagonAlert />
            {stats?.critical_alarms || 0} critical
          </span>
          {a && (
            <em>
              {a.tag_name} · {a.severity}
            </em>
          )}
        </Link>
      )}
      <div className="grow" />
      <span>
        <Clock3 />
        Last data <b>{time(last)}</b>
      </span>
      <span>
        <MapPin />
        {site.name}
      </span>
    </footer>
  );
}
