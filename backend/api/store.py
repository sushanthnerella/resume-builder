"""DynamoDB single table + S3 artifacts (ARCHITECTURE.md §4).

Items
  USER#me        / PROFILE          whole Profile JSON (one item; well under 400 KB)
  USER#me        / COMPANY#<slug>   company
  ROLE#<id>      / META             role  (GSI1: STATUS#<status> / updatedAt, GSI2: COMPANY#<slug> / createdAt)
  ROLE#<id>      / VER#<ts>         version
  JOB#<id>       / JOB              job
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.config import Config

from resume_engine.models import Profile

from .settings import Settings

USER = "USER#me"
STATUSES = ("draft", "applied", "interview", "offer", "rejected")


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or new_id()


def _clean(item: dict) -> dict:
    """Strip key attributes and convert Decimals for JSON responses."""
    out = {}
    for k, v in item.items():
        if k in ("PK", "SK", "GSI1PK", "GSI1SK", "GSI2PK", "GSI2SK"):
            continue
        out[k] = json.loads(json.dumps(v, default=lambda d: int(d) if d == int(d) else float(d))) \
            if isinstance(v, (Decimal, list, dict)) else v
    return out


def _dyn(v: Any) -> Any:
    """Python → DynamoDB-safe (floats become Decimal)."""
    return json.loads(json.dumps(v), parse_float=Decimal)


class Store:
    def __init__(self, s: Settings):
        self.s = s
        ddb = boto3.resource("dynamodb", region_name=s.region, endpoint_url=s.dynamodb_endpoint)
        self.table = ddb.Table(s.table)
        cfg = Config(signature_version="s3v4", s3={"addressing_style": "path"})
        self.s3 = boto3.client("s3", region_name=s.region, endpoint_url=s.s3_endpoint, config=cfg)
        self.s3_presign = boto3.client(
            "s3", region_name=s.region, endpoint_url=s.s3_public_endpoint or s.s3_endpoint, config=cfg
        )

    # ---------- setup (local dev / tests) ----------
    def create_resources(self) -> None:
        client = self.table.meta.client
        if self.s.table not in client.list_tables()["TableNames"]:
            attrs = ["PK", "SK", "GSI1PK", "GSI1SK", "GSI2PK", "GSI2SK"]
            client.create_table(
                TableName=self.s.table,
                BillingMode="PAY_PER_REQUEST",
                AttributeDefinitions=[{"AttributeName": a, "AttributeType": "S"} for a in attrs],
                KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"},
                           {"AttributeName": "SK", "KeyType": "RANGE"}],
                GlobalSecondaryIndexes=[
                    {"IndexName": g,
                     "KeySchema": [{"AttributeName": f"{g}PK", "KeyType": "HASH"},
                                   {"AttributeName": f"{g}SK", "KeyType": "RANGE"}],
                     "Projection": {"ProjectionType": "ALL"}}
                    for g in ("GSI1", "GSI2")
                ],
            )
            client.get_waiter("table_exists").wait(TableName=self.s.table)
        try:
            self.s3.head_bucket(Bucket=self.s.bucket)
        except Exception:
            kw = {} if self.s.region == "us-east-1" else {
                "CreateBucketConfiguration": {"LocationConstraint": self.s.region}}
            self.s3.create_bucket(Bucket=self.s.bucket, **kw)

    # ---------- profile ----------
    def get_profile(self) -> Profile | None:
        it = self.table.get_item(Key={"PK": USER, "SK": "PROFILE"}).get("Item")
        return Profile.model_validate_json(it["data"]) if it else None

    def put_profile(self, p: Profile) -> None:
        self.table.put_item(Item={"PK": USER, "SK": "PROFILE", "data": p.model_dump_json(),
                                  "updatedAt": now()})

    # ---------- companies ----------
    def upsert_company(self, name: str) -> dict:
        slug = slugify(name)
        existing = self.get_company(slug)
        if existing:
            return existing
        item = {"PK": USER, "SK": f"COMPANY#{slug}", "slug": slug, "name": name.strip(),
                "website": "", "notes": "", "createdAt": now()}
        self.table.put_item(Item=item)
        return _clean(item)

    def get_company(self, slug: str) -> dict | None:
        it = self.table.get_item(Key={"PK": USER, "SK": f"COMPANY#{slug}"}).get("Item")
        return _clean(it) if it else None

    def update_company(self, slug: str, **fields) -> dict | None:
        if not self.get_company(slug):
            return None
        names = {f"#{k}": k for k in fields}
        vals = {f":{k}": v for k, v in fields.items()}
        r = self.table.update_item(
            Key={"PK": USER, "SK": f"COMPANY#{slug}"},
            UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in fields),
            ExpressionAttributeNames=names, ExpressionAttributeValues=vals, ReturnValues="ALL_NEW")
        return _clean(r["Attributes"])

    def list_companies(self) -> list[dict]:
        r = self.table.query(KeyConditionExpression=Key("PK").eq(USER) & Key("SK").begins_with("COMPANY#"))
        return [_clean(i) for i in r["Items"]]

    # ---------- roles ----------
    def create_role(self, company_slug: str, title: str, jd: str) -> dict:
        rid, ts = new_id(), now()
        jd_key = f"roles/{rid}/jd.txt"
        self.s3.put_object(Bucket=self.s.bucket, Key=jd_key, Body=jd.encode(), ContentType="text/plain")
        item = {"PK": f"ROLE#{rid}", "SK": "META", "id": rid, "companySlug": company_slug,
                "title": title.strip(), "jdKey": jd_key, "status": "draft", "appliedAt": "",
                "createdAt": ts, "updatedAt": ts, "latestVersion": "", "atsScore": None,
                "GSI1PK": "STATUS#draft", "GSI1SK": ts,
                "GSI2PK": f"COMPANY#{company_slug}", "GSI2SK": ts}
        self.table.put_item(Item=item)
        return _clean(item)

    def get_role(self, rid: str) -> dict | None:
        it = self.table.get_item(Key={"PK": f"ROLE#{rid}", "SK": "META"}).get("Item")
        return _clean(it) if it else None

    def get_jd(self, role: dict) -> str:
        return self.s3.get_object(Bucket=self.s.bucket, Key=role["jdKey"])["Body"].read().decode()

    def roles_for_company(self, slug: str) -> list[dict]:
        r = self.table.query(IndexName="GSI2", KeyConditionExpression=Key("GSI2PK").eq(f"COMPANY#{slug}"),
                             ScanIndexForward=False)
        return [_clean(i) for i in r["Items"]]

    def roles_by_status(self, status: str) -> list[dict]:
        r = self.table.query(IndexName="GSI1", KeyConditionExpression=Key("GSI1PK").eq(f"STATUS#{status}"),
                             ScanIndexForward=False)
        return [_clean(i) for i in r["Items"]]

    def update_role(self, rid: str, **fields) -> dict | None:
        role = self.get_role(rid)
        if not role:
            return None
        fields["updatedAt"] = now()
        if "status" in fields:
            fields["GSI1PK"] = f"STATUS#{fields['status']}"
            if fields["status"] == "applied" and not role.get("appliedAt"):
                fields["appliedAt"] = fields["updatedAt"]
        fields["GSI1SK"] = fields["updatedAt"]
        names = {f"#{k}": k for k in fields}
        vals = {f":{k}": _dyn(v) for k, v in fields.items()}
        r = self.table.update_item(
            Key={"PK": f"ROLE#{rid}", "SK": "META"},
            UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in fields),
            ExpressionAttributeNames=names, ExpressionAttributeValues=vals, ReturnValues="ALL_NEW")
        return _clean(r["Attributes"])

    # ---------- versions ----------
    def put_version(self, rid: str, ts: str, files: dict[str, bytes], meta: dict) -> dict:
        keys = {}
        ctypes = {"tex": "application/x-tex", "pdf": "application/pdf", "json": "application/json"}
        for name, body in files.items():
            key = f"roles/{rid}/{ts}/{name}"
            self.s3.put_object(Bucket=self.s.bucket, Key=key, Body=body,
                               ContentType=ctypes.get(name.rsplit(".", 1)[-1], "application/octet-stream"))
            keys[name] = key
        item = {"PK": f"ROLE#{rid}", "SK": f"VER#{ts}", "ts": ts, "roleId": rid, "files": keys,
                "createdAt": now(), **_dyn(meta)}
        self.table.put_item(Item=item)
        return _clean(item)

    def list_versions(self, rid: str) -> list[dict]:
        r = self.table.query(KeyConditionExpression=Key("PK").eq(f"ROLE#{rid}") & Key("SK").begins_with("VER#"),
                             ScanIndexForward=False)
        return [_clean(i) for i in r["Items"]]

    def get_version(self, rid: str, ts: str) -> dict | None:
        it = self.table.get_item(Key={"PK": f"ROLE#{rid}", "SK": f"VER#{ts}"}).get("Item")
        return _clean(it) if it else None

    def read_file(self, key: str) -> bytes:
        return self.s3.get_object(Bucket=self.s.bucket, Key=key)["Body"].read()

    def presign(self, key: str, filename: str, expires: int = 300) -> str:
        return self.s3_presign.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.s.bucket, "Key": key,
                    "ResponseContentDisposition": f'attachment; filename="{filename}"'},
            ExpiresIn=expires)

    # ---------- jobs ----------
    def create_job(self, rid: str, kind: str) -> dict:
        jid, ts = new_id(), now()
        item = {"PK": f"JOB#{jid}", "SK": "JOB", "id": jid, "roleId": rid, "kind": kind,
                "status": "RUNNING", "step": "queued", "createdAt": ts, "updatedAt": ts,
                "versionTs": "", "error": ""}
        self.table.put_item(Item=item)
        return _clean(item)

    def update_job(self, jid: str, **fields) -> None:
        fields["updatedAt"] = now()
        self.table.update_item(
            Key={"PK": f"JOB#{jid}", "SK": "JOB"},
            UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in fields),
            ExpressionAttributeNames={f"#{k}": k for k in fields},
            ExpressionAttributeValues={f":{k}": _dyn(v) for k, v in fields.items()})

    def get_job(self, jid: str) -> dict | None:
        it = self.table.get_item(Key={"PK": f"JOB#{jid}", "SK": "JOB"}).get("Item")
        return _clean(it) if it else None
