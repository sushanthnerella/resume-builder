"""Render a TailoredResume + Profile into the fixed LaTeX template (R5)."""
from __future__ import annotations

from pathlib import Path

import jinja2

from .latex import bold_first_word, escape
from .models import Profile, TailoredResume

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"


def _env() -> jinja2.Environment:
    return jinja2.Environment(
        loader=jinja2.FileSystemLoader(TEMPLATES),
        block_start_string=r"\BLOCK{",
        block_end_string="}",
        variable_start_string=r"\VAR{",
        variable_end_string="}",
        comment_start_string=r"\#{",
        comment_end_string="}",
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=jinja2.StrictUndefined,
        autoescape=False,
    )


def _dates(a: str, b: str) -> str:
    a, b = escape(a), escape(b)
    return f"{a} -- {b}" if a and b else a or b


def build_context(profile: Profile, t: TailoredResume) -> dict:
    h = profile.header
    contact = [escape(x) for x in (h.phone, h.location) if x]
    if h.email:
        contact.append(rf"\href{{mailto:{h.email}}}{{{escape(h.email)}}}")
    contact += [rf"\href{{{l.url}}}{{{escape(l.label)}}}" for l in h.links]

    exp_by_id = {e.id: e for e in profile.experience}
    proj_by_id = {p.id: p for p in profile.projects}

    return {
        "header": {"name": escape(h.name)},
        "contact_line": r" $|$ ".join(contact),
        "summary": escape(t.summary),
        "education": [
            {
                "school": escape(e.school),
                "degree": escape(e.degree),
                "location": escape(e.location),
                "details": escape(e.details),
                "dates": _dates(e.start, e.end),
            }
            for e in profile.education
        ],
        "experience": [
            {
                "title": escape(exp_by_id[x.id].title),
                "company": escape(exp_by_id[x.id].company),
                "location": escape(exp_by_id[x.id].location),
                "dates": _dates(exp_by_id[x.id].start, exp_by_id[x.id].end),
                "bullets": [bold_first_word(b) for b in x.bullets],
            }
            for x in t.experience
            if x.id in exp_by_id
        ],
        "projects": [
            {
                "name": escape(proj_by_id[x.id].name),
                "tech": escape(", ".join(proj_by_id[x.id].tech)),
                "bullets": [bold_first_word(b) for b in x.bullets],
            }
            for x in t.projects
            if x.id in proj_by_id
        ],
        "skills": [(escape(c), escape(", ".join(i))) for c, i in t.skills.items() if i],
        "achievements": [escape(a) for a in t.achievements],
    }


def render_resume(profile: Profile, tailored: TailoredResume, template: str = "resume.tex") -> str:
    return _env().get_template(template).render(**build_context(profile, tailored))
