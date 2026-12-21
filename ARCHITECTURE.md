# Resume Builder — Architecture

Personal, single-user app: paste a job description → get a tailored resume in a
fixed LaTeX template (`.tex` + PDF), an ATS score, and an optional cover letter.
Every generation is saved under **Company → Role → Versions**.

Status: **Phase 2 (core engine) and Phase 4 (API + DynamoDB + S3, local stack) built.** See `backend/README.md` and `local/README.md`.

---

## 1. Requirements (agreed)

| # | Requirement |
|---|-------------|
| R1 | One **Profile** page holds everything: experience, all projects, skills, education, achievements. It grows over time (no fixed counts). |
| R2 | Input per generation = **company name + role title + pasted JD**. |
| R3 | The LLM picks the best-matching projects/experience bullets and rewrites them using the rules from `reference/ResumeSkills`. |
| R4 | **No fabrication.** The LLM may only use skills/facts present in the profile. JD skills you don't have are reported as *missing keywords*, never inserted. |
| R5 | Output is always the **exact LaTeX template** from the reference resume (`templates/resume.tex`), compiled to a one-page PDF. |
| R6 | ATS score + missing-keyword report, approach based on `reference/Resume-Matcher`. |
| R7 | Cover letter generated with the same JD (rules from `cover-letter-generator` skill). |
| R8 | Download only (no in-browser LaTeX editor). A **"Tweak"** box lets you type an instruction ("shorten summary", "focus on RAG") → new LLM call → new version. |
| R9 | History grouped by **Company → Roles → Versions**, with application status. Many roles per company. |
| R10 | Single-user auth, custom login page. |
| R11 | Fully serverless on AWS (learning goal), default AWS URLs. |
| R12 | LLM: OpenAI open-weight models on **Amazon Bedrock** (`gpt-oss-20b` default, `gpt-oss-120b` optional). No SageMaker. |
| R13 | Next.js UI: futuristic but hand-crafted look, subtle micro-animations. |

---

## 2. High-level diagram

```
 Browser (Next.js UI)
     │  login (Cognito, custom form)            ┌──────────────┐
     ├────────────────────────────────────────► │   Cognito    │
     │  JWT                                     └──────────────┘
     ▼
 Amplify Hosting (Next.js SSR/static + CloudFront)
     │  fetch /api/*  (Authorization: Bearer JWT)
     ▼
 API Gateway (HTTP API, JWT authorizer = Cognito)
     │
     ▼
 Lambda "api"  (Python FastAPI + Mangum)
     │  CRUD profile / companies / roles / versions
     │  POST /generate → starts Step Functions execution, returns jobId
     │
     ├──► DynamoDB (single table)
     ├──► S3 (JD text, .tex, .pdf, cover letter) — presigned download URLs
     └──► Step Functions "generate-resume"
              │
              ├─1 Lambda "tailor"    → Bedrock gpt-oss (1 call) → JSON content
              ├─2 Lambda "validate"  → no-fabrication + rules checks (code)
              ├─3 Lambda "render"    → JSON → LaTeX via Jinja2 template
              ├─4 Lambda "compile"   → container image w/ TeX → PDF, page count
              │      └─ if >1 page → back to 1 with "shorten" hint (max 2 retries)
              ├─5 Lambda "ats-score" → PDF text extraction + keyword scoring
              ├─6 Lambda "cover-letter" (parallel branch) → Bedrock → .tex/.pdf
              └─7 write results to S3 + DynamoDB, status = READY

 Frontend polls GET /jobs/{jobId} every ~2s (or later: WebSocket/AppSync).
```

Why Step Functions instead of one big Lambda: API Gateway has a ~29 s timeout;
LLM + LaTeX compile can exceed that. Step Functions also gives retries, a visual
execution log, and teaches a core AWS service.

---

## 3. AWS services and their role

