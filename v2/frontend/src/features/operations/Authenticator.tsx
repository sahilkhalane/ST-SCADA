import { useState } from "react";
import { toast } from "sonner";
import { api, invalidate, query } from "../../services/api";
export default function Authenticator() {
  const status = query<{ enabled: boolean; available: boolean }>("me/mfa").data;
  const [current, password] = useState(""),
    [seed, show] = useState(""),
    [code, set] = useState("");
  const step = status?.enabled ? "disable" : seed ? "confirm" : "start";
  return (
    <section className="ops-factor">
      <h3>Authenticator app · {status?.enabled ? "On" : "Off"}</h3>
      {status?.available ? (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const r = await api<{ seed?: string }>("me/mfa/" + step, "POST", {
              current,
              code,
            });
            if (r.seed) {
              show(r.seed);
              return;
            }
            show("");
            set("");
            password("");
            await invalidate("me/mfa");
            toast.success(
              step === "confirm"
                ? "Authenticator enabled"
                : "Authenticator disabled",
            );
          }}
        >
          <p className="dim">
            Use an authenticator app for a second sign-in step. Changing this
            setting signs out other devices.
          </p>
          <label>
            Confirm your current password
            <input
              type="password"
              autoComplete="current-password"
              value={current}
              required
              onChange={(e) => password(e.target.value)}
            />
          </label>
          {seed && (
            <label>
              Enter this setup key in your authenticator within 10 minutes
              <input
                readOnly
                className="mono"
                onFocus={(e) => e.target.select()}
                value={seed}
              />
            </label>
          )}
          {step !== "start" && (
            <label>
              Six-digit code
              <input
                required
                autoComplete="one-time-code"
                inputMode="numeric"
                pattern="[0-9]{6}"
                value={code}
                onChange={(e) => set(e.target.value)}
              />
            </label>
          )}
          <button type="submit">
            {step === "start"
              ? "Set up authenticator"
              : step === "confirm"
                ? "Verify and enable"
                : "Disable authenticator"}
          </button>
        </form>
      ) : (
        <p className="dim">Enrollment requires a deployment encryption key.</p>
      )}
    </section>
  );
}
