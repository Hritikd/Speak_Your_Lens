import json
import unittest
from unittest.mock import Mock, patch

import launch
from cloud import dispatch, handler
from preview import DOMAIN, Memory


class Window(unittest.TestCase):
    def test_restricted(self):
        t = launch.template(1900000020)
        resources = t["Resources"]
        f = resources["Shop"]["Properties"]
        self.assertEqual(f["ReservedConcurrentExecutions"], 2)
        self.assertEqual(f["Runtime"], "python3.13")
        self.assertEqual(f["Handler"], "index.handler")
        self.assertEqual(f["Environment"]["Variables"]["DEMO_END"], "1900000020")
        role = resources["Execution"]["Properties"]
        policy = role["Policies"][0]["PolicyDocument"]["Statement"]
        self.assertNotIn("*", json.dumps(policy))
        self.assertEqual(
            policy[1]["Resource"],
            "arn:aws:bedrock:us-east-1::foundation-model/mistral.mistral-large-3-675b-instruct",
        )
        self.assertTrue(
            resources["InvokeOnlyThroughUrl"]["Properties"]["InvokedViaFunctionUrl"]
        )
        self.assertEqual(len(resources["Link"]["DependsOn"]), 2)
        self.assertIn("2030", resources["Shutdown"]["Properties"]["ScheduleExpression"])

    def test_boundary(self):
        e = {
            "rawPath": "/healthz",
            "requestContext": {"domainName": DOMAIN, "http": {"method": "GET"}},
            "headers": {"host": DOMAIN},
        }
        for now, expected in [(5, 410), (50, 200), (3649, 200), (3650, 410)]:
            self.assertEqual(dispatch(e, Memory(), now, 3650)["statusCode"], expected)
        with (
            patch.dict("os.environ", {"DEMO_END": "100", "AWS_REGION": "us-east-1"}),
            patch("time.time", return_value=101),
        ):
            self.assertEqual(
                handler(dict(e, body='{"closeWindow":"byfriday-r5"}'), None)[
                    "statusCode"
                ],
                410,
            )
            with patch.dict("sys.modules", boto3=Mock()) as mock:
                self.assertTrue(
                    handler(dict(closeWindow="byfriday-r5"), None)["closed"]
                )
                mock[
                    "boto3"
                ].client.return_value.delete_function_url_config.assert_called_once_with(
                    FunctionName="byfriday-r5"
                )
