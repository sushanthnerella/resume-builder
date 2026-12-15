"""Lambda entry points. All functions share one container image; CDK picks the handler."""
from . import pipeline


def tailor(event, _ctx):
    pipeline.step_tailor(event["jobId"])
    return {"jobId": event["jobId"]}


def build(event, _ctx):
    return {"jobId": event["jobId"], "retry": pipeline.step_build(event["jobId"])}


def finalize(event, _ctx):
    pipeline.step_finalize(event["jobId"])
    return {"jobId": event["jobId"]}


def fail(event, _ctx):
    err = event.get("error", {})
    pipeline.step_fail(event["jobId"], f"{err.get('Error')}: {err.get('Cause')}")
    return {"jobId": event["jobId"]}


def api(event, ctx):
    from mangum import Mangum
    from .api import app
    return Mangum(app)(event, ctx)
