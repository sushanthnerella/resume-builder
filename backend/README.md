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
