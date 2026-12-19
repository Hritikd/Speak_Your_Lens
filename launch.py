"""CloudShell release tool. Plan only by default. No installing, credential setup or role reuse."""

import base64
import datetime as dt
import hashlib
import json
import os
import sys
import time
from pathlib import Path

NAME = "byfriday-r5"
REGION = "us-east-1"
MODEL = "mistral.mistral-large-3-675b-instruct"
ZIP = "ByFriday-R5-Lambda.zip"


def item(typ, **props):
    return {"Type": "AWS::" + typ, "Properties": props}


def sub(s):
    return {"Fn::Sub": s}


def attr(name, field="Arn"):
    return {"Fn::GetAtt": [name, field]}


def template(end):
    cutoff = dt.datetime.fromtimestamp(end, dt.timezone.utc)
    # A one-time scheduled event, plus a second chance two minutes later.
    fnarn = sub("arn:aws:lambda:us-east-1:${AWS::AccountId}:function:" + NAME)

    def allow(actions, resource):
        return dict(Effect="Allow", Action=actions, Resource=resource)

    def rule(delta):
        d = cutoff + dt.timedelta(minutes=delta)
        return item(
            "Events::Rule",
            ScheduleExpression=d.strftime("cron(%M %H %d %m ? %Y)"),
            State="ENABLED",
            Targets=[
                dict(
                    Id="close",
                    Arn=attr("Shop"),
                    Input=json.dumps(dict(closeWindow=NAME)),
                    RetryPolicy=dict(
                        MaximumEventAgeInSeconds=600, MaximumRetryAttempts=3
                    ),
                )
            ],
        )

    res = {
        "Sessions": item(
            "DynamoDB::Table",
            TableName=NAME,
            BillingMode="PAY_PER_REQUEST",
            OnDemandThroughput=dict(MaxReadRequestUnits=80, MaxWriteRequestUnits=100),
            TimeToLiveSpecification=dict(AttributeName="expires", Enabled=True),
            KeySchema=[dict(AttributeName="pk", KeyType="HASH")],
            AttributeDefinitions=[dict(AttributeName="pk", AttributeType="S")],
        ),
        "Execution": item(
            "IAM::Role",
            RoleName=NAME + "-runtime",
            AssumeRolePolicyDocument=dict(
                Version="2012-10-17",
                Statement=[
                    dict(
                        Effect="Allow",
                        Principal={"Service": "lambda.amazonaws.com"},
                        Action="sts:AssumeRole",
                    )
                ],
            ),
            Policies=[
                dict(
                    PolicyName="FictionalShop",
                    PolicyDocument=dict(
                        Version="2012-10-17",
                        Statement=[
                            allow(
                                ["dynamodb:GetItem", "dynamodb:PutItem"],
                                attr("Sessions"),
                            ),
                            allow(
                                "bedrock:InvokeModel",
                                "arn:aws:bedrock:us-east-1::foundation-model/" + MODEL,
                            ),
                            allow("lambda:DeleteFunctionUrlConfig", fnarn),
                        ],
                    ),
                )
            ],
        ),
        "Shop": item(
            "Lambda::Function",
            FunctionName=NAME,
            Role=attr("Execution"),
            Runtime="python3.13",
            Architectures=["x86_64"],
            Handler="index.handler",
            Timeout=22,
            MemorySize=256,
            ReservedConcurrentExecutions=2,
            Environment={"Variables": {"DEMO_END": str(end), "RANK_MODE": "bounded"}},
            Code={
                "ZipFile": "def handler(event,context): return {'statusCode':503,'body':'Opening soon'}"
            },
        ),
        "Shutdown": rule(0),
        "RetryShutdown": rule(2),
        "Link": item("Lambda::Url", AuthType="NONE", TargetFunctionArn=attr("Shop")),
        "EndpointPermission": item(
            "Lambda::Permission",
            Principal="*",
            Action="lambda:InvokeFunctionUrl",
            FunctionName={"Ref": "Shop"},
            FunctionUrlAuthType="NONE",
        ),
        "InvokeOnlyThroughUrl": item(
            "Lambda::Permission",
            Principal="*",
            Action="lambda:InvokeFunction",
            FunctionName={"Ref": "Shop"},
            InvokedViaFunctionUrl=True,
        ),
    }
    for k in ("Shutdown", "RetryShutdown"):
        res[k + "Permission"] = item(
            "Lambda::Permission",
            Principal="events.amazonaws.com",
            Action="lambda:InvokeFunction",
            FunctionName={"Ref": "Shop"},
            SourceArn=attr(k),
        )
    res["Link"]["DependsOn"] = ["ShutdownPermission", "RetryShutdownPermission"]
    for k in ("EndpointPermission", "InvokeOnlyThroughUrl"):
        res[k]["DependsOn"] = "Link"
    return dict(
        AWSTemplateFormatVersion="2010-09-09",
        Resources=res,
        Outputs={"Url": {"Value": attr("Link", "FunctionUrl")}},
    )


def deploy(digest):
    if os.environ.get("AWS_REGION") != REGION or not os.environ.get(
        "AWS_EXECUTION_ENV", ""
    ).startswith("CloudShell"):
        raise SystemExit("Use only the reviewed event CloudShell session in us-east-1.")
    data = Path(__file__).with_name(ZIP).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("Release checksum mismatch")
    import boto3
    from botocore.config import Config

    cfg = Config(retries={"total_max_attempts": 1})
    cf = boto3.client("cloudformation", region_name=REGION, config=cfg)
    fn = boto3.client("lambda", region_name=REGION, config=cfg)
    end = int(time.time() // 60) * 60 + 3600
    body = json.dumps(template(end))
    cf.validate_template(TemplateBody=body)
    ident = cf.create_stack(
        StackName=NAME,
        TemplateBody=body,
        Capabilities=["CAPABILITY_NAMED_IAM"],
        TimeoutInMinutes=10,
        OnFailure="DELETE",
    )["StackId"]
    # Create-only. Never re-use or update a prior stack.
    cf.get_waiter("stack_create_complete").wait(
        StackName=ident, WaiterConfig=dict(Delay=6, MaxAttempts=110)
    )
    try:
        result = fn.update_function_code(FunctionName=NAME, ZipFile=data)
        if (
            result["CodeSha256"]
            != base64.b64encode(hashlib.sha256(data).digest()).decode()
        ):
            raise ValueError("Uploaded code hash mismatch")
        fn.get_waiter("function_updated_v2").wait(FunctionName=NAME)
        stack = cf.describe_stacks(StackName=ident)["Stacks"][0]
        url = stack["Outputs"][0]["OutputValue"]
        if not url.startswith("https://") or not url.endswith(
            ".lambda-url.us-east-1.on.aws/"
        ):
            raise ValueError("Unexpected host")
        import urllib.request

        with urllib.request.urlopen(url + "healthz", timeout=12) as res:
            health = json.load(res)
        if (
            not health.get("hosted")
            or not health.get("synthetic")
            or not health.get("liveEnabled")
        ):
            raise ValueError("Health check failed")
    except Exception:
        cf.delete_stack(StackName=ident)
        raise
    print(
        "Fictional shop",
        url,
        "closes by",
        dt.datetime.fromtimestamp(end, dt.timezone.utc),
        flush=True,
    )
    print(
        "After the window, remove this disposable stack with aws cloudformation delete-stack --stack-name byfriday-r5 --region us-east-1",
        flush=True,
    )


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--approved-public-hour":
        deploy(sys.argv[2])
    else:
        print(json.dumps(template(int(time.time() // 60) * 60 + 3600), indent=2))
