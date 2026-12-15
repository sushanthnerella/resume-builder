"""Deterministic ATS score (keyword-matching approach after Resume-Matcher, no LLM)."""
import re


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9+#.]+", " ", s.lower()).strip()


def _has(text: str, kw: str) -> bool:
    k = _norm(kw)
    return bool(k) and f" {k} " in f" {text} "


def score(pdf_text: str, jd: str, keywords: dict, job_title: str, profile: dict) -> dict:
    text = _norm(pdf_text)
    hard = list(dict.fromkeys(keywords.get("hard", [])))
    soft = list(dict.fromkeys(keywords.get("soft", [])))
    hard_hit = [k for k in hard if _has(text, k)]
    soft_hit = [k for k in soft if _has(text, k)]
    profile_text = _norm(str(profile))
    missing = [k for k in hard if k not in hard_hit]

    sections = ["summary", "skills", "professional experience", "projects", "education"]
    sec = sum(s in text for s in sections) / len(sections)
    title_words = [w for w in _norm(job_title).split() if len(w) > 2]
    title = sum(w in text for w in title_words) / len(title_words) if title_words else 1
    parse = 1.0 if len(text) > 800 and "@" in pdf_text else 0.5

    hc = len(hard_hit) / len(hard) if hard else 1
    sc = len(soft_hit) / len(soft) if soft else 1
    total = round(100 * (0.55 * hc + 0.10 * sc + 0.15 * title + 0.10 * sec + 0.10 * parse))
    return {
        "score": total,
        "breakdown": {"hard_skills": round(hc * 100), "soft_skills": round(sc * 100),
                      "title": round(title * 100), "sections": round(sec * 100), "parse": round(parse * 100)},
        "matched": hard_hit + soft_hit,
        # in profile but not on page (could be added) vs. genuinely not in profile (skill gap)
        "missing_in_resume": [k for k in missing if _has(profile_text, k)],
        "missing_not_in_profile": [k for k in missing if not _has(profile_text, k)],
    }
