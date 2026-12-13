import { useState } from "react";
import { toast } from "sonner";
import { Copy, KeyRound } from "lucide-react";
import { Title } from "../../components/UI";
import { api, invalidate, query } from "../../services/api";
import { usePlant } from "../../hooks/plant";
import { live } from "../../stores/live";
type Log = {
  id: string;
  ts: string;
  note: string;
  status: number;
  accepted: number;
  errors: number;
  latency_ms?: number;
  duplicates: number;
  late: number;
  mapping_errors: number;
};
export default function Gateway() {
  const { site, at, can, time, devices, tags } = usePlant();
  const settings = query<{
    simulation_allowed: boolean;
    simulator_enabled: boolean;
    scenario: string;
    ingest_api_key_set: boolean;
  }>(at("settings")).data;
  const logs = query<Log[]>(at("ingest/log"), 3000).data || [];
  const [key, set] = useState("");
  const stats = query<{
    id: string;
    gateway_name: string;
    factory: string;
    customer: string;
    communicating: boolean;
    fresh: boolean;
    timezone: string;
    received?: string;
    latest_sample?: string;
    requests: number;
    accepted: number;
    rejected: number;
    frequency: number;
    duplicates: number;
    late: number;
    mapping_errors: number;
    latency?: number;
  }>(at("ingest/monitor"), 3000).data;
  const metrics = stats
    ? [
        ["Last received", time(stats.received, true)],
        ["Latest sample", time(stats.latest_sample, true)],
        ["Total requests", stats.requests],
        ["Reception", stats.frequency + " req/min"],
        ["Accepted readings", stats.accepted],
        ["Rejected items", stats.rejected],
        ["Mapping errors", stats.mapping_errors],
        ["Duplicates", stats.duplicates],
        ["Late readings", stats.late],
        [
          "Processing p95 · 1 h",
          stats.latency != null ? stats.latency.toFixed(1) + " ms" : "—",
        ],
      ]
    : [];
  const online = live((s) => s.online),
    last = live((s) => s.last);
  const url = location.origin + "/api/log",
    first = devices.find((d) => d.external_id);
  const payload = {
    DeviceID: first?.external_id || "1",
    ...Object.fromEntries(
      tags
        .filter((t) => t.device_id === first?.id && t.param_name)
        .slice(0, 3)
        .map((t) => [t.param_name, "1"]),
    ),
  };
  const curl = `curl -X POST '${url}' -H 'X-API-Key: YOUR_SITE_KEY' -H 'Content-Type: application/json' -d '${JSON.stringify(payload)}'`;
  async function copy(s: string) {
    try {
      await navigator.clipboard.writeText(s);
      toast.success("Copied");
    } catch {
      toast.error("Clipboard unavailable. Select the text to copy.");
    }
  }
  async function change(simulator_enabled: boolean, scenario: string) {
    await api(at("settings"), "PUT", { simulator_enabled, scenario });
    await Promise.all([invalidate("settings"), invalidate("sites")]);
  }
  return (
    <>
      <Title title="Gateway ingestion">
        <span>
          {online ? "Connected" : "Disconnected"} · Last data {time(last, true)}
        </span>
      </Title>
      {stats && (
        <section className="panel mb-4">
          <div className="panelHead ops-head">
            <div>
              <strong>{stats.gateway_name || "Site gateway"}</strong>
              <small>
                {stats.customer} · {stats.factory} · ID {stats.id}
              </small>
            </div>
            <div className="grow" />
            <span className={stats.communicating ? "good" : "dim"}>
              {stats.communicating ? "● Communicating" : "○ No recent data"}
            </span>
            <span className={stats.fresh ? "good" : "dim"}>
              {stats.fresh
                ? "Fresh"
                : stats.received
                  ? "Stale"
                  : "Awaiting sample"}
            </span>
          </div>
          <div className="ops-metrics">
            {metrics.map(([label, val]) => (
              <div key={label}>
                <small>{label}</small>
                <strong>{val}</strong>
              </div>
            ))}
          </div>
        </section>
      )}
      <div className="formgrid">
        <section className="panel p-5">
          {settings?.simulation_allowed && (
            <>
              <h2>Simulation · {site.name}</h2>
              <label className="check">
                <input
                  type="checkbox"
                  disabled={!can("ingestion.configure")}
                  checked={settings.simulator_enabled}
                  onChange={(e) => change(e.target.checked, settings.scenario)}
                />
                Enable simulator for this factory
              </label>
              <label>
                Scenario
                <select
                  disabled={
                    !can("ingestion.configure") || !settings.simulator_enabled
                  }
                  value={settings.scenario}
                  onChange={(e) => change(true, e.target.value)}
                >
                  {Object.entries({
                    normal: "Normal monitoring",
                    warning: "Warning condition",
                    critical: "Critical condition",
                    mixed: "Critical and warning",
                    offline: "Device 1 offline",
                    lost: "Communication lost",
                    recovery: "Data recovery",
                  }).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <p className="text-slate-400 my-4">
                Disable simulation before sending gateway readings. The
                simulator updates this factory every second.
              </p>
            </>
          )}
          <h2>Registered devices</h2>
          {devices.map((d) => (
            <div className="my-2" key={d.id}>
              {d.name} · DeviceID {d.external_id || "unmapped"}
            </div>
          ))}
        </section>
        <section className="panel p-5">
          <h2>Authenticated endpoint</h2>
          <div className="tools my-3">
            <code>{url}</code>
            <button title="Copy endpoint" onClick={() => copy(url)}>
              <Copy />
            </button>
          </div>
          <div className="tools">
            X-API-Key ·{" "}
            {settings?.ingest_api_key_set ? "Configured" : "Missing"}{" "}
            {can("ingestion.manage") && (
              <button
                onClick={async () => {
                  if (
                    confirm(
                      "Issue a new site key? The old key will stop working.",
                    )
                  ) {
                    const result = await api<{ key: string }>(
                      at("ingest/keys/rotate"),
                      "POST",
                    );
                    set(result.key);
                    invalidate("settings");
                  }
                }}
              >
                <KeyRound />
                Rotate key
              </button>
            )}
          </div>
          {key && (
            <label>
              Copy now. This key is shown once.
              <input readOnly value={key} onFocus={(e) => e.target.select()} />
            </label>
          )}
          <p className="dim mt-3">
            Timestamps without an offset use {site.timezone}. Send ISO 8601 with
            an offset when possible.
          </p>
          <h3 className="mt-4">Single reading</h3>
          <pre className="my-3 whitespace-pre-wrap break-all">{curl}</pre>
          <button title="Copy curl" onClick={() => copy(curl)}>
            <Copy />
            Copy curl
          </button>
          <h3 className="my-3">Batch payload</h3>
          <pre className="whitespace-pre-wrap break-all">
            {JSON.stringify({ readings: [payload, payload] })}
          </pre>
        </section>
      </div>
      <section className="panel mt-4">
        <div className="panelHead">Recent ingestion activity</div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Received",
                  "HTTP",
                  "Accepted",
                  "Errors",
                  "Note",
                  "Processing",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {logs.map((x) => (
                <tr key={x.id}>
                  <td>{time(x.ts, true)}</td>
                  <td>{x.status}</td>
                  <td>{x.accepted}</td>
                  <td>{x.errors}</td>
                  <td className="wrap">{x.note}</td>
                  <td className="wrap mono">
                    {x.latency_ms != null
                      ? x.latency_ms.toFixed(1) + " ms"
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!logs.length && (
            <div className="empty">No gateway posts received</div>
          )}
        </div>
      </section>
    </>
  );
}
