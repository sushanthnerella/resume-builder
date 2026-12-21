# Local dev stack

```bash
docker compose -f local/docker-compose.yml up --build
```

- API: http://localhost:8000/docs (interactive Swagger)
- MinIO console: http://localhost:9001 (local / localpassword)
- DynamoDB Local: http://localhost:8001

By default `FAKE_LLM=1` is set, which replaces Bedrock with a deterministic stub, so the whole flow works with no AWS account. Generating with the real model is `FAKE_LLM=0`. Bedrock needs real AWS credentials, but the containers use dummy keys for DynamoDB Local and MinIO. Until Phase 7 splits those credentials apart, the simplest way to call Bedrock is to run the CLI outside docker (`backend/README.md`).

Seed your profile:

```bash
curl -X PUT localhost:8000/profile -H 'content-type: application/json' -d @examples/profile.example.json
```

Without docker (tests use moto, an in-memory mock of AWS):

```bash
cd backend && pip install -r requirements.txt && python -m pytest
```
