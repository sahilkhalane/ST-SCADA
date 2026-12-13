import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  Database,
  LockKeyhole,
  Save,
  SlidersHorizontal,
  Gauge,
  Building2,
  UserRound,
  Clock3,
} from "lucide-react";
import { toast } from "sonner";
import { Title } from "../../components/UI";
import { usePlant } from "../../hooks/plant";
import { api, invalidate, query } from "../../services/api";
import { live } from "../../stores/live";
import Profile, { panels } from "../users/Profile";

type Policy = Record<string, string | number | boolean>;
type Info = {
  version: string;
  build: string;
  environment: string;
  uptime: number;
  worker: boolean;
  sockets: number;
  storage: number;
  pool: number;
  last_backup?: string;
  mfa_available: boolean;
};
const groups = [
  {
    name: "Application",
    icon: SlidersHorizontal,
    fields: {
      application: "Application name",
      timezone: "Default timezone",
      default_role: "Default role for new users",
    },
  },
  {
    name: "Sign-in policy",
    icon: LockKeyhole,
    fields: {
      session_hours: "Session lifetime (hours)",
      password_length: "Minimum password length",
      attempts: "Failed attempts per window",
      lock_minutes: "Login window (minutes)",
      temporary_hours: "Temporary password lifetime (hours)",
      mixed_case: "Require upper case, lower case and a digit",
    },
  },
  {
    name: "Communication",
    icon: Gauge,
    fields: {
      communication_seconds: "Gateway timeout (seconds)",
      freshness_seconds: "Data freshness (seconds)",
    },
    help: "Slower devices use at least four polling intervals before values become stale.",
  },
  {
    name: "Data retention",
    icon: Clock3,
    fields: {
      history_days: "History (days)",
      alarm_days: "Cleared alarms (days)",
      ingestion_days: "Ingestion logs (days)",
    },
    help: "Zero keeps records indefinitely. A positive value permanently removes older records during maintenance.",
  },
  {
    name: "Backups",
    icon: Database,
    fields: {
      backup_hours: "Backup interval (hours)",
      backup_copies: "Archives to keep",
    },
    help: "Zero disables scheduled database dumps. Keep a protected backup volume mounted on the worker.",
  },
];
export default function System() {
  const { data } = query<Policy>("system");
  const info = query<Info>("system/info", 10000);
  const { time } = usePlant();
  const online = live((s) => s.online);
  const [draft, set] = useState<Policy>({});
  const [profile, open] = useState("");
  const [tab, select] = useState("System");
  const [saving, save] = useState(false);
  const values = { ...data, ...draft };
  const i = info.data;
  const readings = i
    ? [
        ["Application", "ST-SCADA " + i.version],
        ["Build", i.build],
        ["Environment", i.environment],
        ["Backend", info.isError ? "Unavailable" : "Online"],
        ["PostgreSQL", info.isError ? "Unknown" : "Online"],
        [
          "Acquisition worker",
          info.isError ? "Unknown" : i.worker ? "Online" : "Offline",
        ],
        ["WebSocket", online ? "Connected" : "Disconnected"],
        [
          "API uptime",
          Math.floor(i.uptime / 86400) +
            "d " +
            Math.floor((i.uptime % 86400) / 3600) +
            "h " +
            Math.floor((i.uptime % 3600) / 60) +
            "m",
        ],
        ["Database size", (i.storage / 1048576).toFixed(1) + " MB"],
        ["Connections in use", i.pool],
        ["Live sockets", i.sockets],
        ["Authenticator", i.mfa_available ? "Available" : "Key required"],
        [
          "Last verified application backup",
          i.last_backup ? time(i.last_backup, true) : "None recorded",
        ],
      ]
    : [];
  return (
    <>
      <Title title="System settings">
        <div className="seg">
          {["System", "System information", "Customer", "Personal"].map((x) => (
            <button
              key={x}
              className={tab === x ? "on" : ""}
              onClick={() => select(x)}
            >
              {x}
            </button>
          ))}
        </div>
      </Title>
      {tab === "System" && data && (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (
              Object.keys(draft).some(
                (k) => k.endsWith("_days") && Number(draft[k]) > 0,
              ) &&
              !confirm(
                "This retention policy permanently removes records older than the selected limits. Save these limits?",
              )
            )
              return;
            save(true);
            try {
              await api("system", "PUT", draft);
              await Promise.all([invalidate("system"), invalidate("defaults")]);
              set({});
              toast.success("System settings saved");
            } finally {
              save(false);
            }
          }}
        >
          <div className="ops-layout">
            {groups.map(({ name, icon: Icon, fields, help }) => (
              <section key={name} className="panel ops-section">
                <h2>
                  <Icon />
                  {name}
                </h2>
                {Object.entries(fields).map(([key, text]) => (
                  <label
                    key={key}
                    className={key === "mixed_case" ? "check" : ""}
                  >
                    {key !== "mixed_case" && text}
                    {key === "default_role" ? (
                      <select
                        value={String(values[key])}
                        onChange={(e) =>
                          set({ ...draft, [key]: e.target.value })
                        }
                      >
                        {["viewer", "operator", "engineer"].map((v) => (
                          <option key={v} value={v}>
                            {v}
                          </option>
                        ))}
                      </select>
                    ) : key === "mixed_case" ? (
                      <>
                        <input
                          type="checkbox"
                          checked={!!values[key]}
                          onChange={(e) =>
                            set({ ...draft, [key]: e.target.checked })
                          }
                        />
                        {text}
                      </>
                    ) : (
                      <input
                        required
                        type={typeof data[key] === "number" ? "number" : "text"}
                        min={0}
                        value={String(values[key] ?? "")}
                        onChange={(e) =>
                          set({
                            ...draft,
                            [key]:
                              typeof data[key] === "number" &&
                              e.target.value !== ""
                                ? Number(e.target.value)
                                : e.target.value,
                          })
                        }
                      />
                    )}
                  </label>
                ))}
                {name === "Application" && (
                  <Link className="btn" to="/roles">
                    Roles & permissions
                  </Link>
                )}
                {help && <p className="dim">{help}</p>}
              </section>
            ))}
          </div>
          <div className="tools ops-save">
            <span className="dim">
              {Object.keys(draft).length
                ? "Unsaved changes"
                : "Settings apply across all factories"}
            </span>
            <div className="grow" />
            <button
              type="button"
              disabled={!Object.keys(draft).length}
              onClick={() => set({})}
            >
              Discard
            </button>
            <button
              className="primary"
              disabled={saving || !Object.keys(draft).length}
            >
              <Save /> Save settings
            </button>
          </div>
        </form>
      )}
      {tab === "System information" && (
        <section className="panel">
          <div className="panelHead">
            <Activity />
            Service health
          </div>
          <div className="ops-metrics">
            {readings.map(([name, value]) => (
              <div key={name}>
                <small>{name}</small>
                <strong
                  className={
                    ["Offline", "Disconnected", "Unavailable"].includes(
                      String(value),
                    )
                      ? "critical"
                      : ["Connected", "Online"].includes(String(value))
                        ? "good"
                        : ""
                  }
                >
                  {value}
                </strong>
              </div>
            ))}
          </div>
          {info.isError && <p className="empty">Health check unavailable</p>}
        </section>
      )}
      {tab === "Customer" && (
        <div className="ops-layout">
          {[
            [
              "Customer information",
              "Contact details, company logo, dashboard branding, report headers and footers",
              "/sites?tab=customers",
            ],
            [
              "Factory preferences",
              "Factory details, timezone, gateway and default mimic",
              "/sites",
            ],
          ].map(([title, note, url]) => (
            <section key={title} className="panel ops-section">
              <h2>
                <Building2 />
                {title}
              </h2>
              <p className="dim">{note}</p>
              <Link className="btn" to={url}>
                Manage {title.toLowerCase()}
              </Link>
            </section>
          ))}
        </div>
      )}
      {tab === "Personal" && (
        <section className="panel ops-section">
          <h2>
            <UserRound />
            My account
          </h2>
          <div className="tools">
            {panels.slice(0, 6).map(([name, Icon]) => (
              <button key={name} onClick={() => open(name)}>
                <Icon />
                {name}
              </button>
            ))}
          </div>
        </section>
      )}
      {profile && <Profile which={profile} close={() => open("")} />}
    </>
  );
}
