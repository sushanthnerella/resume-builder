"use client";
import { motion } from "framer-motion";
import { useEffect, useState } from "react";
import { config, login, setNewPassword } from "@/lib/api";

export default function Login() {
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [needNew, setNeedNew] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    config().then((c) => !c.auth && (location.href = "/"));
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      if (needNew) await setNewPassword(pw);
      else if ((await login(email, pw)) === "new-password") {
        setNeedNew(true);
        setPw("");
        return;
      }
      location.href = "/";
    } catch (x: any) {
      setErr(x.message || String(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 16 }}>
      <motion.form onSubmit={submit} className="panel" style={{ width: 360 }} initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }}>
        <span className="corner tl" />
        <span className="corner br" />
        <div className="brand" style={{ margin: "0 0 18px" }}>RESUME<b style={{ color: "var(--accent)" }}>/</b>FORGE</div>
        <h1>{needNew ? "Set a new password" : "Sign in"}</h1>
        <div className="sub">{needNew ? "first login — choose a permanent password" : "single-user access"}</div>
        {!needNew && (
          <>
            <label className="label">email</label>
            <input value={email} onChange={(e) => setEmail(e.target.value)} type="email" autoFocus required />
            <div style={{ height: 12 }} />
          </>
        )}
        <label className="label">{needNew ? "new password" : "password"}</label>
        <input value={pw} onChange={(e) => setPw(e.target.value)} type="password" required />
        {err && <p className="err">{err}</p>}
        <div style={{ height: 16 }} />
        <button className="btn" disabled={busy} style={{ width: "100%", justifyContent: "center" }}>
          {busy ? "…" : needNew ? "Save & continue" : "Enter"}
        </button>
      </motion.form>
    </div>
  );
}
