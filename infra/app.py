import aws_cdk as cdk

from stack import ResumeStack

app = cdk.App()
ResumeStack(app, "ResumeBuilder", env=cdk.Environment(
    account=app.node.try_get_context("account"), region=app.node.try_get_context("region") or "us-west-2"))
app.synth()
