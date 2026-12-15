"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Panel, Shell } from "@/lib/ui";
import { JobProgress } from "./progress";

export default function Generate() {
  const [company, setCompany] = useState("");
  const [role, setRole] = useState("");
  const [jd, setJd] = useState("");
  const [model, setModel] = useState("gpt-oss-20b");
  const [known, setKnown] = useState<string[]>([]);
  const [job, setJob] = useState<{ jobId: string; roleId: string } | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    api("/companies").then((c: any[]) => setKnown(c.map((x) => x.name))).catch(() => {});
  }, []);

  async function go(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    try {
      setJob(await api("/generate", { method: "POST", body: JSON.stringify({ company, role, jd, model }) }));
    } catch (x: any) {
      setErr(x.message);
    }
  }

  return (
    <Shell>
      <h1>Generate</h1>
      <div className="sub">paste a job description → tailored resume + cover letter</div>
      {job ? (
        <JobProgress jobId={job.jobId} roleId={job.roleId} onReset={() => setJob(null)} />
      ) : (
        <form onSubmit={go}>
          <Panel>
            <div className="grid2">
              <div>
                <label className="label">company</label>
                <input list="cos" value={company} onChange={(e) => setCompany(e.target.value)} required />
                <datalist id="cos">{known.map((k) => <option key={k} value={k} />)}</datalist>
              </div>
              <div>
                <label className="label">role title</label>
                <input value={role} onChange={(e) => setRole(e.target.value)} required />
              </div>
            </div>
            <div style={{ height: 14 }} />
            <label className="label">job description</label>
            <textarea rows={18} value={jd} onChange={(e) => setJd(e.target.value)} required placeholder="Paste the full JD here…" />
            <div style={{ height: 14 }} />
            <div className="row" style={{ justifyContent: "space-between" }}>
              <div className="row">
                <span className="label" style={{ margin: 0 }}>model</span>
                <select value={model} onChange={(e) => setModel(e.target.value)} style={{ width: 200 }}>
                  <option value="gpt-oss-20b">gpt-oss-20b · cheap</option>
                  <option value="gpt-oss-120b">gpt-oss-120b · better</option>
                </select>
              </div>
              <button className="btn">Forge resume →</button>
            </div>
            {err && <p className="err">{err}</p>}
          </Panel>
        </form>
      )}
    </Shell>
  );
}
