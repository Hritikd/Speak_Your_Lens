import json
import unittest
from unittest.mock import patch

from companion import HOST, UNTIL, Bridge, safe_packet


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.base = dict(session="1" * 32, version="2" * 20)
        self.packet = dict(self.base, op="turn", voice=True, codes=[6, 8])

    def test_reject_raw(self):
        for params in [
            dict(text="hello"),
            dict(audio="no"),
            dict(codes=["text"]),
            dict(codes=[999]),
            dict(version="Pune"),
            dict(url="elsewhere"),
        ]:
            self.assertRaises(ValueError, safe_packet, dict(self.packet, **params))

    @patch("companion.HTTPSConnection")
    def test_outbound(self, https):
        b = Bridge()
        b.sessions[self.base["session"]] = self.base["version"]
        reply = https.return_value.getresponse.return_value
        reply.status = 200
        reply.read.return_value = json.dumps(self.base).encode()
        with patch("time.time", return_value=UNTIL - 1):
            b.execute(self.packet)
        https.assert_called_once_with(HOST, timeout=19)
        sent = https.return_value.request.call_args.args
        self.assertEqual(sent[:2], ("POST", "/api"))
        self.assertEqual(json.loads(sent[2]), self.packet)
        with patch("time.time", return_value=UNTIL + 1):
            from studio import Changed

            self.assertRaises(Changed, b.execute, self.packet)
        self.assertEqual(https.return_value.request.call_count, 1)
