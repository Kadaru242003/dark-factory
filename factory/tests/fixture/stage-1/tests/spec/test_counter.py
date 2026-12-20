import json
import os
import unittest
import urllib.request

BASE = os.environ.get("BASE_URL", "http://localhost:8080")


def call(method, path):
    req = urllib.request.Request(BASE + path, method=method, data=b"" if method == "POST" else None)
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.status, json.loads(r.read())


class Req1Health(unittest.TestCase):
    def test_req_1_health_answers_ok(self):
        status, body = call("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")


class Req2Increment(unittest.TestCase):
    def test_req_2_increment_adds_one(self):
        _, before = call("GET", "/count")
        _, after = call("POST", "/count/increment")
        self.assertEqual(after["value"], before["value"] + 1)


if __name__ == "__main__":
    unittest.main()
