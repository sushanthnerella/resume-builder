"""Local end-to-end pipeline: tailor → validate → render → compile (≤1 page loop) → ATS.

Mirrors the Step Functions flow in ARCHITECTURE.md §5 so each function maps to a Lambda later.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import ats
from .compile import CompileError, compile_tex, pdf_text
from .models import Profile, TailoredResume
from .render import render_resume
from .tailor import tailor
from .validate import Violation, validate

MAX_SHORTEN_LOOPS = 2


@dataclass
class Result:
    tailored: TailoredResume
    tex: str
    pdf: bytes | None
    pages: int | None
    ats: ats.AtsReport
    violations: list[Violation] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def run(profile: Profile, jd: str, company: str, role: str, *, compile_pdf: bool = True,
        tailored: TailoredResume | None = None, tailor_fn=None, **tailor_kw) -> Result:
    tailor_fn = tailor_fn or tailor
    notes: list[str] = []
    hint = None
    for attempt in range(MAX_SHORTEN_LOOPS + 1):
        t = tailored if (tailored and attempt == 0) else tailor_fn(profile, jd, company, role,
                                                                 shorten_hint=hint, **tailor_kw)
        t, violations = validate(profile, t)
        tex = render_resume(profile, t)
        pdf, pages, text = None, None, tex
        if compile_pdf:
            try:
                c = compile_tex(tex)
                pdf, pages, text = c.pdf, c.pages, pdf_text(c.pdf)
            except CompileError as e:
                notes.append(f"compile failed: {e}")
                break
            if pages > 1 and attempt < MAX_SHORTEN_LOOPS:
                hint = f"It rendered {pages} pages; cut roughly {(pages - 1) * 12} lines."
                notes.append(f"attempt {attempt + 1}: {pages} pages, shortening")
                continue
        break

    report = ats.score(text, jd, t.jd_keywords, hard_skills=profile.all_skills(), role_title=role)
    return Result(t, tex, pdf, pages, report, violations, notes)
