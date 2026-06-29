import React, { useEffect, useState } from "react";
import { api, formatApiError } from "../lib/api";
import { Modal, Field, inputCls, PrimaryBtn, GhostBtn, DangerBtn, DataTable } from "../components/DataTable";
import { toast } from "sonner";

const empty = { email: "", password: "", name: "", role: "client", site_id: "" };

export default function Users() {
  const [rows, setRows] = useState([]);
  const [sites, setSites] = useState([]);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(empty);

  const load = () => api.get("/users").then(({ data }) => setRows(data));
  useEffect(() => {
    load();
    api.get("/sites").then(({ data }) => setSites(data));
  }, []);

  const save = async (e) => {
    e.preventDefault();
    try {
      const payload = { ...form, site_id: form.site_id || null };
      await api.post("/auth/register", payload);
      toast.success("User created");
      setOpen(false); setForm(empty); load();
    } catch (e) { toast.error(formatApiError(e)); }
  };

  const remove = async (id) => {
    if (!confirm("Delete user?")) return;
    try { await api.delete(`/users/${id}`); load(); toast.success("Deleted"); }
    catch (e) { toast.error(formatApiError(e)); }
  };

  const siteName = (id) => sites.find(s => s.id === id)?.name || "—";

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-end">
        <div>
          <div className="scada-label">ACCESS CONTROL</div>
          <h1 className="font-heading font-black text-4xl tracking-tighter">Users</h1>
        </div>
        <PrimaryBtn data-testid="add-user-btn" onClick={() => { setForm(empty); setOpen(true); }}>+ Add User</PrimaryBtn>
      </div>

      <DataTable
        testId="users-table"
        columns={[
          { key: "name", label: "NAME" },
          { key: "email", label: "EMAIL" },
          { key: "role", label: "ROLE", render: r => <span className="font-mono-metric uppercase text-[10px]" style={{ color: r.role === "admin" ? "#00E5FF" : "#9BA4B5" }}>{r.role}</span> },
          { key: "site_id", label: "SITE", render: r => siteName(r.site_id) },
        ]}
        rows={rows}
        actions={(r) => <DangerBtn data-testid={`del-user-${r.id}`} onClick={() => remove(r.id)}>Del</DangerBtn>}
      />

      <Modal open={open} onClose={() => setOpen(false)} title="Add User" testId="user-modal">
        <form onSubmit={save}>
          <Field label="Name"><input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className={inputCls()} data-testid="user-name" /></Field>
          <Field label="Email"><input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className={inputCls()} data-testid="user-email" /></Field>
          <Field label="Password"><input required type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className={inputCls()} data-testid="user-password" /></Field>
          <Field label="Role">
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} className={inputCls()} data-testid="user-role">
              <option value="client">Client (Factory Owner)</option>
              <option value="admin">Admin</option>
            </select>
          </Field>
          <Field label="Site (for client)">
            <select value={form.site_id} onChange={(e) => setForm({ ...form, site_id: e.target.value })} className={inputCls()}>
              <option value="">— none —</option>
              {sites.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </Field>
          <div className="flex justify-end gap-2 mt-4"><PrimaryBtn type="submit" data-testid="save-user">Save</PrimaryBtn></div>
        </form>
      </Modal>
    </div>
  );
}
