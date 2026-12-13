import { useState } from "react";
import { Copy, Plus, ShieldCheck, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Title } from "../../components/UI";
import { api, query, invalidate } from "../../services/api";
import type { Catalogue, Role } from "../../types";
import { Matrix } from "./Common";
import { usePlant } from "../../hooks/plant";
export default function Roles() {
  const { data } = query<Catalogue>("roles"),
    { root } = usePlant();
  const [edit, set] = useState<Role>();
  if (!data) return <div className="empty">Loading roles…</div>;
  const current =
    edit || data.roles.find((r) => r.name === "operator") || data.roles[0];
  const create = (permissions: string[] = []) =>
    set({ name: "", label: "", permissions, builtin: false });
  const writable = root && !current?.builtin;
  return (
    <>
      <Title title="Roles & permissions">
        {root && (
          <button className="primary" onClick={() => create()}>
            <Plus />
            Create role
          </button>
        )}
      </Title>
      <div className="roleLayout">
        <div className="panel roleList">
          {data.roles.map((r) => (
            <button
              className={r.name === current?.name ? "on" : "ghost"}
              onClick={() => set(r)}
              key={r.name}
            >
              <ShieldCheck size={16} />
              <span>
                {r.label}
                <small>
                  {r.builtin ? "Built-in" : "Custom"} · {r.permissions.length}{" "}
                  grants
                </small>
              </span>
            </button>
          ))}
        </div>
        {current && (
          <section className="panel accessPanel">
            <div className="tools">
              {writable ? (
                <input
                  aria-label="Role name"
                  placeholder="Role name"
                  value={current.label}
                  onChange={(e) => set({ ...current, label: e.target.value })}
                />
              ) : (
                <h2>{current.label}</h2>
              )}
              <div className="grow" />
              {root && (
                <button onClick={() => create(current.permissions)}>
                  <Copy />
                  Duplicate
                </button>
              )}
              {writable && current.name && (
                <button
                  className="danger"
                  title="Delete role"
                  onClick={async () => {
                    if (confirm("Delete this unassigned role?")) {
                      await api("roles/" + current.name, "DELETE");
                      set(undefined);
                      invalidate("roles");
                    }
                  }}
                >
                  <Trash2 />
                </button>
              )}
              {writable && (
                <button
                  className="primary"
                  disabled={!current.label.trim()}
                  onClick={async () => {
                    const r = await api<Role>(
                      current.name ? "roles/" + current.name : "roles",
                      current.name ? "PUT" : "POST",
                      current,
                    );
                    set(r);
                    invalidate("roles");
                    invalidate("users");
                    toast.success("Role saved");
                  }}
                >
                  Save role
                </button>
              )}
            </div>
            <p>
              View enables a module. Select its additional actions separately.
              Super Admins retain platform administration. Backups and
              diagnostics are reserved for future tools.
            </p>
            <Matrix
              catalogue={data}
              base={current.permissions}
              onChange={
                writable
                  ? (permissions) => set({ ...current, permissions })
                  : undefined
              }
            />
          </section>
        )}
      </div>
    </>
  );
}
