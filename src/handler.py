"""Notes CRUD API Lambda handler.

Routes (API Gateway HTTP API, payload format 2.0):
  GET    /notes          list notes
  POST   /notes          create a note   {"title": "...", "body": "..."}
  GET    /notes/{id}     get one note
  DELETE /notes/{id}     delete a note

Storage: DynamoDB (table name from TABLE_NAME env var).
Attachments bucket name is exposed via BUCKET_NAME for future presigned-upload
support; the handler does not write to S3 yet.
"""

import json
import os
import uuid
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

TABLE_NAME = os.environ.get("TABLE_NAME", "notes")
BUCKET_NAME = os.environ.get("BUCKET_NAME", "")

_dynamodb = boto3.resource("dynamodb")
_table = _dynamodb.Table(TABLE_NAME)


def _response(status, payload):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(payload),
    }


def _parse_body(event):
    raw = event.get("body") or "{}"
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def create_note(event):
    data = _parse_body(event)
    if data is None:
        return _response(400, {"error": "invalid JSON body"})
    title = str(data.get("title", "")).strip()
    if not title:
        return _response(400, {"error": "title is required"})
    note = {
        "id": str(uuid.uuid4()),
        "title": title[:200],
        "body": str(data.get("body", ""))[:5000],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _table.put_item(Item=note)
    return _response(201, note)


def list_notes():
    items = _table.scan(Limit=100).get("Items", [])
    items.sort(key=lambda n: n.get("created_at", ""), reverse=True)
    return _response(200, {"notes": items})


def get_note(note_id):
    item = _table.get_item(Key={"id": note_id}).get("Item")
    if not item:
        return _response(404, {"error": "note not found"})
    return _response(200, item)


def delete_note(note_id):
    try:
        _table.delete_item(
            Key={"id": note_id},
            ConditionExpression="attribute_exists(id)",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return _response(404, {"error": "note not found"})
        raise
    return _response(200, {"deleted": note_id})


def lambda_handler(event, context=None):
    route = event.get("routeKey", "")
    note_id = (event.get("pathParameters") or {}).get("id", "")
    try:
        if route == "POST /notes":
            return create_note(event)
        if route == "GET /notes":
            return list_notes()
        if route == "GET /notes/{id}":
            return get_note(note_id)
        if route == "DELETE /notes/{id}":
            return delete_note(note_id)
        return _response(404, {"error": "route not found"})
    except ClientError:
        return _response(502, {"error": "storage error"})
