import { Link } from "react-router-dom";
import { useState } from "react";
import { Plus, Factory, Building2, Pencil, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { usePlant } from "../../hooks/plant";
import { query, api, invalidate, scoped } from "../../services/api";
import { Title, Modal } from "../../components/UI";
import { Picture } from "../users/Common";
import { Purge } from "./Purge";
import type { Customer, Site, Listing, Device, Tag } from "../../types";
type Draft = Partial<Omit<Site, "id" | "name"> & Customer>;
function Hierarchy({ factory, close }: { factory: Site; close: () => void }) {
  const { can } = usePlant();
  const devices =
    query<(Device & { area?: string })[]>(scoped("devices", factory.id)).data ||
    [];
  const tags =
    query<Tag[]>(can("tags.view") ? scoped("tags", factory.id) : "").data || [];
  const areas = [...new Set(devices.map((d) => d.area || "Unassigned area"))];
  return (
    <Modal title={factory.name} wide close={close}>
      <p>
        Steam Tech Controls / {factory.customer} / {factory.name}
      </p>
      {areas.map((area) => (
        <section key={area} className="plantTree">
          <strong>{area}</strong>
          {devices
            .filter((d) => (d.area || "Unassigned area") === area)
            .map((device) => {
              const assigned = tags.filter((t) => t.device_id === device.id);
              return (
                <details key={device.id}>
                  <summary>
                    {device.name} · {device.device_type}
                    {can("tags.view") ? " · " + assigned.length + " tags" : ""}
                  </summary>
                  <dl>
                    {assigned.map((t) => (
                      <div key={t.id}>
                        <dt>{t.name}</dt>
                        <dd>
                          {t.param_name} {t.unit}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </details>
              );
            })}
        </section>
      ))}
      {!devices.length && <div className="empty">No devices to display</div>}
    </Modal>
  );
}
export default function Organizations() {
  const { sites, site, can, root, user } = usePlant();
  const defaults = query<{ timezone: string }>("defaults").data;
  const [tree, inspect] = useState<Site>();
  const [org, tab] = useState(
      !can("sites.view") ||
        (can("customers.view") &&
          new URLSearchParams(location.search).get("tab") === "customers"),
    ),
    [edit, open] = useState<Draft>(),
    [purge, set] = useState(""),
    [filter, search] = useState("");
  const customers =
    query<Customer[]>(can("customers.view") ? "customers" : "").data || [];
  const screens =
    query<Listing[]>(
      !org && edit?.id && can("mimics.view")
        ? scoped("mimics?runtime=true", edit.id)
        : "",
    ).data || [];
  const path = org ? "customers" : "sites",
    kind = org ? "customer" : "site";
  const update = (v: Draft) => open({ ...edit, ...v });
  const matches = (x: string) => x.toLowerCase().includes(filter.toLowerCase());
  const input = (k: keyof Draft, title: string, required = false) => (
    <label>
      {title}
      <input
        value={String(edit?.[k] ?? "")}
        required={required}
        onChange={(e) => update({ [k]: e.target.value })}
      />
    </label>
  );
  return (
    <>
      <Title title="Customers & sites">
        <div className="seg">
          {can("sites.view") && (
            <button className={!org ? "on" : ""} onClick={() => tab(false)}>
              <Factory />
              Factories
            </button>
          )}
          {can("customers.view") && (
            <button className={org ? "on" : ""} onClick={() => tab(true)}>
              <Building2 />
              Customers
            </button>
          )}
        </div>
        {(org ? root : can("sites.create")) && (
          <button
            className="primary"
            onClick={() =>
              open(
                org
                  ? { active: true }
                  : {
                      timezone: defaults?.timezone || "Asia/Kolkata",
                      customer: site.customer || user.customer || "",
                    },
              )
            }
          >
            <Plus />
            Add {kind}
          </button>
        )}
      </Title>
      <div className="tools mb-4">
        <input
          type="search"
          placeholder="Search name or code"
          value={filter}
          onChange={(e) => search(e.target.value)}
        />
      </div>
      <div className="panel scroll">
        <table className="directory">
          <thead>
            <tr>
              {(org
                ? [
                    "Company",
                    "Customer code",
                    "Status",
                    "Factories",
                    "Assigned users",
                    "Contact",
                    "Actions",
                  ]
                : [
                    "Factory",
                    "Customer",
                    "Location",
                    "Communication",
                    "Gateway",
                    "Devices",
                    "Users",
                    "Actions",
                  ]
              ).map((k) => (
                <th key={k}>{k}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {org
              ? customers
                  .filter((c) => matches(c.name + " " + c.code))
                  .map((c) => (
                    <tr key={c.id}>
                      <td>
                        <div className="tools">
                          {c.logo && (
                            <img className="logo" src={c.logo} alt="" />
                          )}
                          {c.name}
                        </div>
                      </td>
                      <td>{c.code || "—"}</td>
                      <td className={c.active ? "good" : "critical"}>
                        {c.active ? "Active" : "Inactive"}
                      </td>
                      <td>
                        {sites
                          .filter((s) => s.customer_id === c.id)
                          .map((s) => s.name)
                          .join(", ") || "—"}
                      </td>
                      <td>
                        {can("users.view") ? (
                          <Link
                            className="btn"
                            to={
                              "/users?customer_id=" + encodeURIComponent(c.id)
                            }
                          >
                            {c.users} users
                          </Link>
                        ) : (
                          c.users
                        )}
                      </td>
                      <td>{c.contact}</td>
                      <td>
                        {can("customers.edit") && (
                          <button onClick={() => open(c)}>
                            <Pencil />
                            Edit
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
              : sites
                  .filter((s) =>
                    matches([s.name, s.code, s.customer].join(" ")),
                  )
                  .map((s) => (
                    <tr key={s.id}>
                      <td>
                        <div className="tools">
                          {s.logo && (
                            <img className="logo" src={s.logo} alt="" />
                          )}
                          <div>
                            {s.name}
                            <small>
                              {s.code} · {s.timezone}
                            </small>
                          </div>
                        </div>
                      </td>
                      <td>{s.customer}</td>
                      <td>{s.location}</td>
                      <td className={s.connected ? "good" : "dim"}>
                        ● {s.connected ? "Online" : "Offline"}
                      </td>
                      <td>
                        {s.gateway_name || "—"}
                        <small>
                          {s.gateway_linked ? "Key assigned" : "No key"}
                        </small>
                      </td>
                      <td>
                        {can("devices.view") ? (
                          <button
                            onClick={() => inspect(s)}
                            title="View areas and devices"
                          >
                            {s.devices_count} devices
                          </button>
                        ) : (
                          s.devices_count
                        )}
                      </td>
                      <td>
                        {can("users.view") ? (
                          <Link
                            className="btn"
                            to={"/users?site_id=" + encodeURIComponent(s.id)}
                          >
                            {s.users_count} users
                          </Link>
                        ) : (
                          s.users_count
                        )}
                      </td>
                      <td>
                        <div className="tools">
                          {root && (
                            <button onClick={() => set(s.id)}>
                              Stats & purge
                            </button>
                          )}
                          {can("sites.edit") && (
                            <button
                              title={"Edit " + s.name}
                              onClick={() => open(s)}
                            >
                              <Pencil />
                              Edit
                            </button>
                          )}
                          {can("sites.delete") && (
                            <button
                              title="Delete factory"
                              className="danger"
                              onClick={async () => {
                                if (
                                  confirm(
                                    "Permanently delete " +
                                      s.name +
                                      " and its dependent data?",
                                  )
                                ) {
                                  await api("sites/" + s.id, "DELETE");
                                  invalidate();
                                }
                              }}
                            >
                              <Trash2 />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
          </tbody>
        </table>
      </div>
      {tree && <Hierarchy factory={tree} close={() => inspect(undefined)} />}
      {purge && <Purge id={purge} close={() => set("")} />}
      {edit && (
        <Modal
          wide
          title={(edit.id ? "Edit " : "Add ") + kind}
          close={() => open(undefined)}
        >
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await api(
                path + (edit.id ? "/" + edit.id : ""),
                edit.id ? "PUT" : "POST",
                edit,
              );
              toast.success(org ? "Customer saved" : "Factory saved");
              open(undefined);
              invalidate();
            }}
          >
            <Picture
              src={edit.logo}
              name={edit.name || kind}
              change={(logo) => update({ logo })}
            />
            <div className="formgrid">
              {input("name", "Name", true)}
              {input("code", org ? "Customer code" : "Factory code")}
              {org ? (
                <>
                  {input("address", "Registered address")}
                  {input("contact", "Contact information")}
                  {input("dashboard_title", "Dashboard title")}
                  <label>
                    Accent color
                    <div className="tools">
                      <input
                        type="color"
                        value={edit.accent || "#22d3ee"}
                        onChange={(e) => update({ accent: e.target.value })}
                      />
                      <button
                        type="button"
                        onClick={() => update({ accent: "" })}
                      >
                        {edit.accent ? "Reset" : "Theme default"}
                      </button>
                    </div>
                  </label>
                  {input("report_header", "Report header")}
                  {input("report_footer", "Report footer")}
                  {root && (
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={!!edit.active}
                        onChange={(e) => update({ active: e.target.checked })}
                      />
                      Active customer
                    </label>
                  )}
                </>
              ) : (
                <>
                  <label>
                    Customer
                    <input
                      list="org-names"
                      value={edit.customer || ""}
                      readOnly={!!edit.id || !root}
                      required
                      onChange={(e) => update({ customer: e.target.value })}
                    />
                    <datalist id="org-names">
                      {customers.map((c) => (
                        <option value={c.name} key={c.id} />
                      ))}
                    </datalist>
                  </label>
                  {input("location", "Location")}
                  {input("timezone", "Timezone", true)}
                  {input("gateway_name", "Gateway name")}
                  {input("branding", "Brand display name")}
                  {input("description", "Description")}
                  {edit.id && can("mimics.view") && (
                    <label>
                      Default mimic
                      <select
                        value={edit.default_mimic || ""}
                        onChange={(e) =>
                          update({ default_mimic: e.target.value || null })
                        }
                      >
                        <option value="">First published screen</option>
                        {screens.map((m) => (
                          <option value={m.id} key={m.id}>
                            {m.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                </>
              )}
            </div>
            <div className="tools mt-4">
              <div className="grow" />
              <button type="button" onClick={() => open(undefined)}>
                Cancel
              </button>
              <button className="primary">Save {kind}</button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
