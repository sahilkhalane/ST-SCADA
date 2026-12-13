import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Bell,
  ArrowUpRight,
  CheckCheck,
  Network,
  ChevronRight,
} from "lucide-react";
import { Modal, Status, Title } from "../../components/UI";
import { api, invalidate, query } from "../../services/api";
import { usePlant } from "../../hooks/plant";
import type { Alarm } from "../../types";
const filters = {
  active: "Active",
  all: "History",
  ack: "Acknowledged",
  unack: "Unacknowledged",
  cleared: "Cleared",
};
export function duration(t: number) {
  return [Math.floor(t / 3600), Math.floor(t / 60) % 60, Math.floor(t) % 60]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
}
export default function Alarms({ compact = false }: { compact?: boolean }) {
  const { at, time, user, screens, detail, map } = usePlant(),
    nav = useNavigate();
  const [filter, set] = useState("active"),
    [offset, page] = useState(0),
    [ack, open] = useState<Alarm>(),
    [note, write] = useState("");
  const data =
    query<Alarm[]>(
      at(`alarms?filter=${filter}&offset=${offset}&limit=100`),
      3000,
    ).data || [];
  const show = (a: Alarm) => {
    const diagram = screens.find((x) => x.bindings.includes(a.tag_id));
    if (diagram)
      nav(
        "/mimics/view/" +
          diagram.id +
          "?highlight=" +
          encodeURIComponent(a.tag_id),
      );
    else detail(a.tag_id);
  };
  return (
    <>
      {!compact && (
        <Title title="Alarms">
          <div className="seg">
            {Object.entries(filters).map(([key, name]) => (
              <button
                key={key}
                onClick={() => {
                  set(key);
                  page(0);
                }}
                className={filter === key ? "on" : ""}
              >
                {name}
              </button>
            ))}
          </div>
        </Title>
      )}
      <section className="panel alarmTable">
        {compact && (
          <div className="panelHead">
            <Bell />
            Active alarms{" "}
            <b className="counter">
              {data.length}
              {data.length === 100 ? "+" : ""}
            </b>
            <Link to="/alarms">
              View all <ArrowUpRight size={15} />
            </Link>
          </div>
        )}
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Severity",
                  "Tag name",
                  "Equipment",
                  "Trigger value",
                  "Occurred",
                  "Duration",
                  ...(compact
                    ? []
                    : ["Escalated", "Cleared", "Operator / notes"]),
                  "Acknowledgement",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(compact ? data.slice(0, 3) : data).map((a) => (
                <tr key={a.id} onClick={() => show(a)} className="click">
                  <td>
                    <Status state={a.severity} />
                  </td>
                  <td>
                    {a.tag_name}{" "}
                    {screens.some((x) => x.bindings.includes(a.tag_id)) && (
                      <Network
                        size={13}
                        className="inline ml-1 text-slate-500"
                      />
                    )}
                  </td>
                  <td>{a.equipment}</td>
                  <td className={"mono " + a.severity}>
                    {a.value.toFixed(map[a.tag_id]?.precision ?? 2)} {a.unit}
                  </td>
                  <td className="mono">{time(a.ts, !compact)}</td>
                  <td className="mono">{duration(a.duration)}</td>
                  {!compact && (
                    <>
                      <td>
                        {a.escalated_at
                          ? time(a.escalated_at, true) +
                            " · " +
                            a.escalated_value
                          : "—"}
                      </td>
                      <td>{a.active ? "Active" : time(a.cleared_at, true)}</td>
                      <td className="wrap">
                        {a.ack_by} {a.ack_note}
                      </td>
                    </>
                  )}
                  <td>
                    {a.acknowledged ? (
                      <span className="good">
                        Acknowledged {compact ? "" : time(a.ack_at, true)}
                      </span>
                    ) : user.can_ack ? (
                      <button
                        className="compact"
                        onClick={(e) => {
                          e.stopPropagation();
                          write("");
                          open(a);
                        }}
                      >
                        <CheckCheck size={14} />
                        Acknowledge
                      </button>
                    ) : (
                      "Pending"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!data.length && <div className="empty">No matching alarms</div>}
        </div>
      </section>
      {!compact && (
        <div className="tools mt-3">
          <button disabled={!offset} onClick={() => page(offset - 100)}>
            Previous
          </button>
          <button
            disabled={data.length !== 100}
            onClick={() => page(offset + 100)}
          >
            Next
            <ChevronRight />
          </button>
        </div>
      )}
      {ack && (
        <Modal title="Acknowledge alarm" close={() => open(undefined)}>
          <p>
            {ack.tag_name} · {ack.value} {ack.unit}
          </p>
          <label>
            Operator note
            <textarea
              maxLength={500}
              value={note}
              onChange={(e) => write(e.target.value)}
            />
          </label>
          <p>The event stays active until the condition clears.</p>
          <button
            className="primary"
            onClick={async () => {
              await api("alarms/" + ack.id + "/ack", "POST", { note });
              open(undefined);
              invalidate("alarms");
            }}
          >
            Confirm acknowledgement
          </button>
        </Modal>
      )}
    </>
  );
}