| Service | Used for | Cost note (single user) |
|---|---|---|
| **Amplify Hosting** | Build + host Next.js, CI from GitHub branch | ~free tier / cents |
| **Cognito User Pool** | Auth; one user, self-signup disabled; custom login form via Amplify JS (no hosted UI) | Free under 10k MAU |
| **API Gateway (HTTP API)** | Public REST entry, JWT authorizer | Cents |
| **Lambda** | `api`, `tailor`, `validate`, `render`, `compile` (container), `ats-score`, `cover-letter` | Free tier covers it |
| **ECR** | Image for the `compile` Lambda (TeX Live minimal / Tectonic) | Small storage |
| **Step Functions (Standard)** | Generation pipeline orchestration | Free tier 4k transitions/mo |
| **DynamoDB (on-demand)** | Profile, companies, roles, versions, jobs | Free tier |
| **S3** | Artifacts (`.tex`, `.pdf`, JD, cover letter), presigned URLs | Cents |
| **Bedrock** | `openai.gpt-oss-20b-1:0` (default), `openai.gpt-oss-120b-1:0` (quality) | Fractions of a cent per resume |
| **Secrets/SSM Parameter Store** | Config (model id, table names) | Free (standard params) |
| **CloudWatch** | Logs, alarms | Free tier |
| **AWS Budgets** | Monthly cost alert (e.g. $5) | Free |
| **IAM** | Least-privilege role per Lambda | Free |
| **AWS CDK (Python)** | Infrastructure as code for all of the above | — |

Region: one that offers the gpt-oss models on Bedrock (confirm in console; set
once in CDK config).

---

## 4. Data model (DynamoDB single table `ResumeBuilder`)

| Entity | PK | SK | Key attributes |
|---|---|---|---|
| Profile | `USER#me` | `PROFILE` | header (name, phone, email, links), summary seeds, education, achievements |
| Experience | `USER#me` | `EXP#<id>` | company, title, dates, location, bullets[] (master bullets), tech[] |
| Project | `USER#me` | `PROJ#<id>` | name, tagline, tech[], bullets[], links, priority |
| Skill | `USER#me` | `SKILL#<category>` | items[] (the allowed-skills whitelist) |
| Company | `USER#me` | `COMPANY#<slug>` | name, website, notes, createdAt |
| Role | `ROLE#<id>` | `META` | companySlug, title, jdKey, status (draft/applied/interview/offer/rejected), appliedAt, latestVersion, atsScore. GSI2 = `COMPANY#<slug>` for roles by company |
| Version | `ROLE#<id>` | `VER#<ts>` | texKey, pdfKey, coverKey, atsScore, missingKeywords[], model, tweakInstruction, parentVersion |
| Job | `JOB#<id>` | `JOB` | status (RUNNING/READY/FAILED), executionArn, versionRef, error |

GSI1 (`STATUS#<status>`, `updatedAt`) gives the dashboard's "all applications by status / date" view. GSI2 (`COMPANY#<slug>`, `createdAt`) lists a company's roles.
As built, the Profile is stored as a single JSON item (`USER#me / PROFILE`) instead of one item per experience, project or skill. It's simpler and well under the 400 KB item limit.

S3 layout: `s3://<bucket>/roles/<roleId>/<versionTs>/{jd.txt,resume.tex,resume.pdf,cover.tex,cover.pdf}`

---

## 5. Generation pipeline in detail

1. **Tailor (one Bedrock call).** Prompt = system rules (condensed from the
   ResumeSkills `SKILL.md` files: `job-description-analyzer`, `resume-tailor`,
   `resume-bullet-writer`, `resume-quantifier`, `resume-ats-optimizer`,
   `tech-resume-optimizer`, `resume-formatter`) + full profile JSON + JD (+ tweak
   instruction if any). Output = **strict JSON** (summary, skills by category,
   chosen experience bullets, 3–4 chosen projects, achievements, JD keywords
   detected). The LLM never writes LaTeX.
