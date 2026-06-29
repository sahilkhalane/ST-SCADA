import React, { useState } from "react";
import { useNavigate, Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { toast } from "sonner";
import { formatApiError } from "../lib/api";
import { Radio, Loader2 } from "lucide-react";

const HERO = "https://images.pexels.com/photos/35792107/pexels-photo-35792107.jpeg?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940";

export default function Login() {
  const { user, login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("admin@scada.io");
  const [password, setPassword] = useState("admin123");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await login(email, password);
      toast.success("Authenticated. Welcome to the control room.");
      nav("/");
    } catch (err) {
      toast.error(formatApiError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-2 bg-[#0B0D0F]">
      {/* Hero */}
      <div className="relative hidden lg:block">
        <img src={HERO} className="absolute inset-0 w-full h-full object-cover opacity-40" alt="" />
        <div className="absolute inset-0 bg-gradient-to-br from-[#0B0D0F] via-[#0B0D0F]/70 to-transparent" />
        <div className="relative h-full flex flex-col justify-between p-12 z-10">
          <div className="flex items-center gap-3">
            <img src="/images/st-logo.png" className="text-[#00E5FF]" height="30" width="50" alt="ST-Scada Logo"></img>   

            <div className="font-heading font-black text-2xl tracking-tight">ST<span className="text-[#00E5FF]">.SCADA</span></div>
          </div>
          <div>
            <div className="scada-label mb-3">CONTROL ROOM INTERFACE</div>
            <h1 className="font-heading font-black text-5xl leading-[1.05] tracking-tight max-w-md">
              Real-time visibility for every<span className="text-[#00E5FF]"> sensor.</span>
            </h1>
            <p className="text-[#9BA4B5] mt-5 max-w-md text-sm leading-relaxed">
              Modbus, MQTT and OPC-UA ingest. Custom mimic diagrams per customer. Alarms that pulse before they bite.
            </p>
            <div className="grid grid-cols-3 gap-1 mt-10 max-w-md">
              {[
                ["1.2M+", "TAGS / DAY"],
                ["99.99%", "UPTIME"],
                ["< 250ms", "REFRESH"],
              ].map(([k, v]) => (
                <div key={v} className="scada-panel p-3">
                  <div className="font-mono-metric text-xl text-[#E3E8EE]">{k}</div>
                  <div className="scada-label mt-1">{v}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Form */}
      <div className="flex items-center justify-center p-8">
        <form onSubmit={submit} className="w-full max-w-sm" data-testid="login-form">
          <div className="scada-label mb-2">SECURE ACCESS</div>
          <h2 className="font-heading font-black text-3xl mb-1">Sign in to console</h2>
          <p className="text-[#9BA4B5] text-sm mb-8">Operators and administrators only.</p>

          <label className="scada-label block mb-2">Email</label>
          <input
            data-testid="email-input"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            className="w-full border bg-[#0B0D0F] px-3 py-2.5 text-sm font-mono-metric mb-5"
          />

          <label className="scada-label block mb-2">Password</label>
          <input
            data-testid="password-input"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            className="w-full border bg-[#0B0D0F] px-3 py-2.5 text-sm font-mono-metric mb-6"
          />

          <button
            type="submit"
            data-testid="login-submit"
            disabled={busy}
            className="w-full bg-[#00E5FF] hover:bg-[#84FFFF] text-[#0B0D0F] font-mono-metric uppercase tracking-[0.2em] text-sm py-3 transition-colors disabled:opacity-60 flex items-center justify-center gap-2"
          >
            {busy && <Loader2 className="animate-spin" size={14} />}
            Authenticate
          </button>

          <div className="mt-8 scada-panel p-3 text-xs">
            <div className="scada-label mb-2">DEMO CREDENTIALS</div>
            <div className="font-mono-metric text-[#E3E8EE]">admin@scada.io / admin123</div>
            <div className="font-mono-metric text-[#9BA4B5]">client@scada.io / client123</div>
          </div>
        </form>
      </div>
    </div>
  );
}
