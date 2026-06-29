import React, { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Download, FileBarChart2 } from "lucide-react";

const fmtLocal = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

export default function Reports() {
  const [tags, setTags] = useState([]);
  const [tagId, setTagId] = useState("");
  const [startDt, setStartDt] = useState(fmtLocal(new Date(Date.now() - 60 * 60 * 1000)));
  const [endDt, setEndDt] = useState(fmtLocal(new Date()));
  const [rows, setRows] = useState([]);
  const [tag, setTag] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.get("/tags").then(({ data }) => {
      setTags(data);
      if (data[0]) setTagId(data[0].id);
    });
  }, []);

  const setPreset = (mins) => {
    const end = new Date();
    const start = new Date(Date.now() - mins * 60 * 1000);
    setStartDt(fmtLocal(start)); setEndDt(fmtLocal(end));
  };

  const run = async () => {
    if (!tagId) return;
    setLoading(true);
    try {
      const params = { start: new Date(startDt).toISOString(), end: new Date(endDt).toISOString() };
      const { data } = await api.get(`/tags/${tagId}/history`, { params });
      setTag(data.tag);
      setRows(data.readings);
    } finally { setLoading(false); }
  };

  const stats = rows.length ? {
    count: rows.length,
    min: Math.min(...rows.map(r => r.value)).toFixed(2),
    max: Math.max(...rows.map(r => r.value)).toFixed(2),
    avg: (rows.reduce((a, r) => a + r.value, 0) / rows.length).toFixed(2),
  } : null;

  const download = () => {
    if (!rows.length) return;
    const header = `# Report — ${tag?.name}\n# Range: ${startDt} → ${endDt}\n# Unit: ${tag?.unit || ""}\ntimestamp,value,status,unit\n`;
    const csv = header + rows.map(r => `${r.ts},${r.value},${r.status},${tag?.unit || ""}`).join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${tag?.name?.replace(/\s+/g, "_")}_${startDt}_${endDt}.csv`.replace(/:/g, "-");
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div>
        <div className="scada-label">DATA EXPORT</div>
        <h1 className="font-heading font-black text-4xl tracking-tighter">Reports</h1>
      </div>

      <div className="scada-panel p-5 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div>
            <div className="scada-label mb-1">TAG</div>
            <select value={tagId} onChange={(e) => setTagId(e.target.value)} data-testid="report-tag-select" className="border px-3 py-2 text-sm font-mono-metric w-full">
              {tags.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </div>
          <div>
            <div className="scada-label mb-1">START DATE/TIME</div>
            <input type="datetime-local" value={startDt} onChange={(e) => setStartDt(e.target.value)} data-testid="report-start" className="border px-3 py-2 text-sm font-mono-metric w-full" />
          </div>
          <div>
            <div className="scada-label mb-1">END DATE/TIME</div>
            <input type="datetime-local" value={endDt} onChange={(e) => setEndDt(e.target.value)} data-testid="report-end" className="border px-3 py-2 text-sm font-mono-metric w-full" />
          </div>
          <div className="flex items-end gap-1">
            <button onClick={run} disabled={loading} data-testid="report-generate" className="border border-[#00E5FF] text-[#00E5FF] hover:bg-[#00E5FF]/10 px-4 py-2 font-mono-metric uppercase tracking-wider text-xs disabled:opacity-50 flex-1">
              {loading ? "…" : "GENERATE"}
            </button>
            <button onClick={download} disabled={!rows.length} data-testid="report-download" className="border border-[#2C3238] text-[#9BA4B5] hover:text-[#E3E8EE] hover:border-[#E3E8EE] px-3 py-2 font-mono-metric uppercase tracking-wider text-xs disabled:opacity-30">
              <Download size={12} />
            </button>
          </div>
        </div>
        <div className="flex gap-1 flex-wrap" data-testid="report-presets">
          {[
            ["LAST 15M", 15], ["LAST 1H", 60], ["LAST 4H", 240], ["LAST 12H", 720], ["LAST 24H", 1440],
          ].map(([lbl, m]) => (
            <button key={m} onClick={() => setPreset(m)} className="border border-[#2C3238] text-[#9BA4B5] hover:text-[#00E5FF] hover:border-[#00E5FF] px-3 py-1.5 font-mono-metric uppercase tracking-wider text-[10px]">{lbl}</button>
          ))}
        </div>
      </div>

      {stats && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-1">
          {[["SAMPLES", stats.count], ["MIN", `${stats.min}${tag?.unit || ""}`], ["MAX", `${stats.max}${tag?.unit || ""}`], ["AVG", `${stats.avg}${tag?.unit || ""}`]].map(([l, v]) => (
            <div key={l} className="scada-panel p-4">
              <div className="scada-label">{l}</div>
              <div className="font-mono-metric text-2xl text-[#E3E8EE] mt-1">{v}</div>
            </div>
          ))}
        </div>
      )}

      <div className="scada-panel">
        <div className="grid grid-cols-12 px-4 py-3 border-b border-[#2C3238] scada-label">
          <div className="col-span-5">TIMESTAMP</div>
          <div className="col-span-3">VALUE</div>
          <div className="col-span-2">UNIT</div>
          <div className="col-span-2">STATUS</div>
        </div>
        {rows.length === 0 && (
          <div className="px-4 py-10 text-center text-[#5A6573] font-mono-metric text-sm">
            <FileBarChart2 className="inline mr-2" size={14} /> Pick a date range and click GENERATE
          </div>
        )}
        {rows.slice(-500).reverse().map((r, i) => (
          <div key={i} className="grid grid-cols-12 px-4 py-2 border-b border-[#2C3238]/60 text-xs font-mono-metric hover:bg-[#1E2226]/40">
            <div className="col-span-5 text-[#9BA4B5]">{new Date(r.ts).toLocaleString()}</div>
            <div className="col-span-3 text-[#E3E8EE]">{r.value}</div>
            <div className="col-span-2 text-[#9BA4B5]">{tag?.unit}</div>
            <div className="col-span-2 uppercase" style={{ color: r.status === "critical" ? "#FF3B30" : r.status === "warning" ? "#FFB300" : "#00E676" }}>{r.status}</div>
          </div>
        ))}
        {rows.length > 500 && (
          <div className="px-4 py-2 text-center text-[#5A6573] font-mono-metric text-[10px]">Showing latest 500 of {rows.length}. Download CSV for full export.</div>
        )}
      </div>
    </div>
  );
}