2. **Validate (code).** Every skill in output ∈ profile whitelist; every metric
   in a bullet exists in the source bullet; chosen project IDs exist; bullet
   length and verb rules. Violations → one repair call or drop the item.
3. **Render (code).** Jinja2 with custom delimiters fills `templates/resume.tex`
   (your exact preamble/layout). All text passes through a LaTeX escaper
   (`& % $ # _ { } ~ ^ \`). Bold-verb pattern `\textbf{Verb}` applied in code.
4. **Compile.** `pdflatex` (or Tectonic) in a Lambda container; read page count.
   >1 page → loop back to Tailor with "trim N lines" hint (max 2 loops).
5. **ATS score.** Extract text from the PDF (proves it is parseable), then score:
   keyword coverage (hard skills weighted), title match, section presence,
   parse sanity. Logic ported from Resume-Matcher's matching approach, run
   deterministically (no extra LLM call). Missing keywords listed separately —
   these are the ones you don't have per R4.
6. **Cover letter** runs in parallel after Tailor, same JD + profile.
7. **Persist** to S3/DynamoDB; job → READY; UI shows PDF preview + downloads.

Tweak = same pipeline with `tweakInstruction` + previous version's JSON → new Version.

---

## 6. Frontend (Next.js App Router, TypeScript, Tailwind, Framer Motion)

| Route | Purpose |
|---|---|
| `/login` | Custom Cognito sign-in form |
| `/` dashboard | Stats + recent applications, status pipeline |
| `/profile` | Edit experience, projects, skills, education, achievements (add/reorder) |
| `/generate` | Company (autocomplete existing), role, JD textarea → live pipeline progress |
| `/companies` | List of companies applied to |
| `/companies/[slug]` | Roles in that company |
| `/roles/[id]` | JD, versions list, PDF preview, ATS score, missing keywords, cover letter, tweak box, downloads, status changer |

Design direction: dark, precise, "instrument panel" feel — monospace accents,
thin grid lines, one accent color, no purple-gradient/glassmorphism clichés.
Micro-animations: pipeline step ticks, score count-up, hover reveals, page
transitions. Final palette/references to be picked before UI build.

---

## 7. Repository layout (planned)

```
resume-builder/
├─ ARCHITECTURE.md
├─ reference/            # vendored: ResumeSkills (MIT), Resume-Matcher (Apache-2.0)
├─ templates/            # resume.tex, cover.tex (Jinja2-LaTeX)
├─ prompts/              # condensed skill rules used in the Bedrock prompt
├─ backend/              # FastAPI api + pipeline lambdas (Python)
│  ├─ api/  tailor/  validate/  render/  compile/ (Dockerfile)  ats/  cover/
│  └─ shared/            # models, dynamo, s3, bedrock client, latex escaper
├─ frontend/             # Next.js app
├─ infra/                # AWS CDK (Python) stacks
└─ local/                # docker-compose for local dev (DynamoDB Local, MinIO, TeX)
```

Local dev on Windows: Docker Desktop runs backend + TeX + DynamoDB Local;
Bedrock is called for real with your AWS credentials.

---

## 8. Build phases

1. **AWS setup** (guided): IAM user + CLI profile, Bedrock gpt-oss model access, Budget alert, CDK bootstrap.
2. **Core engine locally**: template + escaper + compile + JSON schema + Bedrock tailor call, CLI test with your resume and one JD.
3. **ATS scorer + validator** (no-fabrication checks).
4. **API + DynamoDB + S3** (FastAPI), local docker-compose.
5. **Frontend**: profile, generate, companies/roles/history, downloads, tweak.
6. **Cover letter**.
7. **Infra (CDK)**: Cognito, API GW, Lambdas, Step Functions, Amplify → deploy.
8. Polish: animations, error states, cost alarms.

---

## 9. Open items

- Confirm Bedrock region + exact gpt-oss model IDs in your console.
- Pick UI color/vibe references before phase 5.
- Cover letter template style (plain LaTeX letter matching resume fonts?).
