"use client";
import Link from "next/link";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, download, fileUrl } from "@/lib/api";
import { CountUp, Panel, Shell, STATUSES } from "@/lib/ui";
import { JobProgress } from "../generate/progress";

function Role() {
  const id = useSearchParams().get("id")!;
  const [r, setR] = useState<any>(null);
  const [sel, setSel] = useState<string>("");
  const [pdf, setPdf] = useState("");
  const [tab, setTab] = useState<"resume" | "cover" | "jd">("resume");
  const [tweak, setTweak] = useState("");
  const [job, setJob] = useState<string | null>(null);

  const load = useCallback(() => api(`/roles/${id}`).then((x) => { setR(x); setSel((s) => s || x.versions[0]?.versionTs || ""); }), [id]);
  useEffect(() => { load(); }, [load]);

  const v = r?.versions.find((x: any) => x.versionTs === sel);
  useEffect(() => {
    setPdf("");
    if (v && tab !== "jd" && v.files.includes(`${tab}.pdf`)) fileUrl(id, v.versionTs, `${tab}.pdf`).then(setPdf);
  }, [v?.versionTs, tab]);

  if (!r) return null;
  const ats = v?.ats;

  async function setStatus(status: string) {
    setR(await api(`/roles/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }).then((x) => ({ ...r, ...x })));
  }
  async function doTweak() {
    const res = await api(`/roles/${id}/tweak`, { method: "POST", body: JSON.stringify({ instruction: tweak, fromVersion: sel, model: v?.model }) });
    setJob(res.jobId);
    setTweak("");
  }

  return (
    <>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div>
          <h1>{r.title}</h1>
          <div className="sub"><Link href={`/company/?slug=${r.companySlug}`}>{r.companyName}</Link> · {r.versions.length} version{r.versions.length !== 1 ? "s" : ""}</div>
        </div>
        <select value={r.status} onChange={(e) => setStatus(e.target.value)} style={{ width: 160 }} className={`status s-${r.status}`}>
          {STATUSES.map((s) => <option key={s}>{s}</option>)}
        </select>
      </div>

      {job && <div style={{ marginBottom: 14 }}><JobProgress jobId={job} roleId={id} onDone={() => { setSel(""); load().then(() => setJob(null)); }} /></div>}

      <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) 320px", gap: 14 }}>
        <Panel>
          <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
            <div className="row">
              {(["resume", "cover", "jd"] as const).map((t) => (
                <button key={t} className={`btn sm ${tab === t ? "" : "ghost"}`} onClick={() => setTab(t)}>{t === "jd" ? "job description" : t}</button>
              ))}
            </div>
            {v && tab !== "jd" && v.files.includes(`${tab}.pdf`) && (
              <div className="row">
                <button className="btn sm ghost" onClick={() => download(id, v.versionTs, `${tab}.tex`)}>.tex ↓</button>
                <button className="btn sm" onClick={() => download(id, v.versionTs, `${tab}.pdf`)}>.pdf ↓</button>
              </div>
            )}
          </div>
          {tab === "jd" ? <pre className="mono" style={{ whiteSpace: "pre-wrap", fontSize: 12.5 }}>{r.jd}</pre>
            : pdf ? <iframe className="pdf" src={pdf} /> : <p className="mute">{v ? "No file for this version." : "No version yet."}</p>}
        </Panel>

        <div>
          {ats && (
            <Panel>
              <span className="label">ats score</span>
              <CountUp className="bigscore" to={ats.score} /><span className="mute mono"> /100</span>
              <div style={{ marginTop: 14 }}>
                {Object.entries(ats.breakdown).map(([k, val]: any) => (
                  <div key={k} style={{ marginBottom: 8 }}>
                    <div className="row mono" style={{ justifyContent: "space-between", fontSize: 11.5 }}><span className="mute">{k.replace("_", " ")}</span><span>{val}</span></div>
                    <div className="meter"><div style={{ width: `${val}%`, transition: "width .9s ease" }} /></div>
                  </div>
                ))}
              </div>
            </Panel>
          )}
          {ats && (
            <Panel>
              <span className="label">keywords</span>
              {ats.matched.map((k: string) => <span key={k} className="chip ok">{k}</span>)}
              {ats.missing_in_resume.length > 0 && <><div className="label" style={{ marginTop: 10 }}>in profile, not on page</div>{ats.missing_in_resume.map((k: string) => <span key={k} className="chip warn">{k}</span>)}</>}
              {ats.missing_not_in_profile.length > 0 && <><div className="label" style={{ marginTop: 10 }}>skill gaps (not added)</div>{ats.missing_not_in_profile.map((k: string) => <span key={k} className="chip bad">{k}</span>)}</>}
            </Panel>
          )}
          <Panel>
            <span className="label">tweak → new version</span>
            <textarea rows={3} value={tweak} onChange={(e) => setTweak(e.target.value)} placeholder="e.g. emphasise RAG work, shorter summary" />
            <button className="btn sm" style={{ marginTop: 8 }} disabled={!tweak.trim() || !sel || !!job} onClick={doTweak}>Apply tweak</button>
          </Panel>
          <Panel>
            <span className="label">versions</span>
            <div className="list">
              {r.versions.map((x: any) => (
                <div key={x.versionTs} className="item" style={{ cursor: "pointer", background: x.versionTs === sel ? "#141815" : undefined }} onClick={() => setSel(x.versionTs)}>
                  <div>
                    <div className="mono" style={{ fontSize: 12 }}>{x.versionTs.replace("T", " ")}</div>
                    <div className="mute" style={{ fontSize: 12 }}>{x.tweak ? `“${x.tweak.slice(0, 40)}”` : "initial"}</div>
                  </div>
                  <span className="mono">{x.ats.score}</span>
                </div>
              ))}
            </div>
            {v?.warnings?.length > 0 && (
              <details style={{ marginTop: 10 }}><summary className="mute mono" style={{ fontSize: 12 }}>{v.warnings.length} validator notes</summary>
                {v.warnings.map((w: string, i: number) => <div key={i} className="mono mute" style={{ fontSize: 11.5 }}>· {w}</div>)}</details>
            )}
          </Panel>
        </div>
      </div>
    </>
  );
}

export default function Page() {
  return <Shell><Suspense><Role /></Suspense></Shell>;
}
