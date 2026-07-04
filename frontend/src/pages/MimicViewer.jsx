import React, { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { api } from "../lib/api";
import { useScadaWS } from "../lib/useScadaWS";
import { ArrowLeft, Pencil } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { MimicWidget } from "./MimicEditor";

export default function MimicViewer() {
  const { id } = useParams();
  const { user } = useAuth();
  const [mimic, setMimic] = useState(null);
  const [tags, setTags] = useState([]);

  useEffect(() => {
    let mounted = true;
    const load = async () => {
      try {
        const { data } = await api.get(`/mimics/${id}`);
        if (!mounted) return;
        setMimic(data);
        const t = await api.get("/tags", { params: { site_id: data.site_id } });
        if (mounted) setTags(t.data);
      } catch {}
    };
    load();
    const iv = setInterval(load, 8000);
    return () => { mounted = false; clearInterval(iv); };
  }, [id]);

  useScadaWS((msg) => {
    if (msg.type === "tag_update") {
      setTags((prev) => prev.map(t => t.id === msg.tag_id ? { ...t, current_value: msg.value, current_status: msg.status } : t));
    }
  });

  if (!mimic) return <div className="text-[#9BA4B5] font-mono-metric">LOADING…</div>;
  const tagById = Object.fromEntries(tags.map(t => [t.id, t]));

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div className="flex items-center gap-3">
          <Link to="/mimics" className="text-[#9BA4B5] hover:text-[#E3E8EE]"><ArrowLeft size={18} /></Link>
          <div>
            <div className="scada-label">LIVE MIMIC</div>
            <h1 className="font-heading font-black text-2xl tracking-tight">{mimic.name}</h1>
          </div>
        </div>
        {user?.role === "admin" && (
          <Link to={`/mimics/edit/${id}`} className="border border-[#00E5FF] text-[#00E5FF] hover:bg-[#00E5FF]/10 px-4 py-2 font-mono-metric uppercase tracking-wider text-xs flex items-center gap-2"><Pencil size={12} /> Edit</Link>
        )}
      </div>

      <div className="w-full max-h-[85vh] overflow-auto border border-[#2C3238]">
        <div
          data-testid="mimic-viewer-canvas"
          className="relative"
          style={{
            width: mimic.bg_width ? `${mimic.bg_width}px` : "1600px",
            height: mimic.bg_height ? `${mimic.bg_height}px` : "900px",
            backgroundColor: "#0B0D0F",
            backgroundImage: mimic.background_url
              ? `linear-gradient(rgba(11,13,15,${mimic.bg_opacity ?? 0.55}), rgba(11,13,15,${mimic.bg_opacity ?? 0.55})), url(${mimic.background_url})`
              : "none",
            backgroundRepeat: "no-repeat",
            backgroundSize: mimic.bg_width ? `${mimic.bg_width}px ${mimic.bg_height}px` : "cover",
            backgroundPosition: "top left",
          }}
        >
          {(mimic.widgets || []).map(w => (
            <MimicWidget key={w.id} w={w} tag={tagById[w.tag_id]} />
          ))}
          {(!mimic.widgets || mimic.widgets.length === 0) && (
            <div className="absolute inset-0 flex items-center justify-center text-[#5A6573] font-mono-metric text-sm">
              NO WIDGETS CONFIGURED
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
