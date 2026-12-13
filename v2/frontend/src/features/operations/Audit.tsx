import { useState } from "react";
import {
  Download,
  ChevronLeft,
  ChevronRight,
  SlidersHorizontal,
} from "lucide-react";
import { usePlant } from "../../hooks/plant";
import { query } from "../../services/api";
import { Title, Modal } from "../../components/UI";
type Entry = {
  id: number;
  ts: string;
  actor: string;
  customer: string;
  factory: string;
  action: string;
  result: string;
  resource: string;
  changes: Record<string, [unknown, unknown]>;
};
const clean = { q: "", site_id: "", result: "", start: "", end: "" };
export default function Audit() {
  const { sites, can, time } = usePlant();
  const [offset, page] = useState(0);
  const [filters, set] = useState(clean);
  const [selected, open] = useState<Entry>();
  const search = (key: string, value: string) => {
    set({ ...filters, [key]: value });
    page(0);
  };
  const params = new URLSearchParams(filters);
  for (const key of ["start", "end"] as const) {
    const value = filters[key];
    if (value) params.set(key, new Date(value).toISOString());
    else params.delete(key);
  }
  const route = "audit?" + params;
  const { data, isError } = query<Entry[]>(route + "&offset=" + offset, 15000);
  return (
    <>
      <Title title="Audit logs">
        {can("audit.export") && (
          <a
            className="btn"
            title="Export up to 10,000 filtered records"
            href={"/api/" + route + "&download=true"}
          >
            <Download />
            Export CSV
          </a>
        )}
      </Title>
      <div className="tools mb-4 ops-search">
        <label>
          Search
          <input
            type="search"
            placeholder="User, action, customer or resource"
            value={filters.q}
            onChange={(e) => search("q", e.target.value)}
          />
        </label>
        <label>
          Factory
          <select
            value={filters.site_id}
            onChange={(e) => search("site_id", e.target.value)}
          >
            <option value="">All permitted</option>
            {sites.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Result
          <select
            value={filters.result}
            onChange={(e) => search("result", e.target.value)}
          >
            <option value="">All results</option>
            <option value="success">Success</option>
            <option value="failed">Failed</option>
          </select>
        </label>
        {(["start", "end"] as const).map((k) => (
          <label key={k}>
            {k === "start" ? "From" : "Until"} · local
            <input
              type="datetime-local"
              value={filters[k]}
              onChange={(e) => search(k, e.target.value)}
            />
          </label>
        ))}
        <button
          onClick={() => {
            set(clean);
            page(0);
          }}
        >
          Clear
        </button>
      </div>
      <div className="panel scroll">
        <table className="directory">
          <thead>
            <tr>
              {[
                "Time",
                "User",
                "Customer / factory",
                "Action",
                "Resource",
                "Result",
                "Changes",
              ].map((k) => (
                <th key={k}>{k}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data?.map((x) => (
              <tr key={x.id}>
                <td>{time(x.ts, true)}</td>
                <td>{x.actor}</td>
                <td>
                  {x.customer || "Platform"}
                  <small>{x.factory}</small>
                </td>
                <td>{x.action}</td>
                <td className="wrap mono">{x.resource}</td>
                <td>
                  <span className={x.result === "failed" ? "critical" : "good"}>
                    {x.result}
                  </span>
                </td>
                <td>
                  {Object.keys(x.changes).length ? (
                    <button onClick={() => open(x)}>
                      <SlidersHorizontal />
                      Details
                    </button>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!data?.length && (
          <div className="empty">
            {isError
              ? "Unable to load audit records"
              : data
                ? "No matching records"
                : "Loading…"}
          </div>
        )}
      </div>
      <div className="tools mt-3">
        <button disabled={!offset} onClick={() => page(offset - 100)}>
          <ChevronLeft />
          Previous
        </button>
        Page {1 + offset / 100}
        <button
          disabled={data?.length !== 100}
          onClick={() => page(offset + 100)}
        >
          Next
          <ChevronRight />
        </button>
      </div>
      {selected && (
        <Modal title={selected.action} close={() => open(undefined)} wide>
          <p>
            {time(selected.ts, true)} · {selected.actor}
          </p>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Field</th>
                  <th>Before</th>
                  <th>After</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(selected.changes).map(([key, pair]) => (
                  <tr key={key}>
                    <td>{key.replaceAll("_", " ")}</td>
                    {pair.map((x, i) => (
                      <td key={i} className="wrap">
                        {x == null ? "—" : JSON.stringify(x)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Modal>
      )}
    </>
  );
}
