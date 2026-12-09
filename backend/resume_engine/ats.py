"""Deterministic ATS score (R6), in the spirit of Resume-Matcher's keyword matching.

score = 0.60 keyword coverage (hard skills weighted 2x)
      + 0.15 title match
      + 0.15 section presence
      + 0.10 parse sanity
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SECTIONS = ["experience", "education", "skills", "projects"]
STOP = set(
    "a an and are as at be by for from has have in is it its of on or our the to we with you your will "
    "this that who what using use across within into able strong experience work team years plus".split()
)


@dataclass
class AtsReport:
    score: int
    keyword_coverage: float
    matched: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    title_match: bool = False
    sections_found: list[str] = field(default_factory=list)
    parse_ok: bool = True


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+#./ ]", " ", s.lower())).strip()


def _contains(text: str, kw: str) -> bool:
    k = _norm(kw)
    return bool(k) and re.search(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])", text) is not None


def score(
    resume_text: str,
    jd_text: str,
    keywords: list[str],
    hard_skills: set[str] | None = None,
    role_title: str = "",
) -> AtsReport:
    text = _norm(resume_text)
    hard = {_norm(h) for h in (hard_skills or set())}
    kws = list(dict.fromkeys(k for k in keywords if _norm(k) and _norm(k) not in STOP))

    matched, missing, got, total = [], [], 0.0, 0.0
    for k in kws:
        w = 2.0 if _norm(k) in hard else 1.0
        total += w
        if _contains(text, k):
            matched.append(k)
            got += w
        else:
            missing.append(k)
    coverage = got / total if total else 0.0

    title_match = bool(role_title) and all(
        _contains(text, t) for t in _norm(role_title).split() if t not in STOP
    )
    sections = [s for s in SECTIONS if s in text]
    parse_ok = len(text) > 200 and "�" not in resume_text

    total_score = (
        0.60 * coverage
        + 0.15 * (1.0 if title_match else 0.0)
        + 0.15 * (len(sections) / len(SECTIONS))
        + 0.10 * (1.0 if parse_ok else 0.0)
    )
    return AtsReport(
        score=round(total_score * 100),
        keyword_coverage=round(coverage, 3),
        matched=matched,
        missing=missing,
        title_match=title_match,
        sections_found=sections,
        parse_ok=parse_ok,
    )
