"use client";
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Panel, Shell } from "@/lib/ui";

const lines = (a: string[]) => a.join("\n");
const unlines = (s: string) => s.split("\n").map((x) => x.trim()).filter(Boolean);
const rid = () => Math.random().toString(36).slice(2, 10);

function Field({ label, value, onChange, area }: { label: string; value: string; onChange: (v: string) => void; area?: number }) {
  return (
    <div style={{ marginBottom: 10 }}>
      <label className="label">{label}</label>
      {area ? <textarea rows={area} value={value} onChange={(e) => onChange(e.target.value)} /> : <input value={value} onChange={(e) => onChange(e.target.value)} />}
    </div>
  );
}

/** Text box over a parsed value. Keeps what was typed, so separators (", " or a new line) survive until the next item is entered. */
function ParsedField<T>({ value, parse, format, onChange, area }: { value: T; parse: (s: string) => T; format: (v: T) => string; onChange: (v: T) => void; area?: number }) {
  const [draft, setDraft] = useState(() => format(value));
  const text = format(value);
  useEffect(() => { setDraft((d) => (format(parse(d)) === text ? d : text)); }, [text]);
  const edit = (s: string) => { setDraft(s); onChange(parse(s)); };
  return area ? <textarea rows={area} value={draft} onChange={(e) => edit(e.target.value)} /> : <input value={draft} onChange={(e) => edit(e.target.value)} />;
}

const parseSkills = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);
const formatSkills = (a: string[]) => a.join(", ");
type Link = { label: string; url: string };
const parseLinks = (s: string): Link[] => unlines(s).map((l) => { const [label, url] = l.split("|").map((x) => x.trim()); return { label, url: url || "" }; });
const formatLinks = (a: Link[]) => lines(a.map((l) => `${l.label} | ${l.url}`));

/** Drop blank lines left in the bullet and achievement boxes. */
function clean(d: any) {
  const c = structuredClone(d);
  const tidy = (a: string[] = []) => a.map((x) => x.trim()).filter(Boolean);
  for (const k of ["experience", "projects"]) for (const x of c[k] || []) x.bullets = tidy(x.bullets);
  c.achievements = tidy(c.achievements);
  return c;
}

