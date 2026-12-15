"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Panel } from "@/lib/ui";

const STEPS = [
  ["queued", "queued"],
  ["tailor", "tailoring (LLM)"],
  ["compile", "compiling LaTeX"],
  ["ats", "ATS scoring"],
  ["done", "ready"],
];

export function JobProgress({ jobId, roleId, onReset, onDone }: { jobId: string; roleId: string; onReset?: () => void; onDone?: () => void }) {
  const [job, setJob] = useState<any>(null);
  useEffect(() => {
    let stop = false;
    const tick = async () => {
      try {
        const j = await api(`/jobs/${jobId}`);
        setJob(j);
        if (j.status !== "RUNNING") {
          if (j.status === "READY") onDone?.();
          return;
        }
      } catch {}
      if (!stop) setTimeout(tick, 1500);
    };
    tick();
    return () => { stop = true; };
  }, [jobId]);

  const idx = Math.max(0, STEPS.findIndex(([k]) => k === job?.step));
  return (
    <Panel>
      <span className="label">pipeline · job {jobId}{job?.attempt ? ` · retry ${job.attempt} (fitting to 1 page)` : ""}</span>
      <div className="steps">
        {STEPS.map(([k, label], i) => (
          <div key={k} className={`step ${i < idx || job?.status === "READY" ? "done" : i === idx && job?.status === "RUNNING" ? "now" : ""}`}>
            {String(i + 1).padStart(2, "0")} {label}
          </div>
        ))}
      </div>
      {job?.status === "FAILED" && <p className="err">{job.error}</p>}
      <div className="row" style={{ marginTop: 16 }}>
        {job?.status === "READY" && <Link className="btn" href={`/role/?id=${roleId}`}>Open result →</Link>}
        {onReset && job?.status !== "RUNNING" && <button className="btn ghost" onClick={onReset}>New</button>}
      </div>
    </Panel>
  );
}
