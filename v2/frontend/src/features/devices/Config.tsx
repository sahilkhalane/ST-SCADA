import { useState } from "react";
import { Plus, Search, Download, Upload, Pencil, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { usePlant } from "../../hooks/plant";
import { Title, Modal, Status } from "../../components/UI";
import { api, query, invalidate } from "../../services/api";
import { live } from "../../stores/live";
import { tagFields, type Field } from "../tags/fields";
const fields: Record<string, Record<string, Field>> = {
  devices: {
    area: "",
    name: "",
    external_id: "",
    device_type: ["PLC", "Gateway", "RTU", "HMI"],
    address: "",
    protocol: ["Modbus", "OPC-UA", "HTTP", "MQTT", "Simulation"],
    status: ["offline", "warning", "online"],
    connector: ["none", "modbus_tcp", "opcua"],
    host: "",
    port: 502,
    unit_id: 1,
    poll_interval_ms: 1000,
    opcua_url: "",
  },
  tags: tagFields,
};
const labels: Record<string, string> = {
  area: "Department / area",
  param_name: "Parameter (P1…Pn)",
  opcua_url: "OPC UA URL",
  opcua_node_id: "OPC UA node ID",
  device_id: "Device",
  status: "Configured status",
  poll_interval_ms: "Polling interval (ms)",
  external_id: "External DeviceID",
  sim_pattern: "Simulation pattern",
  can_ack: "Allow alarm acknowledgement",
  branding: "Brand display name",
};
const cols: Record<string, string[]> = {
  devices: [
    "name",
    "area",
    "external_id",
    "device_type",
    "protocol",
    "address",
    "connector",
    "poll_interval_ms",
    "connection",
  ],
  tags: [
    "name",
    "equipment",
    "param_name",
    "unit",
    "tag_type",
    "scale",
    "offset",
    "min_value",
    "max_value",
    "id",
  ],
  audit: ["ts", "actor", "action", "resource", "site_id"],
};
const titles: Record<string, string> = {
  devices: "Devices",
  tags: "Tags",
  audit: "Audit logs",
  settings: "System settings",
};
const label = (k: string) =>
  labels[k] || k.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
type Row = {
  id: string;
  name: string;
  [key: string]: string | number | string[] | boolean | null;
};
function System() {
  const { data } = query<{ session_hours: number }>("system");
  return (
    <>
      <Title title="System settings" />
      {data && (
        <form
          className="panel p-5 max-w-lg"
          onSubmit={async (e) => {
            e.preventDefault();
            await api(
              "system?hours=" + new FormData(e.currentTarget).get("hours"),
              "PUT",
            );
            invalidate("system");
            toast.success("Session policy updated");
          }}
        >
          <h2>Authentication</h2>
          <label>
            Session lifetime for new logins (hours)
            <input
              type="number"
              min="1"
              max="24"
              name="hours"
              defaultValue={data.session_hours}
              required
            />
          </label>
          <button>Save settings</button>
        </form>
      )}
    </>
  );
}
export default function Config({ kind }: { kind: string }) {
  const { at, devices, site, time, can } = usePlant();
  const sub = kind,
    [search, set] = useState(""),
    [edit, open] = useState<Partial<Row>>(),
    [offset, page] = useState(0);
  const scoped = sub === "devices" || sub === "tags";
  const data =
    query<Row[]>(
      scoped
        ? at(sub)
        : sub === "settings"
          ? ""
          : sub === "audit"
            ? "audit?offset=" + offset
            : sub,
      sub === "audit" ? 10000 : undefined,
    ).data || [];

  const liveData = live((s) => s.data),
    connected = live((s) => s.online);
  if (sub === "settings") return <System />;
  const filtered = data.filter((r) =>
    JSON.stringify(r).toLowerCase().includes(search.toLowerCase()),
  );
  function cell(r: Row, k: string) {
    if (k === "connection") {
      const list = Object.values(liveData).filter((x) => x.device_id === r.id);
      return (
        <Status
          state={
            !connected
              ? "disconnected"
              : list.some((x) => x.quality === "good")
                ? "online"
                : list[0]?.quality || "offline"
          }
        />
      );
    }
    if (k === "ts") return time(String(r[k]), true);
    return String(r[k] ?? "—");
  }
  async function save(form: HTMLFormElement) {
    const d = new FormData(form),
      payload: Record<string, unknown> = {};
    if (scoped) payload.site_id = site.id;
    for (const [k, v] of Object.entries(fields[sub])) {
      const x = d.get(k);
      payload[k] =
        v === null || typeof v === "number"
          ? x === ""
            ? null
            : Number(x)
          : typeof v === "boolean"
            ? d.has(k)
            : x;
    }
    const route = edit?.id ? sub + "/" + edit.id : sub;
    await api(route, edit?.id ? "PUT" : "POST", payload);
    open(undefined);
    toast.success("Saved");
    await invalidate();
  }
  const singular = sub.slice(0, -1);
  return (
    <>
      <Title title={titles[kind]}>
        {sub === "tags" && (
          <>
            {can("tags.export") && (
              <a className="btn" href={"/api/" + at("tags.csv")}>
                <Download />
                Export CSV
              </a>
            )}
            {can("tags.import") && (
              <button onClick={() => document.getElementById("csv")?.click()}>
                <Upload />
                Import CSV
              </button>
            )}
            <input
              style={{ display: "none" }}
              id="csv"
              type="file"
              accept=".csv"
              onChange={async (e) => {
                const f = e.target.files?.[0];
                if (f) {
                  e.target.value = "";
                  const r = await api<{ imported: number }>(
                    at("tags/import"),
                    "POST",
                    await f.text(),
                  );
                  toast.success(r.imported + " tags imported");
                  invalidate("tags");
                }
              }}
            />
          </>
        )}
        {sub !== "audit" && can(sub + ".create") && (
          <button
            className="primary"
            onClick={() => {
              open({});
            }}
          >
            <Plus />
            Add {singular}
          </button>
        )}
      </Title>
      <div className="tools mb-4">
        <Search />
        <input
          type="search"
          placeholder={"Search " + sub}
          value={search}
          onChange={(e) => set(e.target.value)}
        />
        {filtered.length} records
      </div>
      <div className="panel scroll">
        <table>
          <thead>
            <tr>
              {cols[sub].map((k) => (
                <th key={k}>{label(k)}</th>
              ))}
              {sub !== "audit" && <th>Actions</th>}
            </tr>
          </thead>
          <tbody>
            {filtered.map((r) => (
              <tr key={r.id}>
                {cols[sub].map((k) => (
                  <td key={k}>{cell(r, k)}</td>
                ))}
                {sub !== "audit" && (
                  <td>
                    <div className="flex gap-2">
                      {can(sub + ".edit") && (
                        <button
                          title={"Edit " + r.name}
                          onClick={() => {
                            open(r);
                          }}
                        >
                          <Pencil size={14} />
                          Edit
                        </button>
                      )}
                      {can(sub + ".delete") && (
                        <button
                          title={"Delete " + r.name}
                          className="danger"
                          onClick={async () => {
                            if (
                              confirm(
                                "Delete " +
                                  r.name +
                                  " and its dependent records? This is permanent.",
                              )
                            ) {
                              await api(sub + "/" + r.id, "DELETE");
                              await invalidate();
                              toast.success("Deleted");
                            }
                          }}
                        >
                          <Trash2 size={14} />
                        </button>
                      )}
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
        {!filtered.length && <div className="empty">No records</div>}
      </div>
      {sub === "audit" && (
        <div className="tools mt-3">
          <button disabled={!offset} onClick={() => page(offset - 200)}>
            Previous
          </button>
          <button
            disabled={data.length < 200}
            onClick={() => page(offset + 200)}
          >
            Next
          </button>
        </div>
      )}
      {edit && (
        <Modal
          wide
          title={(edit.id ? "Edit " : "Add ") + singular}
          close={() => open(undefined)}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              save(e.currentTarget);
            }}
          >
            {scoped && (
              <p>
                Factory · {site.name} {edit.id && " / " + edit.id}
              </p>
            )}
            <div className="formgrid">
              {Object.entries(fields[sub]).map(([k, v]) => {
                const val = edit[k] ?? (Array.isArray(v) ? v[0] || "" : v);
                if (typeof v === "boolean")
                  return (
                    <label key={k} className="check">
                      <input type="checkbox" name={k} defaultChecked={!!val} />
                      {label(k)}
                    </label>
                  );
                const numeric = v === null || typeof v === "number";
                return (
                  <label key={k}>
                    {label(k)}

                    {Array.isArray(v) ? (
                      <select name={k} required defaultValue={String(val)}>
                        {k === "device_id"
                          ? devices.map((d) => (
                              <option key={d.id} value={d.id}>
                                {d.name}
                              </option>
                            ))
                          : v.map((x) => <option key={x}>{x}</option>)}
                      </select>
                    ) : (
                      <input
                        name={k}
                        type={numeric ? "number" : "text"}
                        step={numeric ? "any" : undefined}
                        required={k === "name" || typeof v === "number"}
                        defaultValue={String(val ?? "")}
                      />
                    )}
                  </label>
                );
              })}
            </div>
            <button className="primary mt-4">Save {singular}</button>
          </form>
        </Modal>
      )}
    </>
  );
}
