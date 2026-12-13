import { useMemo, useState } from "react";
import { Link, useParams, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  Copy,
  PenTool,
  Plus,
  Trash2,
  MonitorPlay,
  ZoomIn,
  ZoomOut,
  Scan,
} from "lucide-react";
import { toast } from "sonner";
import { api, invalidate, query } from "../../services/api";
import { Title, Fullscreen, Modal } from "../../components/UI";
import { usePlant, useSparks, useSubscription } from "../../hooks/plant";
import type { Diagram, Listing } from "../../types";
import { Scene } from "./Renderer";
import { normalize, subscriptions } from "./library";
export function Drawing({ d }: { d: Diagram }) {
  const doc = useMemo(() => normalize(d), [d]);
  const { map } = usePlant();
  const missing = doc.widgets.filter((w) => w.tag_id && !map[w.tag_id]).length;
  useSubscription(subscriptions(doc));
  useSparks(
    doc.widgets
      .filter((w) => w.kind === "Mini trend chart")
      .map((w) => w.tag_id)
      .join(","),
  );
  const [scale, set] = useState(1);
  const highlight = new URLSearchParams(location.search).get("highlight") || "";
  return (
    <div className="viewer">
      <div className="tools">
        <button
          title="Zoom out"
          onClick={() => set(Math.max(0.5, scale - 0.25))}
        >
          <ZoomOut />
        </button>
        <button onClick={() => set(1)}>
          <Scan /> Fit
        </button>
        <button title="Zoom in" onClick={() => set(Math.min(5, scale + 0.25))}>
          <ZoomIn />
        </button>
        {missing > 0 && (
          <span className="warning">{missing} missing tag bindings</span>
        )}
      </div>
      <div className="scroll">
        <div style={{ width: scale * 100 + "%", height: scale * 100 + "%" }}>
          <Scene doc={doc} highlight={highlight} />
        </div>
      </div>
    </div>
  );
}
function Runtime({ id }: { id: string }) {
  const { engineer, site } = usePlant();
  const { data, isError } = query<Diagram>("mimics/" + id + "?runtime=true");
  return (
    <div className="runtimeBody">
      <Title title={data?.name || "Mimic screen"}>
        <Link className="btn" to="/mimics">
          <ArrowLeft />
          Screens
        </Link>
        {engineer && (
          <Link className="btn" to={"/mimics/edit/" + id}>
            <PenTool />
            Designer
          </Link>
        )}
        <Fullscreen />
      </Title>
      {data && data.site_id === site.id ? (
        <Drawing d={data} />
      ) : (
        <div className="empty">
          {isError
            ? "Publish this screen before opening runtime."
            : data
              ? "Select the original factory to view this screen."
              : "Loading…"}
        </div>
      )}
    </div>
  );
}
export default function Mimics({ design = false }: { design?: boolean }) {
  const { id } = useParams(),
    { site, at, engineer, can, user } = usePlant(),
    nav = useNavigate();
  const { data } = query<Listing[]>(
    at("mimics" + (!design ? "?runtime=true" : "")),
  );
  const [open, toggle] = useState(false),
    [name, set] = useState("");
  async function create(template?: Listing) {
    const source = template
      ? await api<Diagram>("mimics/" + template.id)
      : undefined;
    const d = await api<Diagram>("mimics", "POST", {
      ...source,
      revision: undefined,
      site_id: site.id,
      name: template ? template.name + " copy" : name,
      widgets: source?.widgets || [],
      bg_width: source?.bg_width || 1440,
      bg_height: source?.bg_height || 810,
    });
    await invalidate("mimics");
    nav("/mimics/edit/" + d.id);
  }
  if (id) return <Runtime id={id} />;
  return (
    <>
      <Title title={design ? "Mimic designer" : "Mimic screens"}>
        {engineer && (
          <>
            {!design && (
              <Link to="/designer" className="btn">
                All drafts
              </Link>
            )}
            {can("designer.create") && user.screen_ids == null && (
              <button className="primary" onClick={() => toggle(true)}>
                <Plus />
                Create mimic
              </button>
            )}
          </>
        )}
      </Title>
      <div className="screenGrid">
        {data?.map((d) => (
          <section className="panel" key={d.id}>
            <Thumbnail id={d.id} design={design} />
            <h2>{d.name}</h2>
            <p>
              {d.objects || 0} objects · Revision {d.revision} ·{" "}
              {d.published ? "Published" : "Draft"}
            </p>
            <div className="tools">
              {can("mimics.view") && d.published && (
                <Link className="btn" to={"/mimics/view/" + d.id}>
                  <MonitorPlay />
                  View
                </Link>
              )}
              {engineer && (
                <>
                  <Link className="btn" to={"/mimics/edit/" + d.id}>
                    <PenTool />
                    Edit
                  </Link>
                  {can("designer.create") && user.screen_ids == null && (
                    <button title="Duplicate screen" onClick={() => create(d)}>
                      <Copy />
                    </button>
                  )}
                  {can("designer.delete") && (
                    <button
                      className="danger"
                      title="Delete screen"
                      onClick={async () => {
                        if (
                          confirm("Delete " + d.name + " and all versions?")
                        ) {
                          await api("mimics/" + d.id, "DELETE");
                          invalidate("mimics");
                          toast.success("Screen deleted");
                        }
                      }}
                    >
                      <Trash2 />
                    </button>
                  )}
                </>
              )}
            </div>
          </section>
        ))}
      </div>
      {!data?.length && (
        <div className="empty">
          No {design ? "" : "published "}screens at this factory
        </div>
      )}
      {open && (
        <Modal title="Create mimic" close={() => toggle(false)}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              create();
            }}
          >
            <label>
              Screen name
              <input
                required
                value={name}
                onChange={(e) => set(e.target.value)}
              />
            </label>
            <button className="primary">Create & edit</button>
          </form>
        </Modal>
      )}
    </>
  );
}
function Thumbnail({ id, design }: { id: string; design: boolean }) {
  const { data } = query<Diagram>(
    "mimics/" + id + (design ? "" : "?runtime=true"),
  );
  return (
    <div className="thumb">{data && <Scene doc={normalize(data)} grid />}</div>
  );
}
