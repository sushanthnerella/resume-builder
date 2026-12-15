"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Panel, Shell } from "@/lib/ui";

export default function Companies() {
  const [cos, setCos] = useState<any[]>([]);
  const [q, setQ] = useState("");
  useEffect(() => {
    api("/companies").then(setCos);
  }, []);
  const shown = cos.filter((c) => c.name.toLowerCase().includes(q.toLowerCase()));
  return (
    <Shell>
      <h1>Applications</h1>
      <div className="sub">{cos.length} companies · {cos.reduce((n, c) => n + c.roles.length, 0)} roles</div>
      <input placeholder="filter companies…" value={q} onChange={(e) => setQ(e.target.value)} style={{ marginBottom: 14, maxWidth: 320 }} />
      <Panel>
        <div className="list">
          {shown.map((c) => (
            <Link key={c.slug} href={`/company/?slug=${c.slug}`} className="item">
              <div>{c.name}</div>
              <div className="row">
                {c.roles.slice(0, 4).map((r: any) => (
                  <span key={r.roleId} className="chip">{r.title} · <span className={`s-${r.status}`}>{r.status}</span></span>
                ))}
                <span className="mono mute">{c.roles.length} role{c.roles.length !== 1 ? "s" : ""}</span>
              </div>
            </Link>
          ))}
          {!shown.length && <p className="mute">No companies yet.</p>}
        </div>
      </Panel>
    </Shell>
  );
}
