"""Storage: DynamoDB + S3 in AWS, JSON file + folder locally (STORE=local)."""
import json
import os
import threading
from decimal import Decimal
from pathlib import Path

LOCAL = os.environ.get("STORE", "aws") == "local"
DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parents[1] / ".data"))
TABLE = os.environ.get("TABLE_NAME", "ResumeBuilder")
BUCKET = os.environ.get("BUCKET_NAME", "")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://localhost:8000")


def _plain(o):
    if isinstance(o, list):
        return [_plain(x) for x in o]
    if isinstance(o, dict):
        return {k: _plain(v) for k, v in o.items()}
    if isinstance(o, Decimal):
        return int(o) if o == int(o) else float(o)
    return o


class _Local:
    _lock = threading.Lock()

    def __init__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.db = DATA_DIR / "db.json"

    def _load(self):
        return json.loads(self.db.read_text()) if self.db.exists() else {}

    def put(self, item):
        with self._lock:
            d = self._load()
            d[f"{item['pk']}|{item['sk']}"] = item
            self.db.write_text(json.dumps(d, indent=1))

    def get(self, pk, sk):
        with self._lock:  # a write in progress leaves the file briefly empty
            return self._load().get(f"{pk}|{sk}")

    def query(self, pk, prefix=""):
        with self._lock:
            d = self._load()
        items = [v for v in d.values() if v["pk"] == pk and v["sk"].startswith(prefix)]
        return sorted(items, key=lambda i: i["sk"])

    def delete(self, pk, sk):
        with self._lock:
            d = self._load()
            d.pop(f"{pk}|{sk}", None)
            self.db.write_text(json.dumps(d, indent=1))

    def put_blob(self, key, data: bytes):
        p = DATA_DIR / "files" / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get_blob(self, key) -> bytes:
        return (DATA_DIR / "files" / key).read_bytes()

    def url(self, key):
        return f"{PUBLIC_URL}/files/{key}"


class _Aws:
    def __init__(self):
        import boto3
        self.t = boto3.resource("dynamodb").Table(TABLE)
        self.s3 = boto3.client("s3")

    def put(self, item):
        self.t.put_item(Item=json.loads(json.dumps(item), parse_float=Decimal))

    def get(self, pk, sk):
        r = self.t.get_item(Key={"pk": pk, "sk": sk}).get("Item")
        return _plain(r) if r else None

    def query(self, pk, prefix=""):
        from boto3.dynamodb.conditions import Key
        cond = Key("pk").eq(pk) & Key("sk").begins_with(prefix) if prefix else Key("pk").eq(pk)
        out, kw = [], {"KeyConditionExpression": cond}
        while True:
            r = self.t.query(**kw)
            out += r["Items"]
            if "LastEvaluatedKey" not in r:
                return _plain(out)
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]

    def delete(self, pk, sk):
        self.t.delete_item(Key={"pk": pk, "sk": sk})

    def put_blob(self, key, data: bytes):
        self.s3.put_object(Bucket=BUCKET, Key=key, Body=data)

    def get_blob(self, key) -> bytes:
        return self.s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()

    def url(self, key):
        return self.s3.generate_presigned_url(
            "get_object", Params={"Bucket": BUCKET, "Key": key}, ExpiresIn=600)


_store = None


def db():
    global _store
    if _store is None:
        _store = _Local() if LOCAL else _Aws()
    return _store
