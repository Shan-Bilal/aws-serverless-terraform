"""Unit tests for the notes Lambda handler using a fake DynamoDB table.

No AWS credentials or network needed: boto3 is stubbed before import.
Run: python -m pytest tests/ -q   (or: python -m unittest discover tests)
"""

import json
import os
import sys
import types
import unittest

os.environ.setdefault("TABLE_NAME", "notes-test")
os.environ.setdefault("BUCKET_NAME", "notes-test-bucket")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


class FakeTable:
    def __init__(self):
        self.items = {}

    def put_item(self, Item):
        self.items[Item["id"]] = Item

    def scan(self, Limit=100):
        return {"Items": list(self.items.values())[:Limit]}

    def get_item(self, Key):
        item = self.items.get(Key["id"])
        return {"Item": item} if item else {}

    def delete_item(self, Key, ConditionExpression=None):
        if Key["id"] not in self.items:
            from botocore.exceptions import ClientError

            raise ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException"}},
                "DeleteItem",
            )
        del self.items[Key["id"]]


fake_table = FakeTable()
fake_boto3 = types.ModuleType("boto3")
fake_boto3.resource = lambda service: types.SimpleNamespace(
    Table=lambda name: fake_table
)
sys.modules["boto3"] = fake_boto3

# Stub botocore too, so tests run without boto3 installed. In CI the real
# botocore is present and this stub is simply not needed, but keeping the
# same exception class for handler and tests makes behaviour identical.
try:
    import botocore.exceptions  # noqa: F401
except ImportError:
    fake_botocore = types.ModuleType("botocore")
    fake_exceptions = types.ModuleType("botocore.exceptions")

    class ClientError(Exception):
        def __init__(self, error_response, operation_name):
            super().__init__(str(error_response))
            self.response = error_response

    fake_exceptions.ClientError = ClientError
    fake_botocore.exceptions = fake_exceptions
    sys.modules["botocore"] = fake_botocore
    sys.modules["botocore.exceptions"] = fake_exceptions

import handler  # noqa: E402


def event(route, body=None, note_id=None):
    return {
        "routeKey": route,
        "body": json.dumps(body) if body is not None else None,
        "pathParameters": {"id": note_id} if note_id else {},
    }


class NotesApiTest(unittest.TestCase):
    def setUp(self):
        fake_table.items.clear()

    def test_create_and_get(self):
        created = handler.lambda_handler(
            event("POST /notes", {"title": "First", "body": "hello"})
        )
        self.assertEqual(created["statusCode"], 201)
        note = json.loads(created["body"])
        fetched = handler.lambda_handler(event("GET /notes/{id}", note_id=note["id"]))
        self.assertEqual(fetched["statusCode"], 200)
        self.assertEqual(json.loads(fetched["body"])["title"], "First")

    def test_create_requires_title(self):
        result = handler.lambda_handler(event("POST /notes", {"body": "x"}))
        self.assertEqual(result["statusCode"], 400)

    def test_create_rejects_invalid_json(self):
        result = handler.lambda_handler(
            {"routeKey": "POST /notes", "body": "not-json", "pathParameters": {}}
        )
        self.assertEqual(result["statusCode"], 400)

    def test_list_notes(self):
        handler.lambda_handler(event("POST /notes", {"title": "A"}))
        handler.lambda_handler(event("POST /notes", {"title": "B"}))
        result = handler.lambda_handler(event("GET /notes"))
        self.assertEqual(result["statusCode"], 200)
        self.assertEqual(len(json.loads(result["body"])["notes"]), 2)

    def test_get_missing_returns_404(self):
        result = handler.lambda_handler(event("GET /notes/{id}", note_id="missing"))
        self.assertEqual(result["statusCode"], 404)

    def test_delete_note(self):
        created = handler.lambda_handler(event("POST /notes", {"title": "Bye"}))
        note_id = json.loads(created["body"])["id"]
        deleted = handler.lambda_handler(
            event("DELETE /notes/{id}", note_id=note_id)
        )
        self.assertEqual(deleted["statusCode"], 200)
        again = handler.lambda_handler(
            event("DELETE /notes/{id}", note_id=note_id)
        )
        self.assertEqual(again["statusCode"], 404)

    def test_unknown_route_404(self):
        result = handler.lambda_handler(event("PATCH /notes"))
        self.assertEqual(result["statusCode"], 404)


if __name__ == "__main__":
    unittest.main()
