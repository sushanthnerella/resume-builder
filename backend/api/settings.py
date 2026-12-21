"""Runtime configuration from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    table: str = os.environ.get("TABLE_NAME", "ResumeBuilder")
    bucket: str = os.environ.get("BUCKET_NAME", "resume-builder-artifacts")
    region: str = os.environ.get("AWS_REGION", "us-west-2")
    dynamodb_endpoint: str | None = os.environ.get("DYNAMODB_ENDPOINT") or None
    s3_endpoint: str | None = os.environ.get("S3_ENDPOINT") or None
    # Endpoint the *browser* uses for presigned URLs (MinIO via localhost in docker-compose).
    s3_public_endpoint: str | None = os.environ.get("S3_PUBLIC_ENDPOINT") or None
    fake_llm: bool = os.environ.get("FAKE_LLM", "0") == "1"
    compile_pdf: bool = os.environ.get("COMPILE_PDF", "1") == "1"
    create_resources: bool = os.environ.get("CREATE_RESOURCES", "0") == "1"
    # "local": background thread in this process. "stepfunctions": Phase 7.
    runner: str = os.environ.get("JOB_RUNNER", "local")
    cors_origins: tuple[str, ...] = tuple(
        o for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o
    )


def get_settings() -> Settings:
    return Settings()