export default function Profile() {
  const [p, setP] = useState<any>(null);
  const [saved, setSaved] = useState("");
  const [raw, setRaw] = useState<string | null>(null);
  useEffect(() => { api("/profile").then(setP); }, []);
  if (!p) return <Shell>{null}</Shell>;

  const set = (fn: (d: any) => void) => { const d = structuredClone(p); fn(d); setP(d); };
  async function save() {
    try {
      const body = clean(raw != null ? JSON.parse(raw) : p);
      setP(await api("/profile", { method: "PUT", body: JSON.stringify(body) }));
      setRaw(null);
      setSaved("saved ✓");
    } catch (e: any) { setSaved("error: " + e.message); }
    setTimeout(() => setSaved(""), 2500);
  }

  // Called as a function, not rendered as <List>: a component defined here would remount on every keystroke and lose focus.
  const list = ({ k, title, blank, render }: { k: string; title: string; blank: () => any; render: (x: any, i: number) => React.ReactNode }) => (
    <Panel>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <span className="label">{title} · {p[k].length}</span>
        <button className="btn sm ghost" onClick={() => set((d) => d[k].unshift(blank()))}>+ add</button>
      </div>
      <AnimatePresence initial={false}>
        {p[k].map((x: any, i: number) => (
          <motion.div key={x.id || i} layout initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}
            style={{ borderTop: "1px solid var(--line)", paddingTop: 12, marginTop: 12, overflow: "hidden" }}>
            {render(x, i)}
            <div className="row">
              <button className="btn sm ghost" disabled={i === 0} onClick={() => set((d) => { const [a] = d[k].splice(i, 1); d[k].splice(i - 1, 0, a); })}>↑</button>
              <button className="btn sm ghost" disabled={i === p[k].length - 1} onClick={() => set((d) => { const [a] = d[k].splice(i, 1); d[k].splice(i + 1, 0, a); })}>↓</button>
              <button className="btn sm ghost" style={{ color: "var(--bad)" }} onClick={() => confirm("Remove?") && set((d) => d[k].splice(i, 1))}>remove</button>
            </div>
          </motion.div>
        ))}
      </AnimatePresence>
    </Panel>
  );

  return (
    <Shell>
      <div className="row" style={{ justifyContent: "space-between", position: "sticky", top: 0, zIndex: 2, background: "var(--bg)", padding: "8px 0" }}>
        <div><h1>Profile</h1><div className="sub" style={{ margin: 0 }}>the only source of truth — the AI can't use anything not here</div></div>
        <div className="row">
          <span className="mono mute">{saved}</span>
          <button className="btn ghost sm" onClick={() => setRaw(raw == null ? JSON.stringify(p, null, 2) : null)}>{raw == null ? "raw json" : "form"}</button>
          <button className="btn" onClick={save}>Save</button>
        </div>
      </div>
      <p className="mute" style={{ fontSize: 12.5 }}>Use <span className="mono">**text**</span> for bold. Bullets: one per line, starting with the action verb.</p>

      {raw != null ? (
        <Panel><textarea rows={40} value={raw} onChange={(e) => setRaw(e.target.value)} /></Panel>
      ) : (
        <>
          <Panel>
            <span className="label">header</span>
            <div className="grid2">
              {["name", "location", "phone", "email"].map((f) => (
                <Field key={f} label={f} value={p.header[f]} onChange={(v) => set((d) => (d.header[f] = v))} />
              ))}
            </div>
            <div style={{ marginBottom: 10 }}>
              <label className="label">links (label | url per line)</label>
              <ParsedField area={2} value={p.header.links as Link[]} parse={parseLinks} format={formatLinks} onChange={(v) => set((d) => (d.header.links = v))} />
            </div>
            <Field label="base summary" area={4} value={p.summary || ""} onChange={(v) => set((d) => (d.summary = v))} />
          </Panel>

          <Panel>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <span className="label">skills (allowed whitelist)</span>
              <button className="btn sm ghost" onClick={() => set((d) => d.skills.push({ category: "New", items: [] }))}>+ category</button>
            </div>
            {p.skills.map((s: any, i: number) => (
              <div key={i} style={{ display: "grid", gridTemplateColumns: "180px 1fr 30px", gap: 10, marginBottom: 8 }}>
                <input value={s.category} onChange={(e) => set((d) => (d.skills[i].category = e.target.value))} />
                <ParsedField value={s.items as string[]} parse={parseSkills} format={formatSkills} onChange={(v) => set((d) => (d.skills[i].items = v))} />
                <button className="btn sm ghost" onClick={() => set((d) => d.skills.splice(i, 1))}>×</button>
              </div>
            ))}
          </Panel>

          {list({ k: "experience", title: "experience", blank: () => ({ id: rid(), company: "", title: "", dates: "", bullets: [] }), render: (x, i) => (
            <>
              <div className="grid3">
                <Field label="company" value={x.company} onChange={(v) => set((d) => (d.experience[i].company = v))} />
                <Field label="title" value={x.title} onChange={(v) => set((d) => (d.experience[i].title = v))} />
                <Field label="dates" value={x.dates} onChange={(v) => set((d) => (d.experience[i].dates = v))} />
              </div>
              <Field label="all bullets (master list — AI picks & rewrites)" area={6} value={lines(x.bullets)} onChange={(v) => set((d) => (d.experience[i].bullets = v.split("\n")))} />
            </>
          ) })}

          {list({ k: "projects", title: "projects (all of them — AI picks 3–4)", blank: () => ({ id: rid(), name: "", tech: "", bullets: [] }), render: (x, i) => (
            <>
              <div className="grid2">
                <Field label="name" value={x.name} onChange={(v) => set((d) => (d.projects[i].name = v))} />
                <Field label="tech" value={x.tech} onChange={(v) => set((d) => (d.projects[i].tech = v))} />
              </div>
              <Field label="bullets / details" area={3} value={lines(x.bullets)} onChange={(v) => set((d) => (d.projects[i].bullets = v.split("\n")))} />
            </>
          ) })}

          {list({ k: "education", title: "education", blank: () => ({ degree: "", school: "", dates: "", extra: "" }), render: (x, i) => (
            <div className="grid2">
              {["degree", "school", "dates", "extra"].map((f) => (
                <Field key={f} label={f} value={x[f]} onChange={(v) => set((d) => (d.education[i][f] = v))} />
              ))}
            </div>
          ) })}

          <Panel>
            <span className="label">achievements (one per line)</span>
            <textarea rows={4} value={lines(p.achievements || [])} onChange={(e) => set((d) => (d.achievements = e.target.value.split("\n")))} />
          </Panel>
        </>
      )}
    </Shell>
  );
}
