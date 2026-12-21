"""Tailor step: one Bedrock call (gpt-oss) → TailoredResume JSON (R3, R12)."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .models import Profile, TailoredResume

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
DEFAULT_MODEL = os.environ.get("BEDROCK_MODEL_ID", "openai.gpt-oss-20b-1:0")


def build_messages(
    profile: Profile,
    jd: str,
    company: str,
    role: str,
    tweak: str | None = None,
    previous: TailoredResume | None = None,
    shorten_hint: str | None = None,
) -> tuple[str, str]:
    system = (PROMPTS / "tailor_system.md").read_text(encoding="utf-8")
    parts = [
        f"COMPANY: {company}\nROLE: {role}",
        f"JOB DESCRIPTION:\n{jd.strip()}",
        f"PROFILE (JSON):\n{profile.model_dump_json(indent=1)}",
    ]
    if previous:
        parts.append(f"PREVIOUS VERSION (JSON):\n{previous.model_dump_json(indent=1)}")
    if tweak:
        parts.append(f"USER TWEAK INSTRUCTION (apply it, rules still apply):\n{tweak}")
    if shorten_hint:
        parts.append(f"LENGTH: the last render exceeded one page. {shorten_hint}")
    parts.append("Return the JSON object now.")
    return system, "\n\n".join(parts)


def parse_json(text: str) -> dict:
    # gpt-oss may emit <reasoning>…</reasoning> or fences; take the outermost object.
    text = re.sub(r"<reasoning>.*?</reasoning>", "", text, flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("No JSON object in model output")
    return json.loads(text[start : end + 1])


def call_bedrock(system: str, user: str, model_id: str = DEFAULT_MODEL, client=None) -> str:
    import boto3

    client = client or boto3.client("bedrock-runtime", region_name=os.environ.get("AWS_REGION", "us-west-2"))
    resp = client.converse(
        modelId=model_id,
        system=[{"text": system}],
        messages=[{"role": "user", "content": [{"text": user}]}],
        inferenceConfig={"maxTokens": 4096, "temperature": 0.3},
    )
    blocks = resp["output"]["message"]["content"]
    return "".join(b.get("text", "") for b in blocks)


def tailor(profile: Profile, jd: str, company: str, role: str, *, model_id: str = DEFAULT_MODEL,
           client=None, **kw) -> TailoredResume:
    system, user = build_messages(profile, jd, company, role, **kw)
    raw = call_bedrock(system, user, model_id=model_id, client=client)
    return TailoredResume.model_validate(parse_json(raw))


_FAKE_STOP = {"we", "you", "our", "the", "and", "senior", "junior", "engineer", "i"}


def fake_tailor(profile: Profile, jd: str, company: str, role: str, **_) -> TailoredResume:
    """Deterministic stand-in for Bedrock (FAKE_LLM=1): copies profile content, no rewriting."""
    jd_l = jd.lower()
    skills = {c: i for c, i in profile.skills.items() if i}
    kws = {s for s in profile.all_skills() if s.lower() in jd_l}
    # plus capitalised/tech-looking JD tokens (e.g. "Kubernetes", "Go", "CI/CD"), so missing keywords show up
    first_words = {m.group(1) for m in re.finditer(r"(?:^|[.!?\n]\s*)([A-Za-z]+)", jd)}
    for tok in re.findall(r"\b[A-Z][A-Za-z0-9+#./-]*\b", jd):
        if tok not in first_words and tok.lower() not in _FAKE_STOP:
            kws.add(tok.rstrip("."))
    kws = sorted(kws)
    projects = sorted(profile.projects, key=lambda p: -p.priority)[:4]
    return TailoredResume(
        summary=(profile.summary_seeds[0] if profile.summary_seeds else ""),
        skills=skills,
        experience=[{"id": e.id, "bullets": e.bullets[:5]} for e in profile.experience],
        projects=[{"id": p.id, "bullets": p.bullets[:3]} for p in projects],
        achievements=profile.achievements,
        jd_keywords=kws,
    )
