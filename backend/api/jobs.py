"""Generation job: runs the engine and persists a Version.

Local runner = this function in a background thread. In AWS (Phase 7) the same
steps become the Step Functions state machine.
"""
from __future__ import annotations

import json
import logging
import traceback
from dataclasses import asdict

from resume_engine.models import TailoredResume
from resume_engine.pipeline import run
from resume_engine.tailor import DEFAULT_MODEL, fake_tailor, tailor

from .store import Store, now

log = logging.getLogger(__name__)


def run_generation(store: Store, job_id: str, role_id: str, *, model_id: str | None = None,
                   tweak: str | None = None, parent_ts: str | None = None) -> None:
    try:
        role = store.get_role(role_id)
        company = store.get_company(role["companySlug"])
        profile = store.get_profile()
        if profile is None:
            raise RuntimeError("Profile is empty — fill in /profile first.")
        jd = store.get_jd(role)

        previous = None
        if parent_ts:
            parent = store.get_version(role_id, parent_ts)
            if not parent:
                raise RuntimeError(f"Version {parent_ts} not found")
            previous = TailoredResume.model_validate_json(store.read_file(parent["files"]["tailored.json"]))

        store.update_job(job_id, step="tailoring")
        model = model_id or DEFAULT_MODEL
        tailor_fn = fake_tailor if store.s.fake_llm else tailor
        kw = {} if store.s.fake_llm else {"model_id": model}
        if tweak:
            kw["tweak"] = tweak
        if previous:
            kw["previous"] = previous

        result = run(profile, jd, company["name"], role["title"], compile_pdf=store.s.compile_pdf,
                     tailor_fn=tailor_fn, **kw)

        store.update_job(job_id, step="saving")
        ts = now()
        report = {"ats": asdict(result.ats), "pages": result.pages,
                  "violations": [asdict(v) for v in result.violations], "notes": result.notes}
        files = {"resume.tex": result.tex.encode(),
                 "tailored.json": result.tailored.model_dump_json(indent=2).encode(),
                 "report.json": json.dumps(report, indent=2).encode()}
        if result.pdf:
            files["resume.pdf"] = result.pdf
        store.put_version(role_id, ts, files, {
            "atsScore": result.ats.score,
            "keywordCoverage": result.ats.keyword_coverage,
            "missingKeywords": result.ats.missing,
            "matchedKeywords": result.ats.matched,
            "pages": result.pages,
            "violations": report["violations"],
            "notes": result.notes,
            "model": "fake" if store.s.fake_llm else model,
            "tweakInstruction": tweak or "",
            "parentVersion": parent_ts or "",
        })
        store.update_role(role_id, latestVersion=ts, atsScore=result.ats.score)
        store.update_job(job_id, status="READY", step="done", versionTs=ts)
    except Exception as e:  # noqa: BLE001 — job errors are surfaced to the UI
        log.error("job %s failed: %s", job_id, traceback.format_exc())
        store.update_job(job_id, status="FAILED", step="failed", error=str(e)[:1000])
