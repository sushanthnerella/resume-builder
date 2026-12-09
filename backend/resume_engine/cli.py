"""CLI: python -m resume_engine.cli --profile p.json --jd jd.txt --company X --role Y [--out out/]

--tailored file.json skips Bedrock (offline testing). --no-pdf skips LaTeX compile.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .models import Profile, TailoredResume
from .pipeline import run


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Tailor a resume to a JD")
    ap.add_argument("--profile", required=True)
    ap.add_argument("--jd", required=True)
    ap.add_argument("--company", required=True)
    ap.add_argument("--role", required=True)
    ap.add_argument("--out", default="out")
    ap.add_argument("--tweak")
    ap.add_argument("--model")
    ap.add_argument("--tailored", help="Use this TailoredResume JSON instead of calling Bedrock")
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args(argv)

    profile = Profile.model_validate_json(Path(a.profile).read_text(encoding="utf-8"))
    jd = Path(a.jd).read_text(encoding="utf-8")
    pre = TailoredResume.model_validate_json(Path(a.tailored).read_text()) if a.tailored else None
    kw = {"tweak": a.tweak}
    if a.model:
        kw["model_id"] = a.model

    r = run(profile, jd, a.company, a.role, compile_pdf=not a.no_pdf, tailored=pre, **kw)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "resume.tex").write_text(r.tex, encoding="utf-8")
    (out / "tailored.json").write_text(r.tailored.model_dump_json(indent=2), encoding="utf-8")
    if r.pdf:
        (out / "resume.pdf").write_bytes(r.pdf)
    report = {"ats": asdict(r.ats), "pages": r.pages,
              "violations": [asdict(v) for v in r.violations], "notes": r.notes}
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"ATS score: {r.ats.score}/100  (coverage {r.ats.keyword_coverage:.0%}, pages {r.pages})")
    if r.ats.missing:
        print("Missing keywords:", ", ".join(r.ats.missing))
    for v in r.violations:
        print(f"[{v.action}] {v.kind}: {v.detail}")
    for n in r.notes:
        print("note:", n)
    print(f"Wrote {out}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
