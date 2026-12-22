# Resume Forge

Paste a JD → tailored one-page resume in your exact LaTeX template (`.tex` + PDF), ATS score,
cover letter. History by Company → Role → Version. Design: [ARCHITECTURE.md](ARCHITECTURE.md).

```
backend/   FastAPI + pipeline (tailor → validate → render/compile → ATS). One Docker image for all Lambdas.
frontend/  Next.js static export (dashboard, profile, generate, applications, role/versions/tweak)
infra/     AWS CDK: Cognito, API Gateway, Lambda, Step Functions, DynamoDB, S3, CloudFront, Budget
reference/ ResumeSkills (MIT) + Resume-Matcher (Apache-2.0), vendored
```

## 1. Run locally (Windows, no AWS needed for UI testing)

Needs Python 3.12, Node 20+, and a TeX distribution (MiKTeX on Windows, or use Docker below).

```powershell
cd backend
pip install -r requirements.txt
$env:STORE="local"; $env:FAKE_LLM="1"      # FAKE_LLM = offline stub, remove to call Bedrock
uvicorn app.api:app --port 8000
```

```powershell
cd frontend
npm install
npm run dev        # http://localhost:3000  (public/config.json has auth:false locally)
```

To use the real model locally: remove `FAKE_LLM`, run `aws configure` with your keys, and set
`$env:BEDROCK_REGION="us-west-2"` (the region where you enabled gpt-oss).

Tests: `cd backend; pip install -r requirements-dev.txt; pytest`.

## 2. AWS one-time setup

1. **Bedrock** console → *Model access* → enable **gpt-oss-20b** and **gpt-oss-120b** (region e.g. `us-west-2`).
2. Install AWS CLI and run `aws configure` (IAM user with admin for the deploy).
3. Install Docker Desktop (CDK builds the Lambda image).
4. `npm install -g aws-cdk` then `cd infra; pip install -r requirements.txt; cdk bootstrap`.

## 3. Deploy

```powershell
cd frontend; npm install; npm run build; cd ..\infra
cdk deploy -c region=us-west-2 -c bedrockRegion=us-west-2 -c budgetEmail=you@example.com
```

Outputs: `SiteUrl` (your app), `ApiUrl`, `UserPoolId`. The site gets its config (API URL, Cognito
IDs) from a generated `config.json`, so no rebuild is needed.

Create your login (self sign-up is disabled):

```powershell
aws cognito-idp admin-create-user --user-pool-id <UserPoolId> --username you@example.com --user-attributes Name=email,Value=you@example.com Name=email_verified,Value=true
```

You get a temporary password by email; the login page asks you to set a permanent one.

## How the no-fabrication guard works

The LLM returns JSON only. `backend/app/validate.py` then checks it against your profile:

- **Skills** not in your profile are removed.
- **Bullets and achievements** are dropped if they contain a number, named tool, missing JD skill,
  leadership/award/seniority claim, or mostly new wording that the source entry doesn't support.
- **Summary**: same checks; if it fails, your own profile summary is used.
- **Cover letter**: checked sentence by sentence; unsupported sentences are removed.

Everything removed shows up as "validator notes"; JD skills you lack appear as **skill gaps**. A note
also flags a real skill of yours used in an entry that doesn't mention it. These are word-level rules,
not understanding: a false claim built only from words in your profile can still pass, so read the
resume and cover letter before sending.
