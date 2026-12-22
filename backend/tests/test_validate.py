import copy
import json
from pathlib import Path

import pytest

from app.validate import validate

PROFILE = json.loads((Path(__file__).parents[1] / "seed" / "profile.json").read_text(encoding="utf-8"))
JD = "Acme Health is hiring a Senior AI Engineer. Our CareCloud platform serves 500 clinics. Need Python, RAG, Kubernetes."
KW = {"hard": ["Python", "RAG", "Kubernetes", "retrieval-augmented generation"], "soft": []}


def run(**content):
    return validate({"jd_keywords": KW, **copy.deepcopy(content)}, PROFILE, jd=JD, company="Acme Health",
                    role="Senior AI Engineer")


def bullet(text, item="chakravue"):
    verb, rest = text.split(" ", 1)
    c, warn = run(experience=[{"id": item, "bullets": [{"verb": verb, "text": rest}]}])
    e = next(x for x in c["experience_full"] if x["id"] == item)
    return e["bullets"][0] == {"verb": verb, "text": rest}, warn


def cover(sentence):
    c, warn = run(cover_letter={"greeting": "Dear Hiring Team,", "paragraphs": [sentence], "closing": "Sincerely,"})
    return c["cover_letter"]["paragraphs"] == [sentence], warn


@pytest.mark.parametrize("text", [
    "Built a **hybrid RAG** pipeline with ChromaDB and BM25 vector search, reducing hallucinations through doctor-reviewed evaluation.",
    "Engineered a retrieval-augmented generation (RAG) pipeline with ChromaDB, vector search and re-ranking.",
    "Led backend development for a hospital EMR serving **25,000+ patients** at two hospitals.",
    "Automated invoice capture with PP-OCR at 80–90% field accuracy.",
    "Cut hosting cost by ~70% by migrating production from AWS EC2 to E2E Networks.",
])
def test_supported_bullets_kept(text):
    ok, warn = bullet(text)
    assert ok, warn


@pytest.mark.parametrize("text,why", [
    ("Deployed the hospital EMR backend on kubernetes.", "Kubernetes"),
    ("Engineered a RAG pipeline with ChromaDB and Kafka.", "Kafka"),
    ("Cut hosting cost by 95% on E2E Networks.", "95%"),
    ("Served 25,000% more patients on the hospital EMR.", "25000%"),
    ("Developed the hospital EMR for millions of patients.", "scale"),
    ("Developed certified hospital EMR backend for patients.", "certification"),
    ("Negotiated supplier contracts and trained new sales staff overseas.", "too little"),
])
def test_fabricated_bullets_dropped(text, why):
    ok, warn = bullet(text)
    assert not ok and any(why in w for w in warn), warn


def test_leadership_must_be_in_the_same_entry():
    ok, warn = bullet("Led design of log anomaly detection pipelines with PyTorch.", "vishwasri")
    assert not ok and any("leadership" in w for w in warn)


def test_skill_from_elsewhere_is_flagged_not_dropped():
    ok, warn = bullet("Designed log anomaly detection pipelines with PyTorch and Redis.", "vishwasri")
    assert ok and any(w.startswith("Check: Redis") for w in warn)


@pytest.mark.parametrize("text", [
    "I am excited to apply for the Senior AI Engineer role at Acme Health.",
    "Your CareCloud platform serves 500 clinics and runs on Kubernetes.",
    "I would love to contribute to CareCloud.",
    "At ChakraVue AI Pvt. Ltd., I built a hybrid RAG pipeline with ChromaDB for a hospital EMR.",
    "I look forward to discussing how I can help.",
])
def test_supported_cover_sentences_kept(text):
    ok, warn = cover(text)
    assert ok, warn


@pytest.mark.parametrize("text", [
    "I have five years of experience with Python.",
    "I bring hands-on Kubernetes skills.",
    "I built CareCloud integrations with Python.",
    "I served 500 clinics.",
    "I am a certified engineer.",
    "I managed procurement negotiations across several overseas factories.",
    "Acme Health recently raised a round from Sequoia.",
])
def test_fabricated_cover_sentences_removed(text):
    ok, warn = cover(text)
    assert not ok and any(w.startswith("Cover letter") for w in warn)


def test_only_the_bad_cover_sentence_goes():
    c, _ = run(cover_letter={"greeting": "Dear Jane Doe,", "closing": "Sincerely,",
                             "paragraphs": ["I am excited to apply. I know Kubernetes well.", "I know Kafka well."]})
    assert c["cover_letter"]["paragraphs"] == ["I am excited to apply."]
    assert c["cover_letter"]["greeting"] == "Dear Hiring Team,"


def test_summary_falls_back():
    assert run(summary="Senior AI Engineer building RAG applications in Python.")[0]["summary"] == PROFILE["summary"]
    good = "AI Engineer building **RAG** and LLM applications in Python and FastAPI for 25,000+ patient records."
    assert run(summary=good)[0]["summary"] == good


def test_profile_itself_passes():
    """The user's own wording must never be rejected."""
    def split(b):
        v, r = b.split(" ", 1)
        return {"verb": v, "text": r}
    _, warn = run(summary=PROFILE["summary"], skills=PROFILE["skills"],
                  achievements=[split(a) for a in PROFILE["achievements"]],
                  **{k: [{"id": x["id"], "bullets": [split(b) for b in x["bullets"]]} for x in PROFILE[k]]
                     for k in ("experience", "projects")})
    assert not [w for w in warn if not w.startswith("Check:")], warn
