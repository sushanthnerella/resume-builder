"""No-fabrication and rules checks on LLM output (R4).

Policy: offending items are dropped (repair-call hook can come later);
every action is reported as a Violation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Profile, TailoredResume

NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
MAX_BULLET_CHARS = 220
WEAK_STARTS = {"responsible", "helped", "assisted", "worked", "participated", "tasked"}


@dataclass
class Violation:
    kind: str
    detail: str
    action: str  # "dropped" | "warn"


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9+#.]", "", s.lower())


def _numbers(s: str) -> set[str]:
    return {n.replace(",", "") for n in NUM_RE.findall(s)}


def validate(profile: Profile, t: TailoredResume) -> tuple[TailoredResume, list[Violation]]:
    v: list[Violation] = []
    allowed = {_norm(s): s for s in profile.all_skills()}

    # Skills must come from the whitelist.
    skills: dict[str, list[str]] = {}
    for cat, items in t.skills.items():
        keep = []
        for s in items:
            if _norm(s) in allowed:
                keep.append(s)
            else:
                v.append(Violation("unknown_skill", s, "dropped"))
        if keep:
            skills[cat] = keep

    def check_bullets(bullets: list[str], source: list[str], where: str) -> list[str]:
        src_nums = set().union(*(_numbers(b) for b in source)) if source else set()
        out = []
        for b in bullets:
            bad = _numbers(b) - src_nums
            if bad:
                v.append(Violation("invented_metric", f"{where}: {sorted(bad)} in '{b}'", "dropped"))
                continue
            first = b.strip().split(" ", 1)[0].lower().strip(",.")
            if first in WEAK_STARTS:
                v.append(Violation("weak_verb", f"{where}: '{b}'", "warn"))
            if len(b) > MAX_BULLET_CHARS:
                v.append(Violation("long_bullet", f"{where}: {len(b)} chars", "warn"))
            out.append(b)
        return out

    exp_by_id = {e.id: e for e in profile.experience}
    experience = []
    for x in t.experience:
        if x.id not in exp_by_id:
            v.append(Violation("unknown_experience", x.id, "dropped"))
            continue
        x.bullets = check_bullets(x.bullets, exp_by_id[x.id].bullets, x.id)
        experience.append(x)

    proj_by_id = {p.id: p for p in profile.projects}
    projects = []
    for x in t.projects:
        if x.id not in proj_by_id:
            v.append(Violation("unknown_project", x.id, "dropped"))
            continue
        x.bullets = check_bullets(x.bullets, proj_by_id[x.id].bullets, x.id)
        projects.append(x)

    # Summary: numbers must exist somewhere in the profile.
    all_src = profile.model_dump_json()
    bad = _numbers(t.summary) - _numbers(all_src)
    if bad:
        v.append(Violation("invented_metric", f"summary: {sorted(bad)}", "warn"))

    cleaned = t.model_copy(update={"skills": skills, "experience": experience, "projects": projects})
    return cleaned, v
