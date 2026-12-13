import { useState } from "react";
import {
  Plus,
  UsersRound,
  History,
  Search,
  ArrowUpDown,
  Archive,
  Pencil,
} from "lucide-react";
import { DateTime } from "luxon";
import { toast } from "sonner";
import { Title, Modal } from "../../components/UI";
import { usePlant } from "../../hooks/plant";
import { api, query, invalidate } from "../../services/api";
import type { User, Catalogue, Customer } from "../../types";
import { Sessions, Matrix, ScreenPicker, Picture, label } from "./Common";
import { states, identityFields } from "./fields";
function Activity({ row, close }: { row: User; close: () => void }) {
  const [tab, set] = useState("Activity"),
    [offset, page] = useState(0);
  const { time, can } = usePlant();
  const data =
    query<
      {
        id: number;
        ts: string;
        action: string;
        actor: string;
        resource: string;
      }[]
    >(
      tab === "Sessions"
        ? ""
        : "users/" +
            row.id +
            "/history?login=" +
            (tab === "Logins") +
            "&offset=" +
            offset,
    ).data || [];
  return (
    <Modal title={row.name} wide close={close}>
      <p>
        {row.email} · Created {time(row.created_at, true)}
      </p>
      <div className="seg mb-4">
        {["Activity", "Logins", "Sessions"].map((k) => (
          <button
            key={k}
            className={tab === k ? "on" : ""}
            onClick={() => {
              page(0);
              set(k);
            }}
          >
            {k}
          </button>
        ))}
      </div>
      {tab === "Sessions" ? (
        <Sessions id={row.id} manage={can("users.manage")} />
      ) : (
        <>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Action</th>
                  <th>By</th>
                  <th>Resource</th>
                </tr>
              </thead>
              <tbody>
                {data.map((r) => (
                  <tr key={r.id}>
                    <td>{time(r.ts, true)}</td>
                    <td>{r.action}</td>
                    <td>{r.actor}</td>
                    <td>{r.resource === row.id ? row.name : r.resource}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!data.length && <div className="empty">No activity recorded</div>}
          </div>
          <div className="tools mt-3">
            <button disabled={!offset} onClick={() => page(offset - 100)}>
              Previous
            </button>
            <button
              disabled={data.length < 100}
              onClick={() => page(offset + 100)}
            >
              Next
            </button>
          </div>
        </>
      )}
    </Modal>
  );
}
function Editor({
  initial,
  close,
  catalogue,
  customers,
}: {
  initial: Partial<User>;
  close: () => void;
  catalogue: Catalogue;
  customers: Customer[];
}) {
  const { sites, root, can } = usePlant();
  const defaultRole = query<{ default_role: string }>("defaults").data
    ?.default_role;
  const [d, set] = useState<
    Partial<User> & { password?: string; temporary?: boolean }
  >({
    role:
      defaultRole && catalogue.roles.some((r) => r.name === defaultRole)
        ? defaultRole
        : "viewer",
    status: "active",
    site_ids: [],
    screen_ids: null,
    overrides: {},
    customer_id: customers[0]?.id,
    ...initial,
  });
  const update = (p: Partial<typeof d>) => set({ ...d, ...p });
  const platform = ["super_admin", "admin"].includes(d.role || "");
  const factories = sites.filter((s) => s.customer_id === d.customer_id);
  const allowed = factories.filter(
    (s) => d.all_sites || d.site_ids?.includes(s.id),
  );
  const base =
    catalogue.roles.find((r) => r.name === d.role)?.permissions || [];
  const manage = !d.id || can("users.manage");
  return (
    <Modal wide title={d.id ? "Edit user" : "Create user"} close={close}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          const payload = {
            ...d,
            suspended_until:
              d.status === "suspended" ? d.suspended_until : null,
            can_ack: d.can_ack ?? true,
          };
          await api(
            d.id ? "users/" + d.id : "auth/register",
            d.id ? "PUT" : "POST",
            payload,
          );
          invalidate("users");
          invalidate("sites");
          invalidate("customers");
          toast.success("Account saved");
          close();
        }}
      >
        <Picture
          src={d.picture}
          name={d.name || "User"}
          change={(picture) => update({ picture })}
        />
        <div className="formgrid">
          {identityFields.map((k) => (
            <label key={k}>
              {k === "name"
                ? "Full name"
                : k === "employee_id"
                  ? "Employee ID"
                  : k === "mobile"
                    ? "Mobile number"
                    : label(k)}
              <input
                type={k === "email" ? "email" : "text"}
                required={["name", "email"].includes(k)}
                value={d[k] || ""}
                onChange={(e) => update({ [k]: e.target.value })}
              />
            </label>
          ))}
          {manage && (
            <label>
              {d.id ? "Reset password" : "Initial password"}
              <input
                type="password"
                required={!d.id}
                minLength={10}
                autoComplete="new-password"
                placeholder={
                  d.id
                    ? "Leave blank to keep password"
                    : "Follow the system password policy"
                }
                onChange={(e) => update({ password: e.target.value })}
              />
            </label>
          )}
          {manage &&
            d.password &&
            (!d.id ? (
              <label className="check">
                <input
                  type="checkbox"
                  checked={!!d.temporary}
                  onChange={(e) => update({ temporary: e.target.checked })}
                />
                Require password change at first login
              </label>
            ) : (
              <small>
                Reset passwords expire and must be replaced at sign-in.
              </small>
            ))}
          <label>
            Account status
            <select
              disabled={!manage}
              value={d.status}
              onChange={(e) => update({ status: e.target.value })}
            >
              {states.slice(0, 3).map((k) => (
                <option value={k} key={k}>
                  {label(k)}
                </option>
              ))}
            </select>
          </label>
          {d.status === "suspended" && (
            <label>
              Suspend until · local time
              <input
                type="datetime-local"
                required
                value={
                  d.suspended_until
                    ? DateTime.fromISO(d.suspended_until).toFormat(
                        "yyyy-MM-dd'T'HH:mm",
                      )
                    : ""
                }
                onChange={(e) =>
                  update({
                    suspended_until: DateTime.fromISO(e.target.value)
                      .toUTC()
                      .toISO(),
                  })
                }
              />
            </label>
          )}
        </div>
        <fieldset disabled={!manage}>
          <legend>Access</legend>
          <div className="formgrid">
            <label>
              Assigned role
              <select
                value={d.role}
                onChange={(e) =>
                  update({
                    role: e.target.value,
                    overrides: {},
                    can_ack: e.target.value !== "client",
                  })
                }
              >
                {catalogue.roles.map((r) => (
                  <option key={r.name} value={r.name}>
                    {r.label}
                  </option>
                ))}
              </select>
            </label>
            {!platform && (
              <label>
                Customer
                <select
                  required
                  value={d.customer_id || ""}
                  onChange={(e) =>
                    update({
                      customer_id: e.target.value,
                      site_ids: [],
                      all_sites: false,
                      screen_ids: null,
                    })
                  }
                >
                  <option value="">Select customer</option>
                  {customers.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          {platform ? (
            <p>
              Full platform access · authorized Steam Tech Controls personnel
              only
            </p>
          ) : (
            <>
              {root && (
                <label className="check">
                  <input
                    type="checkbox"
                    checked={!!d.all_sites}
                    onChange={(e) =>
                      update({
                        all_sites: e.target.checked,
                        site_ids: [],
                        screen_ids: null,
                      })
                    }
                  />
                  All current and future factories for this customer
                </label>
              )}
              {!d.all_sites && (
                <div className="choices">
                  {factories.map((s) => (
                    <label className="check" key={s.id}>
                      <input
                        type="checkbox"
                        checked={d.site_ids?.includes(s.id) || false}
                        onChange={(e) =>
                          update({
                            site_ids: e.target.checked
                              ? [...(d.site_ids || []), s.id]
                              : d.site_ids?.filter((i) => i !== s.id),
                            screen_ids: d.screen_ids ? [] : null,
                          })
                        }
                      />
                      {s.name}
                    </label>
                  ))}
                </div>
              )}
              {base.includes("alarms.acknowledge") && (
                <label className="check">
                  <input
                    type="checkbox"
                    checked={d.can_ack ?? true}
                    onChange={(e) => update({ can_ack: e.target.checked })}
                  />
                  Allow alarm acknowledgement
                </label>
              )}
              <label className="check">
                <input
                  type="checkbox"
                  checked={d.screen_ids != null}
                  onChange={(e) =>
                    update({ screen_ids: e.target.checked ? [] : null })
                  }
                />
                Restrict access to selected mimic screens
              </label>
              {d.screen_ids &&
                allowed.map((s) => (
                  <div key={s.id}>
                    <strong>{s.name}</strong>
                    <ScreenPicker
                      site={s.id}
                      selected={d.screen_ids!}
                      onChange={(screen_ids) => update({ screen_ids })}
                    />
                  </div>
                ))}
              {root && (
                <details>
                  <summary>
                    Individual permissions ·{" "}
                    {Object.keys(d.overrides || {}).length} overrides
                  </summary>
                  <p>
                    Click to cycle between inherited (✓ or ·), allow (+) and
                    deny (−).
                  </p>
                  <Matrix
                    catalogue={catalogue}
                    base={base}
                    overrides={d.overrides}
                    override={(k, v) => {
                      const overrides = { ...d.overrides };
                      if (v === null) delete overrides[k];
                      else overrides[k] = v;
                      update({ overrides });
                    }}
                  />
                </details>
              )}
            </>
          )}
        </fieldset>
        <div className="tools mt-4">
          {d.id && <small>Saving signs this account out on all devices.</small>}
          <div className="grow" />
          <button type="button" onClick={close}>
            Cancel
          </button>
          <button className="primary">Save user</button>
        </div>
      </form>
    </Modal>
  );
}
export default function Users() {
  const { user, time, sites, can, root } = usePlant();
  const [filters, set] = useState({
      q: "",
      role: "",
      status: "",
      customer_id:
        new URLSearchParams(location.search).get("customer_id") || "",
      site_id: new URLSearchParams(location.search).get("site_id") || "",
      sort: "name",
      desc: "false",
    }),
    [page, go] = useState(1);
  const change = (p: Partial<typeof filters>) => {
    set({ ...filters, ...p });
    go(1);
  };
  const [edit, open] = useState<Partial<User>>(),
    [history, view] = useState<User>();
  const catalogue = query<Catalogue>("roles").data;
  const orgs = query<Customer[]>(can("customers.view") ? "customers" : "").data;
  const customers = orgs || [
    { id: user.customer_id, name: user.customer } as Customer,
  ];
  const { data } = query<{ items: User[]; total: number }>(
    "users?size=15&page=" + page + "&" + new URLSearchParams(filters),
    20000,
  );
  return (
    <>
      <Title title="User management">
        <span className="dim">{data?.total ?? 0} accounts</span>
        {can("users.create") && (
          <button className="primary" onClick={() => open({})}>
            <Plus />
            Create user
          </button>
        )}
      </Title>
      <div className="tools mb-4">
        <Search />
        <input
          type="search"
          placeholder="Name, email or employee ID"
          value={filters.q}
          onChange={(e) => change({ q: e.target.value })}
        />
        {root && (
          <select
            aria-label="Filter customer"
            value={filters.customer_id}
            onChange={(e) =>
              change({ customer_id: e.target.value, site_id: "" })
            }
          >
            <option value="">All customers</option>
            {customers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        )}
        <select
          aria-label="Filter factory"
          value={filters.site_id}
          onChange={(e) => change({ site_id: e.target.value })}
        >
          <option value="">All factories</option>
          {sites
            .filter(
              (s) =>
                !filters.customer_id || s.customer_id === filters.customer_id,
            )
            .map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
        </select>
        <select
          aria-label="Filter role"
          onChange={(e) => change({ role: e.target.value })}
        >
          <option value="">All roles</option>
          {catalogue?.roles.map((r) => (
            <option key={r.name} value={r.name}>
              {r.label}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter status"
          onChange={(e) => change({ status: e.target.value })}
        >
          <option value="">All statuses</option>
          {states.map((k) => (
            <option key={k} value={k}>
              {label(k)}
            </option>
          ))}
        </select>
      </div>
      <div className="panel scroll">
        <table className="directory">
          <thead>
            <tr>
              {[
                "name",
                "role",
                "status",
                "last_login",
                "active_sessions",
                "created_at",
              ].map((k) => (
                <th key={k}>
                  <button
                    className="ghost"
                    onClick={() =>
                      change({
                        sort: k,
                        desc: String(
                          filters.sort === k && filters.desc === "false",
                        ),
                      })
                    }
                  >
                    {label(k)}
                    <ArrowUpDown size={13} />
                  </button>
                </th>
              ))}
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {data?.items.map((r) => (
              <tr key={r.id}>
                <td>
                  <div className="tools">
                    {r.picture ? (
                      <img className="avatar" src={r.picture} alt="" />
                    ) : (
                      <UsersRound size={17} />
                    )}
                    <div>
                      <strong>{r.name}</strong>
                      <small>{r.email}</small>
                    </div>
                  </div>
                </td>
                <td>
                  {r.role_label}
                  <small>
                    {r.customer || "Steam Tech Controls"} ·{" "}
                    {r.all_sites
                      ? "All factories"
                      : r.site_ids.length + " assigned"}
                  </small>
                </td>
                <td>
                  <span
                    className={
                      r.status === "active"
                        ? "good"
                        : r.status === "suspended"
                          ? "warning"
                          : "dim"
                    }
                  >
                    ● {label(r.status)}
                  </span>
                </td>
                <td>{time(r.last_login, true)}</td>
                <td>{r.active_sessions}</td>
                <td>{time(r.created_at, true)}</td>
                <td>
                  <div className="tools">
                    <button title="History & sessions" onClick={() => view(r)}>
                      <History />
                    </button>
                    {user.id !== r.id && r.status !== "archived" && (
                      <>
                        {can("users.edit") && (
                          <button
                            title={"Edit " + r.name}
                            onClick={() => open(r)}
                          >
                            <Pencil />
                          </button>
                        )}
                        {can("users.delete") && (
                          <button
                            title={"Archive " + r.name}
                            onClick={async () => {
                              if (
                                confirm(
                                  "Archive " +
                                    r.name +
                                    " and revoke all sessions? History will be retained.",
                                )
                              ) {
                                await api("users/" + r.id, "DELETE");
                                invalidate("users");
                                invalidate("sites");
                                invalidate("customers");
                              }
                            }}
                          >
                            <Archive />
                          </button>
                        )}
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!data?.items.length && (
          <div className="empty">
            {data ? "No matching accounts" : "Loading accounts…"}
          </div>
        )}
      </div>
      <div className="tools mt-4">
        <button disabled={page === 1} onClick={() => go(page - 1)}>
          Previous
        </button>
        Page {page} of {Math.max(1, Math.ceil((data?.total || 0) / 15))}
        <button
          disabled={page * 15 >= (data?.total || 0)}
          onClick={() => go(page + 1)}
        >
          Next
        </button>
      </div>
      {edit && catalogue && (
        <Editor
          initial={edit}
          catalogue={catalogue}
          customers={customers}
          close={() => open(undefined)}
        />
      )}
      {history && <Activity row={history} close={() => view(undefined)} />}
    </>
  );
}
