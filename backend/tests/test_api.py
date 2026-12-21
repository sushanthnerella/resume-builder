import json
import os
from pathlib import Path

import pytest

EX = Path(__file__).resolve().parents[2] / "examples"


@pytest.fixture
def client(monkeypatch):
    for k, v in {"AWS_ACCESS_KEY_ID": "x", "AWS_SECRET_ACCESS_KEY": "x", "AWS_REGION": "us-west-2",
                 "FAKE_LLM": "1", "COMPILE_PDF": "0", "CREATE_RESOURCES": "1"}.items():
        monkeypatch.setenv(k, v)
    from moto import mock_aws
    with mock_aws():
        from fastapi.testclient import TestClient
        from api import app as appmod
        appmod._store.cache_clear()
        yield TestClient(appmod.app)
        appmod._store.cache_clear()


def test_full_flow(client):
    jd = (EX / "jd.example.txt").read_text()
    assert client.post("/generate", json={"company": "Acme", "role": "Backend Eng", "jd": jd}).status_code == 409

    profile = json.loads((EX / "profile.example.json").read_text())
    assert client.put("/profile", json=profile).status_code == 200
    assert client.get("/profile").json()["header"]["name"] == "Alex Doe"

    r = client.post("/generate", json={"company": "Acme Corp", "role": "Backend Engineer", "jd": jd})
    assert r.status_code == 202
    job = client.get(f"/jobs/{r.json()['jobId']}").json()   # TestClient runs background tasks inline
    assert job["status"] == "READY", job
    rid = r.json()["roleId"]

    role = client.get(f"/roles/{rid}").json()
    assert role["company"]["slug"] == "acme-corp" and len(role["versions"]) == 1
    v1 = role["versions"][0]
    assert v1["atsScore"] > 0 and "Go" in v1["missingKeywords"]

    detail = client.get(f"/roles/{rid}/versions/{v1['ts']}").json()
    assert detail["report"]["ats"]["score"] == v1["atsScore"]
    url = client.get(f"/roles/{rid}/versions/{v1['ts']}/download/resume.tex").json()["url"]
    assert "acme-corp-backend-engineer-resume.tex" in url

    t = client.post(f"/roles/{rid}/tweak", json={"instruction": "shorten summary"})
    assert client.get(f"/jobs/{t.json()['jobId']}").json()["status"] == "READY"
    versions = client.get(f"/roles/{rid}").json()["versions"]
    assert len(versions) == 2 and versions[0]["parentVersion"] == v1["ts"]
    assert versions[0]["tweakInstruction"] == "shorten summary"

    assert client.patch(f"/roles/{rid}", json={"status": "applied"}).json()["appliedAt"]
    assert client.patch(f"/roles/{rid}", json={"status": "bogus"}).status_code == 422
    assert [x["id"] for x in client.get("/roles?status=applied").json()] == [rid]
    assert client.get("/roles?status=draft").json() == []

    # second role at same company reuses it
    client.post("/generate", json={"company": "ACME corp", "role": "ML Engineer", "jd": jd})
    companies = client.get("/companies").json()
    assert len(companies) == 1 and companies[0]["roleCount"] == 2
    d = client.get("/dashboard").json()
    assert d["counts"]["applied"] == 1 and d["counts"]["draft"] == 1


def test_failed_job_reports_error(client):
    profile = json.loads((EX / "profile.example.json").read_text())
    client.put("/profile", json=profile)
    rid = client.post("/generate", json={"company": "X", "role": "Y", "jd": "x" * 30}).json()["roleId"]
    r = client.post(f"/roles/{rid}/tweak", json={"instruction": "hi", "fromVersion": "nope"})
    j = client.get(f"/jobs/{r.json()['jobId']}").json()
    assert j["status"] == "FAILED" and "not found" in j["error"]
