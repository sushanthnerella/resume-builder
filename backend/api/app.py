"""FastAPI app (Lambda "api" via Mangum; uvicorn locally).

Auth: in AWS, API Gateway's Cognito JWT authorizer rejects unauthenticated calls
before they reach this code (Phase 7). Locally there is no auth.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from resume_engine.models import Profile

from .jobs import run_generation
from .settings import get_settings
from .store import STATUSES, Store, slugify

app = FastAPI(title="Resume Builder API", version="0.1.0")
_settings = get_settings()
app.add_middleware(CORSMiddleware, allow_origins=list(_settings.cors_origins),
                   allow_methods=["*"], allow_headers=["*"])


@lru_cache
def _store() -> Store:
    s = Store(get_settings())
    if s.s.create_resources:
        s.create_resources()
    return s


def store() -> Store:
    return _store()


# ---------- schemas ----------
class GenerateIn(BaseModel):
    company: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=160)
    jd: str = Field(min_length=20, max_length=50_000)
    model: str | None = None


class TweakIn(BaseModel):
    instruction: str = Field(min_length=2, max_length=2000)
    fromVersion: str | None = None  # defaults to the latest
    model: str | None = None


class RolePatch(BaseModel):
    status: Literal[STATUSES] | None = None  # type: ignore[valid-type]
    title: str | None = None
    notes: str | None = None


class CompanyPatch(BaseModel):
    website: str | None = None
    notes: str | None = None


# ---------- routes ----------
@app.get("/health")
def health():
    return {"ok": True}


@app.get("/profile")
def get_profile(st: Store = Depends(store)):
    p = st.get_profile()
    if p is None:
        raise HTTPException(404, "No profile yet")
    return p


@app.put("/profile")
def put_profile(p: Profile, st: Store = Depends(store)):
    st.put_profile(p)
    return p


@app.get("/companies")
def list_companies(st: Store = Depends(store)):
    out = []
    for c in st.list_companies():
        roles = st.roles_for_company(c["slug"])
        out.append({**c, "roleCount": len(roles),
                    "lastActivity": max((r["updatedAt"] for r in roles), default=c["createdAt"])})
    return sorted(out, key=lambda c: c["lastActivity"], reverse=True)


@app.get("/companies/{slug}")
def get_company(slug: str, st: Store = Depends(store)):
    c = st.get_company(slug)
    if not c:
        raise HTTPException(404, "Company not found")
    return {**c, "roles": st.roles_for_company(slug)}


@app.patch("/companies/{slug}")
def patch_company(slug: str, body: CompanyPatch, st: Store = Depends(store)):
    fields = body.model_dump(exclude_none=True)
    c = st.update_company(slug, **fields) if fields else st.get_company(slug)
    if not c:
        raise HTTPException(404, "Company not found")
    return c


@app.get("/roles")
def list_roles(status: str | None = None, st: Store = Depends(store)):
    statuses = [status] if status else list(STATUSES)
    if status and status not in STATUSES:
        raise HTTPException(400, f"status must be one of {STATUSES}")
    roles = [r for s in statuses for r in st.roles_by_status(s)]
    return sorted(roles, key=lambda r: r["updatedAt"], reverse=True)


@app.get("/roles/{rid}")
def get_role(rid: str, st: Store = Depends(store)):
    r = st.get_role(rid)
    if not r:
        raise HTTPException(404, "Role not found")
    return {**r, "company": st.get_company(r["companySlug"]), "jd": st.get_jd(r),
            "versions": st.list_versions(rid)}


@app.patch("/roles/{rid}")
def patch_role(rid: str, body: RolePatch, st: Store = Depends(store)):
    fields = body.model_dump(exclude_none=True)
    r = st.update_role(rid, **fields) if fields else st.get_role(rid)
    if not r:
        raise HTTPException(404, "Role not found")
    return r


@app.get("/roles/{rid}/versions/{ts}")
def get_version(rid: str, ts: str, st: Store = Depends(store)):
    v = st.get_version(rid, ts)
    if not v:
        raise HTTPException(404, "Version not found")
    report = json.loads(st.read_file(v["files"]["report.json"]))
    tailored = json.loads(st.read_file(v["files"]["tailored.json"]))
    return {**v, "report": report, "tailored": tailored}


@app.get("/roles/{rid}/versions/{ts}/download/{name}")
def download(rid: str, ts: str, name: str, st: Store = Depends(store)):
    v = st.get_version(rid, ts)
    if not v or name not in v["files"]:
        raise HTTPException(404, "File not found")
    role = st.get_role(rid)
    base = f"{role['companySlug']}-{slugify(role['title'])}"
    return {"url": st.presign(v["files"][name], f"{base}-{name}")}


def _start(st: Store, bg: BackgroundTasks, rid: str, kind: str, **kw) -> dict:
    job = st.create_job(rid, kind)
    if st.s.runner != "local":
        raise HTTPException(501, f"Runner {st.s.runner!r} not implemented yet")
    bg.add_task(run_generation, st, job["id"], rid, **kw)
    return {"jobId": job["id"], "roleId": rid}


@app.post("/generate", status_code=202)
def generate(body: GenerateIn, bg: BackgroundTasks, st: Store = Depends(store)):
    if st.get_profile() is None:
        raise HTTPException(409, "Fill in your profile before generating.")
    company = st.upsert_company(body.company)
    role = st.create_role(company["slug"], body.role, body.jd)
    return _start(st, bg, role["id"], "generate", model_id=body.model)


@app.post("/roles/{rid}/tweak", status_code=202)
def tweak(rid: str, body: TweakIn, bg: BackgroundTasks, st: Store = Depends(store)):
    role = st.get_role(rid)
    if not role:
        raise HTTPException(404, "Role not found")
    parent = body.fromVersion or role.get("latestVersion")
    if not parent:
        raise HTTPException(409, "No version to tweak yet")
    return _start(st, bg, rid, "tweak", model_id=body.model, tweak=body.instruction, parent_ts=parent)


@app.post("/roles/{rid}/regenerate", status_code=202)
def regenerate(rid: str, bg: BackgroundTasks, st: Store = Depends(store)):
    if not st.get_role(rid):
        raise HTTPException(404, "Role not found")
    return _start(st, bg, rid, "generate")


@app.get("/jobs/{jid}")
def get_job(jid: str, st: Store = Depends(store)):
    j = st.get_job(jid)
    if not j:
        raise HTTPException(404, "Job not found")
    return j


@app.get("/dashboard")
def dashboard(st: Store = Depends(store)):
    counts = {s: len(st.roles_by_status(s)) for s in STATUSES}
    recent = list_roles(None, st)[:10]
    return {"counts": counts, "companies": len(st.list_companies()), "recent": recent}
