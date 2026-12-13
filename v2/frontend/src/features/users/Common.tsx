import { useState } from "react";
import { usePlant } from "../../hooks/plant";
import { api, query, invalidate } from "../../services/api";
import { toast } from "sonner";
import { Monitor, ShieldCheck } from "lucide-react";
import type { Catalogue, Listing } from "../../types";

export const labels: Record<string, string> = {
  dashboard: "Dashboard",
  mimics: "Mimic Viewer",
  designer: "Mimic Designer",
  sites: "Factories",
  ingestion: "Gateway Ingestion",
  audit: "Audit logs",
};
export const label = (s: string) =>
  labels[s] || s.replaceAll("_", " ").replace(/^./, (x) => x.toUpperCase());
export function Picture({
  src = "",
  name,
  change,
}: {
  src?: string;
  name: string;
  change: (x: string) => void;
}) {
  return (
    <div className="picture">
      {src ? <img src={src} alt={name} /> : <b>{name[0] || "•"}</b>}
      <label className="btn">
        Upload image
        <input
          type="file"
          hidden
          accept="image/png,image/jpeg,image/webp"
          onChange={async (e) => {
            const file = e.target.files?.[0];
            if (!file) return;
            try {
              const img = await createImageBitmap(file);
              const a = document.createElement("canvas"),
                k = Math.min(1, 384 / Math.max(img.width, img.height));
              a.width = Math.max(1, img.width * k);
              a.height = Math.max(1, img.height * k);
              a.getContext("2d")!.drawImage(img, 0, 0, a.width, a.height);
              img.close();
              change(a.toDataURL("image/webp", 0.86));
            } catch {
              toast.error("Choose a valid PNG, JPEG or WebP image");
            }
          }}
        />
      </label>
      {src && (
        <button type="button" className="ghost" onClick={() => change("")}>
          Remove
        </button>
      )}
    </div>
  );
}
export function Sessions({
  id = "me",
  manage = true,
}: {
  id?: string;
  manage?: boolean;
}) {
  const { time } = usePlant();
  const path = "users/" + id + "/sessions";
  const { data } = query<
    {
      id: string;
      agent: string;
      created_at: string;
      expires: string;
      current: boolean;
    }[]
  >(path, 15000);
  async function revoke(session = "", current = false) {
    if (!session && !confirm("Sign out all sessions for this account?")) return;
    await api(path + "?session=" + session, "DELETE");
    if (current || (!session && id === "me")) {
      location.reload();
      return;
    }
    toast.success("Access revoked");
    invalidate("users");
  }
  return (
    <div>
      <div className="tools">
        <ShieldCheck />
        <strong>{data?.length || 0} active sessions</strong>
        <div className="grow" />
        {manage && !!data?.length && (
          <button type="button" onClick={() => revoke()}>
            Revoke all
          </button>
        )}
      </div>
      {data?.map((r) => (
        <div className="sessionRow" key={r.id}>
          <Monitor />
          <div>
            <strong>
              {r.current ? "This device" : "Signed in"} ·{" "}
              {time(r.created_at, true)}
            </strong>
            <small>{r.agent || "API session"}</small>
            <small>Expires {time(r.expires, true)}</small>
          </div>
          {manage && (
            <button type="button" onClick={() => revoke(r.id, r.current)}>
              Revoke
            </button>
          )}
        </div>
      ))}
    </div>
  );
}
export function ScreenPicker({
  site,
  selected,
  onChange,
}: {
  site: string;
  selected: string[];
  onChange: (s: string[]) => void;
}) {
  const data = query<Listing[]>(
    "users/screens?site_id=" + encodeURIComponent(site),
  ).data;
  return (
    <>
      {data?.map((r) => (
        <label key={r.id} className="check">
          <input
            type="checkbox"
            checked={selected.includes(r.id)}
            onChange={(e) =>
              onChange(
                e.target.checked
                  ? [...selected, r.id]
                  : selected.filter((i) => i !== r.id),
              )
            }
          />
          {r.name}
        </label>
      ))}
    </>
  );
}
export function Matrix({
  catalogue,
  base,
  overrides = {},
  onChange,
  override,
}: {
  catalogue: Catalogue;
  base: string[];
  overrides?: Record<string, boolean>;
  onChange?: (v: string[]) => void;
  override?: (k: string, v: boolean | null) => void;
}) {
  return (
    <div className="scroll matrix">
      <table>
        <thead>
          <tr>
            <th>Module</th>
            {catalogue.actions.map((k) => (
              <th key={k}>{label(k)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {catalogue.modules.map((m) => (
            <tr key={m}>
              <th>{label(m)}</th>
              {catalogue.actions.map((a) => {
                const k = m + "." + a,
                  has = base.includes(k);
                return (
                  <td key={a}>
                    {override ? (
                      <button
                        type="button"
                        aria-label={k}
                        className={
                          overrides[k] === false
                            ? "critical"
                            : overrides[k]
                              ? "good"
                              : "ghost"
                        }
                        title="Cycle through inherited, allow and deny"
                        onClick={() =>
                          override(
                            k,
                            overrides[k] === undefined
                              ? true
                              : overrides[k]
                                ? false
                                : null,
                          )
                        }
                      >
                        {overrides[k] === undefined
                          ? has
                            ? "✓"
                            : "·"
                          : overrides[k]
                            ? "+"
                            : "−"}
                      </button>
                    ) : (
                      <input
                        type="checkbox"
                        aria-label={k}
                        checked={has}
                        disabled={!onChange}
                        onChange={(e) =>
                          onChange?.(
                            e.target.checked
                              ? [...base, k]
                              : base.filter((x) => x !== k),
                          )
                        }
                      />
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
