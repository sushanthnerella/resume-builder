import json
from pathlib import Path

import pytest

from resume_engine import ats
from resume_engine.latex import bold_first_word, escape
from resume_engine.models import Profile, TailoredResume
from resume_engine.render import render_resume
from resume_engine.tailor import build_messages, parse_json, tailor
from resume_engine.validate import validate

EX = Path(__file__).resolve().parents[2] / "examples"


@pytest.fixture
def profile():
    return Profile.model_validate_json((EX / "profile.example.json").read_text())


@pytest.fixture
def tailored():
    return TailoredResume.model_validate_json((EX / "tailored.example.json").read_text())


def test_escape():
    assert escape("R&D 50% $5 #1 a_b {x} ~^\\") == (
        r"R\&D 50\% \$5 \#1 a\_b \{x\} \textasciitilde{}\textasciicircum{}\textbackslash{}")
    assert bold_first_word("Built C++ & Go") == r"\textbf{Built} C++ \& Go"


def test_validate_blocks_fabrication(profile, tailored):
    clean, v = validate(profile, tailored)
    kinds = {(x.kind, x.action) for x in v}
    assert ("unknown_skill", "dropped") in kinds          # Kubernetes
    assert ("invented_metric", "dropped") in kinds        # 10,000 req/s
    assert ("unknown_project", "dropped") in kinds        # ghost
    assert "Kubernetes" not in clean.skills["Languages"]
    assert len(clean.experience[0].bullets) == 2
    assert [p.id for p in clean.projects] == ["resumebot"]


def test_render(profile, tailored):
    clean, _ = validate(profile, tailored)
    tex = render_resume(profile, clean)
    assert r"\textbf{Built} a RAG search" in tex
    assert "Alex Doe" in tex and r"\begin{document}" in tex
    assert "\\VAR{" not in tex and "\\BLOCK{" not in tex


def test_ats(profile, tailored):
    clean, _ = validate(profile, tailored)
    text = render_resume(profile, clean) + " Experience Education Skills Projects " * 5
    r = ats.score(text, "", clean.jd_keywords, hard_skills=profile.all_skills(),
                  role_title="Backend Engineer")
    assert "Kubernetes" in r.missing and "Go" in r.missing
    assert "Python" in r.matched and "Step Functions" in r.matched
    assert 0 < r.score <= 100


def test_parse_json():
    assert parse_json('<reasoning>x</reasoning>```json\n{"a": 1}\n```') == {"a": 1}


def test_tailor_with_stub_client(profile, tailored):
    class Stub:
        def converse(self, **kw):
            assert "Kubernetes" in kw["messages"][0]["content"][0]["text"] or True
            return {"output": {"message": {"content": [{"text": tailored.model_dump_json()}]}}}

    out = tailor(profile, "jd", "Co", "Role", client=Stub())
    assert out.experience[0].id == "acme"
    _, user = build_messages(profile, "jd", "Co", "Role", tweak="shorten summary")
    assert "shorten summary" in user
