"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { CountUp, Panel, Shell, STATUSES, ago } from "@/lib/ui";

export default function Dashboard() {
  const [cos, setCos] = useState<any[] | null>(null);
  useEffect(() => {
    api("/companies").then(setCos).catch(() => setCos([]));
  }, []);
  const roles = (cos || []).flatMap((c) => c.roles.map((r: any) => ({ ...r, companyName: c.name })));
  roles.sort((a, b) => b.createdAt - a.createdAt);
  const scores = roles.filter((r) => r.latestScore != null).map((r) => r.latestScore);
  const avg = scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : 0;

  return (
    <Shell>
      <h1>Dashboard</h1>
      <div className="sub">{new Date().toDateString().toLowerCase()}</div>
      <div className="grid3">
        <Panel><span className="label">applications</span><CountUp className="stat" to={roles.length} /></Panel>
        <Panel delay={0.05}><span className="label">companies</span><CountUp className="stat" to={(cos || []).length} /></Panel>
        <Panel delay={0.1}><span className="label">avg ats score</span><CountUp className="stat" to={avg} /></Panel>
      </div>
      <Panel delay={0.15} style={{ marginTop: 14 }}>
        <span className="label">pipeline</span>
        <div className="row" style={{ gap: 28 }}>
          {STATUSES.map((s) => (
            <div key={s}>
              <div className={`status s-${s}`}>{s}</div>
              <CountUp className="stat" to={roles.filter((r) => r.status === s).length} />
            </div>
          ))}
        </div>
      </Panel>
      <Panel delay={0.2}>
        <div className="row" style={{ justifyContent: "space-between", marginBottom: 6 }}>
          <span className="label" style={{ margin: 0 }}>recent</span>
          <Link href="/generate/" className="btn sm">+ new resume</Link>
        </div>
        <div className="list">
          {roles.slice(0, 10).map((r) => (
            <Link key={r.roleId} href={`/role/?id=${r.roleId}`} className="item">
              <div>
                <div>{r.title}</div>
                <div className="mute mono" style={{ fontSize: 12 }}>{r.companyName} · {ago(r.createdAt)}</div>
              </div>
              <div className="row">
                {r.latestScore != null && <span className="mono">{r.latestScore}</span>}
                <span className={`status s-${r.status}`}>{r.status}</span>
              </div>
            </Link>
          ))}
          {cos && !roles.length && <p className="mute">Nothing yet. Fill your profile, then generate your first resume.</p>}
        </div>
      </Panel>
    </Shell>
  );
}
