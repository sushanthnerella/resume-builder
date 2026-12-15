import os
import time

os.environ["STORE"] = "local"
os.environ["FAKE_LLM"] = "1"
os.environ.setdefault("DATA_DIR", "/tmp/rb-test-data")

from fastapi.testclient import TestClient  # noqa: E402

from app.api import app  # noqa: E402
from app.latex import esc  # noqa: E402

c = TestClient(app)


def test_escape():
    assert esc("a & b_c 50% ~70 **X**") == r"a \& b\_c 50\% $\sim$70 \textbf{X}"


def test_full_flow():
    r = c.post("/generate", json={"company": "Acme AI", "role": "AI Engineer", "jd": "We need Python RAG FastAPI " * 5})
    assert r.status_code == 200, r.text
    jid, role_id = r.json()["jobId"], r.json()["roleId"]
    for _ in range(60):
        j = c.get(f"/jobs/{jid}").json()
        if j["status"] != "RUNNING":
            break
        time.sleep(0.5)
    assert j["status"] == "READY", j.get("error")
    assert any("Kubernetes" in w for w in j["warnings"])  # fabricated skill removed
    role = c.get(f"/roles/{role_id}").json()
    v = role["versions"][0]
    assert "Kubernetes" in v["ats"]["missing_not_in_profile"]
    assert "cover.pdf" in v["files"]
    assert c.patch(f"/roles/{role_id}", json={"status": "applied"}).json()["status"] == "applied"
