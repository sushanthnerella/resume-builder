"""FastAPI app (Lambda via Mangum, or `uvicorn app.api:app` locally)."""
import json
import os
import re
import threading
import time
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import pipeline
from .store import DATA_DIR, LOCAL, db

app = FastAPI(title="Resume Builder")
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"])
STATUSES = {"draft", "applied", "interview", "offer", "rejected"}


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "company"


def start(job):
    db().put(job)
    if LOCAL:
        threading.Thread(target=pipeline.run_local, args=(job["jobId"],), daemon=True).start()
    else:
        import boto3
        arn = boto3.client("stepfunctions").start_execution(
            stateMachineArn=os.environ["STATE_MACHINE_ARN"], name=job["jobId"],
            input=json.dumps({"jobId": job["jobId"]}))["executionArn"]
        job["executionArn"] = arn
        db().put(job)
    return {"jobId": job["jobId"], "roleId": job["roleId"]}


def new_job(role, company_name, **kw):
    jid = uuid.uuid4().hex[:12]
    return {"pk": f"JOB#{jid}", "sk": "JOB", "jobId": jid, "roleId": role["roleId"],
            "roleTitle": role["title"], "companyName": company_name,
            "versionTs": time.strftime("%Y%m%dT%H%M%S"), "status": "RUNNING", "step": "queued",
            "attempt": 0, "createdAt": int(time.time()), **kw}


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/profile")
def get_profile():
    return pipeline.get_profile()


@app.put("/profile")
def put_profile(profile: dict):
    for k in ("header", "skills", "experience", "projects", "education"):
        if k not in profile:
            raise HTTPException(400, f"missing {k}")
    for sec in ("experience", "projects"):
        for x in profile[sec]:
            x.setdefault("id", uuid.uuid4().hex[:8])
    db().put({"pk": "USER#me", "sk": "PROFILE", "data": profile, "updatedAt": int(time.time())})
    return profile


class GenerateIn(BaseModel):
    company: str
    role: str
    jd: str
    model: str | None = None


@app.post("/generate")
def generate(body: GenerateIn):
    if len(body.jd.strip()) < 50:
        raise HTTPException(400, "Paste the full job description")
    slug = slugify(body.company)
    if not db().get("USER#me", f"COMPANY#{slug}"):
        db().put({"pk": "USER#me", "sk": f"COMPANY#{slug}", "slug": slug, "name": body.company.strip(),
                  "createdAt": int(time.time())})
    role_id = f"{slug}--{uuid.uuid4().hex[:8]}"
    role = {"pk": f"COMPANY#{slug}", "sk": f"ROLE#{role_id}", "roleId": role_id, "title": body.role.strip(),
            "status": "draft", "companySlug": slug, "companyName": body.company.strip(),
            "createdAt": int(time.time())}
    db().put(role)
    db().put_blob(f"roles/{role_id}/jd.txt", body.jd.encode())
    return start(new_job(role, body.company.strip(), model=body.model))


class TweakIn(BaseModel):
    instruction: str
    fromVersion: str
    model: str | None = None


def _role(role_id):
    r = db().get(f"COMPANY#{role_id.split('--')[0]}", f"ROLE#{role_id}")
    if not r:
        raise HTTPException(404, "role not found")
    return r


@app.post("/roles/{role_id}/tweak")
def tweak(role_id: str, body: TweakIn):
    r = _role(role_id)
    return start(new_job(r, r["companyName"], model=body.model, tweak=body.instruction,
                         parentVersion=body.fromVersion))


@app.get("/jobs/{jid}")
def get_job(jid: str):
    j = db().get(f"JOB#{jid}", "JOB")
    if not j:
        raise HTTPException(404)
    return j


@app.get("/companies")
def companies():
    out = []
    for c in db().query("USER#me", "COMPANY#"):
        roles = db().query(f"COMPANY#{c['slug']}", "ROLE#")
        out.append({**c, "roles": roles})
    return sorted(out, key=lambda c: -max([r["createdAt"] for r in c["roles"]] or [0]))


@app.get("/companies/{slug}")
def company(slug: str):
    c = db().get("USER#me", f"COMPANY#{slug}")
    if not c:
        raise HTTPException(404)
    return {**c, "roles": db().query(f"COMPANY#{slug}", "ROLE#")}


@app.get("/roles/{role_id}")
def role(role_id: str):
    r = _role(role_id)
    versions = sorted(db().query(f"ROLE#{role_id}", "VER#"), key=lambda v: v["sk"], reverse=True)
    jd = db().get_blob(f"roles/{role_id}/jd.txt").decode()
    return {**r, "jd": jd, "versions": versions}


class StatusIn(BaseModel):
    status: str


@app.patch("/roles/{role_id}")
def set_status(role_id: str, body: StatusIn):
    if body.status not in STATUSES:
        raise HTTPException(400, "bad status")
    r = _role(role_id)
    r["status"] = body.status
    if body.status == "applied" and not r.get("appliedAt"):
        r["appliedAt"] = int(time.time())
    db().put(r)
    return r


@app.delete("/roles/{role_id}")
def delete_role(role_id: str):
    r = _role(role_id)
    for v in db().query(f"ROLE#{role_id}", "VER#"):
        db().delete(v["pk"], v["sk"])
    db().delete(r["pk"], r["sk"])
    return {"ok": True}


@app.get("/roles/{role_id}/versions/{ts}/files/{name}")
def file_url(role_id: str, ts: str, name: str):
    if name not in {"resume.tex", "resume.pdf", "cover.tex", "cover.pdf"}:
        raise HTTPException(400)
    return {"url": db().url(f"roles/{role_id}/{ts}/{name}")}


if LOCAL:
    from fastapi.staticfiles import StaticFiles
    (DATA_DIR / "files").mkdir(parents=True, exist_ok=True)
    app.mount("/files", StaticFiles(directory=DATA_DIR / "files"), name="files")
