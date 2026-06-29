import React, { useEffect, useState } from "react";
import { api, formatApiError } from "../lib/api";
import { Modal, Field, inputCls, PrimaryBtn, GhostBtn, DangerBtn, DataTable } from "../components/DataTable";
import { toast } from "sonner";

const empty = { name: "", customer: "", location: "", description: "" };

export default function Sites() {
  const [rows, setRows] = useState([]);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(empty);
  const [editId, setEditId] = useState(null);

  const load = () => api.get("/sites").then(({ data }) => setRows(data));
  useEffect(() => { load(); }, []);

  const save = async (e) => {
    e.preventDefault();
    try {
      if (editId) await api.put(`/sites/${editId}`, form);
      else await api.post("/sites", form);
      toast.success(editId ? "Site updated" : "Site created");
      setOpen(false); setForm(empty); setEditId(null); load();
    } catch (e) { toast.error(formatApiError(e)); }
  };

  const remove = async (id) => {
    if (!confirm("Delete site and ALL related devices/tags?")) return;
    await api.delete(`/sites/${id}`);
    toast.success("Deleted");
    load();
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-end">
        <div>
          <div className="scada-label">CUSTOMER MANAGEMENT</div>
          <h1 className="font-heading font-black text-4xl tracking-tighter">Sites</h1>
        </div>
        <PrimaryBtn onClick={() => { setForm(empty); setEditId(null); setOpen(true); }} data-testid="add-site-btn">+ Add Site</PrimaryBtn>
      </div>

      <DataTable
        testId="sites-table"
        columns={[
          { key: "name", label: "NAME" },
          { key: "customer", label: "CUSTOMER" },
          { key: "location", label: "LOCATION" },
          { key: "description", label: "DESC" },
        ]}
        rows={rows}
        actions={(r) => (
          <>
            <GhostBtn data-testid={`edit-site-${r.id}`} onClick={() => { setForm(r); setEditId(r.id); setOpen(true); }}>Edit</GhostBtn>
            <DangerBtn data-testid={`del-site-${r.id}`} onClick={() => remove(r.id)}>Del</DangerBtn>
          </>
        )}
      />

      <Modal open={open} onClose={() => setOpen(false)} title={editId ? "Edit Site" : "Create Site"} testId="site-modal">
        <form onSubmit={save}>
          <Field label="Name"><input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className={inputCls()} data-testid="site-name" /></Field>
          <Field label="Customer"><input required value={form.customer} onChange={(e) => setForm({ ...form, customer: e.target.value })} className={inputCls()} data-testid="site-customer" /></Field>
          <Field label="Location"><input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} className={inputCls()} /></Field>
          <Field label="Description"><textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className={inputCls()} rows={3} /></Field>
          <div className="flex justify-end gap-2 mt-4"><PrimaryBtn type="submit" data-testid="save-site">Save</PrimaryBtn></div>
        </form>
      </Modal>
    </div>
  );
}
