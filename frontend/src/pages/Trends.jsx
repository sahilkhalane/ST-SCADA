import React, { useEffect, useState } from "react";
import { api } from "../lib/api";
import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis
} from "recharts";

export default function Trends() {
  const [tags, setTags] = useState([]);
  const [tagId, setTagId] = useState("");
  const [minutes, setMinutes] = useState(15);
  const [data, setData] = useState([]);
  const [tag, setTag] = useState(null);

  useEffect(() => {
    api.get("/tags").then(({ data }) => {
      const analog = data.filter(t => t.tag_type === "analog");
      setTags(analog);
      if (analog[0]) setTagId(analog[0].id);
    });
  }, []);

  useEffect(() => {
    if (!tagId) return;
    let mounted = true;
    const load = async () => {
      try {
        const { data } = await api.get(`/tags/${tagId}/history`, { params: { minutes } });
        if (!mounted) return;
        setTag(data.tag);
        setData(data.readings.map(r => ({ ts: new Date(r.ts).toLocaleTimeString(), v: r.value, status: r.status })));
      } catch {}
    };
    load();
    const iv = setInterval(load, 2000);
    return () => { mounted = false; clearInterval(iv); };
  }, [tagId, minutes]);

  return (
    <div className="space-y-6">
      <div>
        <div className="scada-label">HISTORICAL ANALYSIS</div>
        <h1 className="font-heading font-black text-4xl tracking-tighter">Trends</h1>
      </div>

      <div className="flex flex-wrap gap-3 items-end">
        <div>
          <div className="scada-label mb-1">TAG</div>
          <select value={tagId} onChange={(e) => setTagId(e.target.value)} data-testid="trend-tag-select" className="border px-3 py-2 text-sm font-mono-metric min-w-[260px]">
            {tags.map(t => <option key={t.id} value={t.id}>{t.name} ({t.unit})</option>)}
          </select>
        </div>
        <div>
          <div className="scada-label mb-1">WINDOW</div>
          <div className="flex gap-1">
            {[5, 15, 60, 240, 720].map(m => (
              <button
                key={m}
                onClick={() => setMinutes(m)}
                data-testid={`window-${m}`}
                className={`px-3 py-2 border font-mono-metric text-xs ${minutes === m ? "border-[#00E5FF] text-[#00E5FF]" : "border-[#2C3238] text-[#9BA4B5]"}`}
              >
                {m < 60 ? `${m}m` : `${m / 60}h`}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="scada-panel p-4">
        <div className="flex justify-between items-baseline mb-4">
          <div>
            <div className="scada-label">{tag?.name}</div>
            <div className="font-mono-metric text-5xl text-[#E3E8EE]">
              {tag?.current_value?.toFixed?.(2) ?? "—"} <span className="text-base text-[#9BA4B5]">{tag?.unit}</span>
            </div>
          </div>
          <div className="text-right">
            <div className="scada-label">SAMPLES</div>
            <div className="font-mono-metric text-2xl">{data.length}</div>
          </div>
        </div>
        <div className="h-80">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data}>
              <defs>
                <linearGradient id="trendGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#00E5FF" stopOpacity={0.6} />
                  <stop offset="100%" stopColor="#00E5FF" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="#2C3238" strokeDasharray="2 4" />
              <XAxis dataKey="ts" stroke="#5A6573" tick={{ fontSize: 10, fontFamily: "IBM Plex Mono" }} interval="preserveStartEnd" minTickGap={50} />
              <YAxis stroke="#5A6573" tick={{ fontSize: 10, fontFamily: "IBM Plex Mono" }} domain={["auto", "auto"]} />
              <Tooltip contentStyle={{ background: "#0B0D0F", border: "1px solid #2C3238", borderRadius: 0, fontFamily: "IBM Plex Mono", fontSize: 12 }} />
              <Area dataKey="v" stroke="#00E5FF" fill="url(#trendGrad)" strokeWidth={2} isAnimationActive={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
