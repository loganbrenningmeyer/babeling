import json
import unittest

from api.errors import error_response, safe_error


class ErrorResponseTests(unittest.TestCase):
    def test_correlate_without_logging_private_input(self):
        failure = ValueError("private text with a token")
        with self.assertLogs("api.errors") as logs:
            response = error_response("import", failure, 502)
            streamed = safe_error("annotation", failure)
        body = json.loads(response.body)
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.headers["x-request-id"], body["requestId"])
        self.assertNotEqual(streamed["requestId"], body["requestId"])
        self.assertIn(body["requestId"], logs.output[0])
        self.assertIn(streamed["requestId"], logs.output[1])
        self.assertNotIn("private text", str([logs.output, body, streamed]))
