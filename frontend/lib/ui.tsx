"use client";
import { motion, animate } from "framer-motion";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { logout, token } from "./api";

const NAV = [
  ["/", "dashboard"],
  ["/generate/", "generate"],
  ["/companies/", "applications"],
  ["/profile/", "profile"],
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [ok, setOk] = useState(false);
  useEffect(() => {
    token().then((t) => (t ? setOk(true) : (location.href = "/login/")));
  }, []);
  if (!ok) return null;
  return (
    <div className="shell">
      <aside className="side">
        <div className="brand">RESUME<b>/</b>FORGE</div>
        {NAV.map(([href, label]) => {
          const on = href === "/" ? path === "/" : path.startsWith(href.replace(/\/$/, "")) || (href === "/companies/" && /\/(company|role)/.test(path));
          return (
            <Link key={href} href={href} className={`nav ${on ? "on" : ""}`}>
              {on && <motion.span layoutId="navbar" className="bar" transition={{ type: "spring", stiffness: 500, damping: 35 }} />}
              {label}
            </Link>
          );
        })}
        <div style={{ flex: 1 }} />
        <button className="nav" style={{ background: "none", border: 0, textAlign: "left", cursor: "pointer" }} onClick={logout}>
          sign out
        </button>
      </aside>
      <motion.main className="main" key={path} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25, ease: "easeOut" }}>
        {children}
      </motion.main>
    </div>
  );
}

export function CountUp({ to, className }: { to: number; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const c = animate(0, to, { duration: 0.9, ease: "easeOut", onUpdate: (v) => ref.current && (ref.current.textContent = Math.round(v).toString()) });
    return () => c.stop();
  }, [to]);
  return <span ref={ref} className={className}>0</span>;
}

export function Panel({ children, style, delay = 0 }: { children: React.ReactNode; style?: React.CSSProperties; delay?: number }) {
  return (
    <motion.div className="panel" style={style as any} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay, duration: 0.3 }}>
      <span className="corner tl" />
      <span className="corner br" />
      {children}
    </motion.div>
  );
}

export const STATUSES = ["draft", "applied", "interview", "offer", "rejected"];
export const ago = (s: number) => {
  const d = Math.floor((Date.now() / 1000 - s) / 86400);
  return d <= 0 ? "today" : d === 1 ? "1d ago" : `${d}d ago`;
};
