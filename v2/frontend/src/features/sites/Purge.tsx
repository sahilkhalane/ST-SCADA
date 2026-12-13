import { useState } from "react";
import { DateTime } from "luxon";
import { toast } from "sonner";
import { api, query, invalidate } from "../../services/api";
import { Modal } from "../../components/UI";
import { usePlant } from "../../hooks/plant";
export function Purge({ id, close }: { id: string; close: () => void }) {
  const site = usePlant().sites.find((s) => s.id === id)!;
  const data = query<Record<string, number>>("sites/" + id + "/stats").data;
  const [opts, set] = useState<Record<string, boolean>>({
      readings: true,
      alarms: true,
      active_too: false,
      ingest_log: false,
    }),
    [before, pick] = useState("");
  return (
    <Modal title={"Purge · " + site.name} close={close}>
      <dl>
        {Object.entries(data || {}).map(([key, x]) => (
          <div key={key}>
            <dt>{key}</dt>
            <dd>{x}</dd>
          </div>
        ))}
      </dl>
      {Object.keys(opts).map((k) => (
        <label className="check" key={k}>
          <input
            type="checkbox"
            checked={opts[k]}
            onChange={(e) => set({ ...opts, [k]: e.target.checked })}
          />
          {k === "active_too" ? "Include active alarms" : k.replace("_", " ")}
        </label>
      ))}
      <label>
        Before · {site.timezone} (blank for all dates)
        <input
          type="datetime-local"
          value={before}
          onChange={(e) => pick(e.target.value)}
        />
      </label>
      <button
        className="danger"
        onClick={async () => {
          if (
            confirm("Permanently purge selected data at " + site.name + "?")
          ) {
            const r = await api<{ deleted: Record<string, number> }>(
              "sites/" + id + "/purge",
              "POST",
              {
                ...opts,
                before: before
                  ? DateTime.fromISO(before, { zone: site.timezone })
                      .toUTC()
                      .toISO()
                  : null,
              },
            );
            toast.success("Deleted " + JSON.stringify(r.deleted));
            invalidate();
            close();
          }
        }}
      >
        Purge selected data
      </button>
    </Modal>
  );
}
