from pathlib import Path

from aws_cdk import (CfnOutput, Duration, RemovalPolicy, Stack, aws_apigatewayv2 as apigw,
                     aws_apigatewayv2_authorizers as authz, aws_apigatewayv2_integrations as integ,
                     aws_budgets as budgets, aws_cloudfront as cf, aws_cloudfront_origins as origins,
                     aws_cognito as cognito, aws_dynamodb as ddb, aws_iam as iam, aws_lambda as lambda_,
                     aws_s3 as s3, aws_s3_deployment as s3deploy, aws_stepfunctions as sfn,
                     aws_stepfunctions_tasks as tasks)
from constructs import Construct

ROOT = Path(__file__).resolve().parents[1]


class ResumeStack(Stack):
    def __init__(self, scope: Construct, cid: str, **kw):
        super().__init__(scope, cid, **kw)
        model = self.node.try_get_context("model") or "gpt-oss-20b"
        bedrock_region = self.node.try_get_context("bedrockRegion") or self.region
        budget_email = self.node.try_get_context("budgetEmail")

        table = ddb.Table(self, "Table", partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
                          sort_key=ddb.Attribute(name="sk", type=ddb.AttributeType.STRING),
                          billing_mode=ddb.BillingMode.PAY_PER_REQUEST, removal_policy=RemovalPolicy.RETAIN,
                          point_in_time_recovery=True)
        files = s3.Bucket(self, "Files", block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                          enforce_ssl=True, removal_policy=RemovalPolicy.RETAIN,
                          cors=[s3.CorsRule(allowed_methods=[s3.HttpMethods.GET], allowed_origins=["*"])])

        pool = cognito.UserPool(self, "Users", self_sign_up_enabled=False,
                                sign_in_aliases=cognito.SignInAliases(email=True),
                                password_policy=cognito.PasswordPolicy(min_length=10),
                                removal_policy=RemovalPolicy.RETAIN)
        client = pool.add_client("Web", auth_flows=cognito.AuthFlow(user_srp=True), generate_secret=False)

        env = {"TABLE_NAME": table.table_name, "BUCKET_NAME": files.bucket_name,
               "DEFAULT_MODEL": model, "BEDROCK_REGION": bedrock_region}

        def fn(name, handler, timeout=60, mem=1024):
            f = lambda_.DockerImageFunction(
                self, name, code=lambda_.DockerImageCode.from_image_asset(
                    str(ROOT / "backend"), cmd=[f"app.handlers.{handler}"]),
                timeout=Duration.seconds(timeout), memory_size=mem, environment=env,
                architecture=lambda_.Architecture.X86_64)
            table.grant_read_write_data(f)
            files.grant_read_write(f)
            return f

        tailor = fn("Tailor", "tailor", timeout=300)
        tailor.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel", "bedrock:Converse"],
            resources=[f"arn:aws:bedrock:{bedrock_region}::foundation-model/openai.*"]))
        build = fn("Build", "build", timeout=120, mem=2048)
        finalize = fn("Finalize", "finalize")
        fail = fn("Fail", "fail", timeout=30)

        def task(name, f):
            return tasks.LambdaInvoke(self, name, lambda_function=f, payload_response_only=True,
                                      retry_on_service_exceptions=True)

        t_tailor, t_build, t_final = task("TailorStep", tailor), task("BuildStep", build), task("FinalizeStep", finalize)
        t_fail = tasks.LambdaInvoke(self, "MarkFailed", lambda_function=fail, payload_response_only=True,
                                    payload=sfn.TaskInput.from_object({
                                        "jobId": sfn.JsonPath.string_at("$.jobId"),
                                        "error": sfn.JsonPath.object_at("$.error")})).next(sfn.Fail(self, "Failed"))
        for t in (t_tailor, t_build, t_final):
            t.add_catch(t_fail, result_path="$.error")
        definition = t_tailor.next(t_build).next(
            sfn.Choice(self, "OnePage?")
            .when(sfn.Condition.boolean_equals("$.retry", True), t_tailor)
            .otherwise(t_final))
        machine = sfn.StateMachine(self, "Generate", definition_body=sfn.DefinitionBody.from_chainable(definition),
                                   timeout=Duration.minutes(15))

        api_fn = fn("Api", "api", timeout=29, mem=512)
        machine.grant_start_execution(api_fn)
        api_fn.add_environment("STATE_MACHINE_ARN", machine.state_machine_arn)

        http = apigw.HttpApi(self, "Http", cors_preflight=apigw.CorsPreflightOptions(
            allow_origins=["*"], allow_headers=["authorization", "content-type"],
            allow_methods=[apigw.CorsHttpMethod.ANY]))
        http.add_routes(path="/{proxy+}", methods=[apigw.HttpMethod.GET, apigw.HttpMethod.POST,
                                                   apigw.HttpMethod.PUT, apigw.HttpMethod.PATCH,
                                                   apigw.HttpMethod.DELETE],
                        integration=integ.HttpLambdaIntegration("ApiInt", api_fn),
                        authorizer=authz.HttpUserPoolAuthorizer("Jwt", pool, user_pool_clients=[client]))

        site = s3.Bucket(self, "Site", block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                         removal_policy=RemovalPolicy.DESTROY, auto_delete_objects=True)
        index_fn = cf.Function(self, "IndexFn", code=cf.FunctionCode.from_inline(
            "function handler(e){var r=e.request;if(r.uri.endsWith('/'))r.uri+='index.html';"
            "else if(!r.uri.includes('.'))r.uri+='/index.html';return r;}"))
        dist = cf.Distribution(self, "Cdn", default_root_object="index.html",
                               default_behavior=cf.BehaviorOptions(
                                   origin=origins.S3BucketOrigin.with_origin_access_control(site),
                                   function_associations=[cf.FunctionAssociation(
                                       function=index_fn, event_type=cf.FunctionEventType.VIEWER_REQUEST)],
                                   viewer_protocol_policy=cf.ViewerProtocolPolicy.REDIRECT_TO_HTTPS),
                               error_responses=[cf.ErrorResponse(http_status=403, response_http_status=200,
                                                                 response_page_path="/index.html")])
        out_dir = ROOT / "frontend" / "out"
        if out_dir.exists():
            s3deploy.BucketDeployment(self, "Deploy", destination_bucket=site, distribution=dist, sources=[
                s3deploy.Source.asset(str(out_dir)),
                s3deploy.Source.json_data("config.json", {
                    "apiUrl": http.api_endpoint, "auth": True, "region": self.region,
                    "userPoolId": pool.user_pool_id, "clientId": client.user_pool_client_id})])

        if budget_email:
            budgets.CfnBudget(self, "Budget", budget=budgets.CfnBudget.BudgetDataProperty(
                budget_type="COST", time_unit="MONTHLY",
                budget_limit=budgets.CfnBudget.SpendProperty(amount=5, unit="USD")),
                notifications_with_subscribers=[budgets.CfnBudget.NotificationWithSubscribersProperty(
                    notification=budgets.CfnBudget.NotificationProperty(
                        comparison_operator="GREATER_THAN", notification_type="ACTUAL", threshold=80),
                    subscribers=[budgets.CfnBudget.SubscriberProperty(subscription_type="EMAIL",
                                                                      address=budget_email)])])

        CfnOutput(self, "SiteUrl", value=f"https://{dist.distribution_domain_name}")
        CfnOutput(self, "ApiUrl", value=http.api_endpoint)
        CfnOutput(self, "UserPoolId", value=pool.user_pool_id)
