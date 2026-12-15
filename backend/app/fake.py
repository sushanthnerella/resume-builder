"""Offline stand-in for Bedrock (FAKE_LLM=1): echoes the profile, plus one invented skill to test validation."""
import json
import re


def fake_response(user: str) -> dict:
    profile = json.loads(re.search(r"PROFILE:\n(.*?)\n\nJOB DESCRIPTION:", user, re.S).group(1))

    def bl(item):
        return [{"verb": b.split(" ", 1)[0], "text": b.split(" ", 1)[1]} for b in item["bullets"]]

    skills = [dict(s) for s in profile["skills"]]
    skills[0] = {**skills[0], "items": skills[0]["items"] + ["Kubernetes"]}
    return {
        "job_title": "AI Engineer",
        "summary": profile["summary"],
        "skills": skills,
        "experience": [{"id": e["id"], "bullets": bl(e)} for e in profile["experience"]],
        "projects": [{"id": p["id"], "bullets": bl(p)} for p in profile["projects"]],
        "achievements": [{"verb": a.split(" ", 1)[0], "text": a.split(" ", 1)[1]} for a in profile["achievements"]],
        "jd_keywords": {"hard": ["Python", "RAG", "FastAPI", "Kubernetes"], "soft": ["communication"]},
        "cover_letter": {"greeting": "Dear Hiring Team,", "paragraphs": ["Test paragraph one.", "Test two."],
                         "closing": "Sincerely,"},
    }
