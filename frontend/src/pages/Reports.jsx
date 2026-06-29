import React, { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Download, FileBarChart2 } from "lucide-react";

export default function Reports() {
  const [tags, setTags] = useState([]);
  const [tagId, setTagId] = useState("");
  const [minutes, setMinutes] = useState(60);
  const [rows, setRows] = useState([]);
  const [tag, setTag] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.get("/tags").then(({ data }) => {
      setTags(data);
      if (data[0]) setTagId(data[0].id);
    });
  }, []);

  const run = async () => {
    if (!tagId) return;
    setLoading(true);
    try {
      const { data } = await api.get(`/tags/${tagId}/history`, { params: { minutes } });
      setTag(data.tag);
      setRows(data.readings);
    } finally { setLoading(false); }
  };

  const download = () => {
    if (!rows.length) return;
    const csv = ["timestamp,value,status,unit", ...rows.map(r => `${r.ts},${r.value},${r.status},${tag?.unit || ""}`)].join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${tag?.name?.replace(/\s+/g, "_")}_${Date.now()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div>
        <div className="scada-label">DATA EXPORT</div>
        <h1 className="font-heading font-black text-4xl tracking-tighter">Reports</h1>
      </div>

      <div className="scada-panel p-5 flex flex-wrap gap-4 items-end">
        <div>
          <div className="scada-label mb-1">TAG</div>
          <select value={tagId} onChange={(e) => setTagId(e.target.value)} data-testid="report-tag-select" className="border px-3 py-2 text-sm font-mono-metric min-w-[260px]">
            {tags.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </div>
        <div>
          <div className="scada-label mb-1">WINDOW (MINUTES)</div>
          <input type="number" value={minutes} onChange={(e) => setMinutes(parseInt(e.target.value) || 60)} className="border px-3 py-2 text-sm font-mono-metric w-32" data-testid="report-window" />
        </div>
        <button onClick={run} disabled={loading} data-testid="report-generate" className="border border-[#00E5FF] text-[#00E5FF] hover:bg-[#00E5FF]/10 px-5 py-2 font-mono-metric uppercase tracking-wider text-xs disabled:opacity-50">
          {loading ? "GENERATING…" : "GENERATE"}
        </button>
        <button onClick={download} disabled={!rows.length} data-testid="report-download" className="border border-[#2C3238] text-[#9BA4B5] hover:text-[#E3E8EE] hover:border-[#E3E8EE] px-5 py-2 font-mono-metric uppercase tracking-wider text-xs disabled:opacity-30 flex items-center gap-2">
          <Download size={12} /> CSV
        </button>
      </div>

      <div className="scada-panel">
        <div className="grid grid-cols-12 px-4 py-3 border-b border-[#2C3238] scada-label">
          <div className="col-span-5">TIMESTAMP</div>
          <div className="col-span-3">VALUE</div>
          <div className="col-span-2">UNIT</div>
          <div className="col-span-2">STATUS</div>
        </div>
        {rows.length === 0 && (
          <div className="px-4 py-10 text-center text-[#5A6573] font-mono-metric text-sm">
            <FileBarChart2 className="inline mr-2" size={14} /> Run a report to view samples
          </div>
        )}
        {rows.slice(-200).reverse().map((r, i) => (
          <div key={i} className="grid grid-cols-12 px-4 py-2 border-b border-[#2C3238]/60 text-xs font-mono-metric hover:bg-[#1E2226]/40">
            <div className="col-span-5 text-[#9BA4B5]">{new Date(r.ts).toLocaleString()}</div>
            <div className="col-span-3 text-[#E3E8EE]">{r.value}</div>
            <div className="col-span-2 text-[#9BA4B5]">{tag?.unit}</div>
            <div className="col-span-2 uppercase" style={{ color: r.status === "critical" ? "#FF3B30" : r.status === "warning" ? "#FFB300" : "#00E676" }}>{r.status}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
