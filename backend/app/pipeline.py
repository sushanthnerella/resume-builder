"""Generation pipeline steps. Used by Step Functions (handlers.py) and locally (run_local)."""
import json
import time
from datetime import date
from pathlib import Path

from . import ats, latex, llm
from .store import db
from .validate import validate

SYSTEM = (Path(__file__).parent / "prompts" / "system.md").read_text()
MAX_RETRIES = 2


def get_profile() -> dict:
    p = db().get("USER#me", "PROFILE")
    if not p:
        p = {"data": json.loads((Path(__file__).parents[1] / "seed" / "profile.json").read_text())}
    return p["data"]


def job(jid):
    return db().get(f"JOB#{jid}", "JOB")


def update_job(j, **kw):
    j.update(kw, updatedAt=int(time.time()))
    db().put(j)
    return j


def prefix(j):
    return f"roles/{j['roleId']}/{j['versionTs']}/"


def step_tailor(jid):
    j = job(jid)
    update_job(j, step="tailor", status="RUNNING")
    profile = get_profile()
    jd = db().get_blob(f"roles/{j['roleId']}/jd.txt").decode()
    parts = [f"PROFILE:\n{json.dumps(profile, indent=1)}", f"JOB DESCRIPTION:\n{jd}"]
    if j.get("parentVersion"):
        prev = db().get_blob(f"roles/{j['roleId']}/{j['parentVersion']}/content.json").decode()
        parts.append(f"PREVIOUS VERSION (JSON) — apply the tweak to it:\n{prev}")
    if j.get("tweak"):
        parts.append(f"USER TWEAK INSTRUCTION (follow it, but never break the hard rules):\n{j['tweak']}")
    if j.get("hint"):
        parts.append(f"LENGTH FIX: {j['hint']}")
    raw = llm.call(SYSTEM, "\n\n".join(parts), j.get("model"))
    content, warnings = validate(raw, profile, jd=jd, company=j["companyName"], role=j["roleTitle"])
    db().put_blob(prefix(j) + "content.json", json.dumps(content, indent=1).encode())
    update_job(j, warnings=warnings)


def step_build(jid) -> bool:
    """Render + compile. Returns True if the pipeline should loop back to tailor."""
    j = job(jid)
    update_job(j, step="compile")
    profile = get_profile()
    c = json.loads(db().get_blob(prefix(j) + "content.json"))
    h = profile["header"]
    tex = latex.render("resume.tex.j2", h=h, c=c, experience=c["experience_full"],
                       projects=c["projects_full"], education=profile["education"])
    pdf, pages = latex.compile_pdf(tex)
    db().put_blob(prefix(j) + "resume.tex", tex.encode())
    db().put_blob(prefix(j) + "resume.pdf", pdf)
    cl = c.get("cover_letter")
    if cl and cl.get("paragraphs"):
        ctex = latex.render("cover.tex.j2", h=h, cl=cl, company=j["companyName"], role=j["roleTitle"],
                            date=date.today().strftime("%d %B %Y"))
        cpdf, _ = latex.compile_pdf(ctex)
        db().put_blob(prefix(j) + "cover.tex", ctex.encode())
        db().put_blob(prefix(j) + "cover.pdf", cpdf)
    attempt = j.get("attempt", 0)
    if pages > 1 and attempt < MAX_RETRIES:
        update_job(j, attempt=attempt + 1,
                   hint=f"The resume rendered to {pages} pages. Shorten it to fit ONE page: "
                        f"fewer/shorter bullets, 3 projects, tighter summary.")
        return True
    if pages > 1:
        update_job(j, warnings=j.get("warnings", []) + [f"Still {pages} pages after {MAX_RETRIES} retries"])
    return False


def step_finalize(jid):
    j = job(jid)
    update_job(j, step="ats")
    profile = get_profile()
    c = json.loads(db().get_blob(prefix(j) + "content.json"))
    jd = db().get_blob(f"roles/{j['roleId']}/jd.txt").decode()
    text = latex.pdf_text(db().get_blob(prefix(j) + "resume.pdf"))
    result = ats.score(text, jd, c["jd_keywords"], c.get("job_title") or j["roleTitle"], profile)
    has_cover = bool(c.get("cover_letter", {}).get("paragraphs"))
    slug = j["roleId"].split("--")[0]
    db().put({
        "pk": f"ROLE#{j['roleId']}", "sk": f"VER#{j['versionTs']}", "versionTs": j["versionTs"],
        "roleId": j["roleId"], "ats": result, "model": j.get("model"), "tweak": j.get("tweak"),
        "parentVersion": j.get("parentVersion"), "warnings": j.get("warnings", []),
        "files": ["resume.tex", "resume.pdf"] + (["cover.tex", "cover.pdf"] if has_cover else []),
        "createdAt": int(time.time()),
    })
    role = db().get(f"COMPANY#{slug}", f"ROLE#{j['roleId']}")
    if role:
        role.update(latestVersion=j["versionTs"], latestScore=result["score"])
        db().put(role)
    update_job(j, step="done", status="READY")


def step_fail(jid, error):
    j = job(jid)
    if j:
        update_job(j, status="FAILED", error=str(error)[:3000])


def run_local(jid):
    try:
        while True:
            step_tailor(jid)
            if not step_build(jid):
                break
        step_finalize(jid)
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        step_fail(jid, e)
