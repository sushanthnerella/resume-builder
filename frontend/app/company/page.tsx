"use client";
import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { Panel, Shell, ago } from "@/lib/ui";

function Company() {
  const slug = useSearchParams().get("slug")!;
  const [c, setC] = useState<any>(null);
  useEffect(() => {
    api(`/companies/${slug}`).then(setC);
  }, [slug]);
  if (!c) return null;
  return (
    <>
      <h1>{c.name}</h1>
      <div className="sub"><Link href="/companies/">applications</Link> / {c.slug}</div>
      <Panel>
        <div className="list">
          {c.roles.map((r: any) => (
            <Link key={r.roleId} href={`/role/?id=${r.roleId}`} className="item">
              <div>
                <div>{r.title}</div>
                <div className="mute mono" style={{ fontSize: 12 }}>{ago(r.createdAt)}</div>
              </div>
              <div className="row">
                {r.latestScore != null && <span className="mono">ATS {r.latestScore}</span>}
                <span className={`status s-${r.status}`}>{r.status}</span>
              </div>
            </Link>
          ))}
        </div>
      </Panel>
    </>
  );
}

export default function Page() {
  return <Shell><Suspense><Company /></Suspense></Shell>;
}
