# Core engine (Phase 2)

`resume_engine/` is the pipeline from ARCHITECTURE.md §5, as plain Python. Each module will be wrapped by its own Lambda later.

| Module | Step |
|---|---|
| `models.py` | Profile (master data) + TailoredResume (the LLM's JSON) |
| `tailor.py` | One Bedrock `converse` call (gpt-oss), prompt in `prompts/tailor_system.md` |
| `validate.py` | No-fabrication checks: unknown skills, invented numbers, and unknown experience/project ids are dropped. Weak verbs and long bullets are flagged as warnings. |
| `render.py` | Fills `templates/resume.tex` through Jinja2 (`\VAR{}` / `\BLOCK{}`), with every value LaTeX-escaped |
| `compile.py` | tectonic or pdflatex → PDF and page count |
| `ats.py` | Deterministic score: keyword coverage, title, sections, parse check, missing keywords |
| `pipeline.py` | Runs the steps above, re-tailoring up to 2 times if the PDF is longer than 1 page |

```bash
cd backend && pip install -r requirements.txt && python -m pytest
# offline (no Bedrock):
python -m resume_engine.cli --profile ../examples/profile.example.json --jd ../examples/jd.example.txt \
  --company Acme --role "Backend Engineer" --tailored ../examples/tailored.example.json --out out
# real (needs AWS creds + Bedrock gpt-oss access):
AWS_REGION=us-west-2 python -m resume_engine.cli --profile my_profile.json --jd jd.txt --company X --role Y
```
Requires `pdflatex` (texlive-latex-extra and lmodern) or `tectonic` for the PDF. Pass `--no-pdf` to skip it.

# API (Phase 4)

`api/` is a FastAPI app. It runs under `uvicorn` locally and as a Lambda through Mangum (`api/lambda_handler.py`). Data lives in a single DynamoDB table plus S3; the layout is in `api/store.py`.

| Method | Path | Purpose |
|---|---|---|
| GET/PUT | `/profile` | Master profile |
| POST | `/generate` | `{company, role, jd, model?}` creates the company (if new), role and job; returns `{jobId, roleId}` with status 202 |
| GET | `/jobs/{id}` | Poll: `RUNNING` (with `step`), then `READY` (with `versionTs`) or `FAILED` (with `error`) |
| GET | `/companies`, `/companies/{slug}` | Companies with role counts / roles of one company |
| PATCH | `/companies/{slug}` | Website, notes |
| GET | `/roles?status=` | Applications, filterable by status |
| GET/PATCH | `/roles/{id}` | Role detail (JD, versions) / set status, title, notes |
| POST | `/roles/{id}/tweak` | `{instruction, fromVersion?}` creates a new version from the previous one's JSON |
| POST | `/roles/{id}/regenerate` | Fresh generation for the same JD |
| GET | `/roles/{id}/versions/{ts}` | Version with ATS report and tailored JSON |
| GET | `/roles/{id}/versions/{ts}/download/{file}` | Presigned S3 URL (`resume.pdf`, `resume.tex`, `tailored.json`, `report.json`) |
| GET | `/dashboard` | Counts by status and recent roles |

Jobs run in a background thread locally (`JOB_RUNNER=local`). Phase 7 moves them to Step Functions. `FAKE_LLM=1` swaps Bedrock for a deterministic stub. Tests use moto, so no AWS account or docker is needed.
