"""Single Bedrock call (OpenAI gpt-oss via the Converse API) returning JSON."""
import json
import os
import re

MODELS = {
    "gpt-oss-20b": "openai.gpt-oss-20b-1:0",
    "gpt-oss-120b": "openai.gpt-oss-120b-1:0",
}
DEFAULT_MODEL = os.environ.get("DEFAULT_MODEL", "gpt-oss-20b")
REGION = os.environ.get("BEDROCK_REGION", os.environ.get("AWS_REGION", "us-west-2"))


def extract_json(text: str) -> dict:
    text = re.sub(r"<reasoning>.*?</reasoning>", "", text, flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("LLM returned no JSON")
    return json.loads(text[start:end + 1])


def call(system: str, user: str, model: str | None = None) -> dict:
    if os.environ.get("FAKE_LLM"):  # offline tests
        from .fake import fake_response
        return fake_response(user)
    import boto3
    client = boto3.client("bedrock-runtime", region_name=REGION)
    model_id = MODELS.get(model or DEFAULT_MODEL, model or MODELS[DEFAULT_MODEL])
    r = client.converse(
        modelId=model_id,
        system=[{"text": system}],
        messages=[{"role": "user", "content": [{"text": user}]}],
        inferenceConfig={"maxTokens": 6000, "temperature": 0.3},
    )
    text = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
    return extract_json(text)
