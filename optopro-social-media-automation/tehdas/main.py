#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tehdas: deterministic ingestion service for the Schedule sheet.

Receives an already-approved content package over HTTP and writes it
unchanged into the Schedule sheet. Contains no generative model calls --
ChatGPT is the sole content writer; this service only validates and
transfers text supplied to it.
"""

import datetime as dt

import functions_framework
import google.auth
from googleapiclient.discovery import build

SPREADSHEET_ID = "1YSgzMouXKiRU5uk2c64XaKlhmFDpdXYF3TZa6l_-tp0"
VALILEHDEN_NIMI = "Schedule"

COLUMNS = [
    "publish_date", "publish_time", "channel", "title",
    "post_text", "fb_text", "ig_text", "hashtags", "status", "notes",
]
REQUIRED_FIELDS = ["publish_date", "publish_time", "title", "post_text"]
OPTIONAL_STRING_FIELDS = ["channel", "fb_text", "ig_text", "hashtags", "notes"]

# A row in any of these statuses blocks a new duplicate from being appended,
# not only rows already fully SENT.
STATUSES_BLOCKING_DUPLICATE = {"READY", "PROCESSING", "SENT", "REVIEW", "ERROR"}

DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%d.%m.%Y"]
TIME_FORMAT = "%H:%M"


class ValidationError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def _parse_date(value):
    if not isinstance(value, str):
        return None
    for fmt in DATE_FORMATS:
        try:
            return dt.datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _is_valid_time(value):
    if not isinstance(value, str):
        return False
    try:
        dt.datetime.strptime(value.strip(), TIME_FORMAT)
        return True
    except ValueError:
        return False


def validate_payload(payload):
    """Validates the incoming payload without altering any text content.

    Returns a dict keyed by COLUMNS (minus 'status', which is set
    internally). Raises ValidationError on any problem.
    """
    if not isinstance(payload, dict):
        raise ValidationError("Payload must be a JSON object.")

    for field in REQUIRED_FIELDS:
        value = payload.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(f"Missing or empty required field: {field}")

    if _parse_date(payload["publish_date"]) is None:
        raise ValidationError(
            "publish_date must be in YYYY-MM-DD, MM/DD/YYYY or DD.MM.YYYY format."
        )

    if not _is_valid_time(payload["publish_time"]):
        raise ValidationError("publish_time must be in HH:MM format.")

    row = {
        "publish_date": payload["publish_date"],
        "publish_time": payload["publish_time"],
        "title": payload["title"],
        "post_text": payload["post_text"],
    }

    for field in OPTIONAL_STRING_FIELDS:
        value = payload.get(field, "")
        if value is None:
            value = ""
        if not isinstance(value, str):
            raise ValidationError(f"Field {field} must be a string.")
        row[field] = value

    # status is never taken from the caller; it is always set internally.
    return row


def duplicate_key(row):
    parsed_date = _parse_date(row["publish_date"])
    return (parsed_date.isoformat(), row["publish_time"].strip(), row["title"].strip())


def read_existing_rows(sheets):
    """Returns a list of (sheet_row_number, row_values) for all data rows."""
    result = sheets.values().get(
        spreadsheetId=SPREADSHEET_ID, range=f"{VALILEHDEN_NIMI}!A1:J200"
    ).execute()
    values = result.get("values", [])
    return [(i, row) for i, row in enumerate(values[1:], start=2)]


def find_duplicate(existing_rows, key):
    for row_number, values in existing_rows:
        if len(values) < 9:
            continue
        existing_status = values[8].strip()
        if existing_status not in STATUSES_BLOCKING_DUPLICATE:
            continue
        existing_date = _parse_date(values[0])
        if existing_date is None:
            continue
        existing_key = (existing_date.isoformat(), values[1].strip(), values[3].strip())
        if existing_key == key:
            return row_number
    return None


def append_row(sheets, row):
    ordered = [row[col] if col != "status" else "READY" for col in COLUMNS]
    sheets.values().append(
        spreadsheetId=SPREADSHEET_ID,
        range=f"{VALILEHDEN_NIMI}!A:J",
        valueInputOption="USER_ENTERED",
        insertDataOption="INSERT_ROWS",
        body={"values": [ordered]},
    ).execute()
    return ordered


def ingest(payload, sheets):
    """Core, testable ingestion logic. Returns (http_status, response_dict)."""
    try:
        row = validate_payload(payload)
    except ValidationError as e:
        return 400, {"error": e.message}

    key = duplicate_key(row)
    existing_rows = read_existing_rows(sheets)
    duplicate_row_number = find_duplicate(existing_rows, key)
    if duplicate_row_number is not None:
        return 409, {
            "error": "Duplicate publication for this publish_date + publish_time + title.",
            "existing_row": duplicate_row_number,
        }

    ordered_row = append_row(sheets, row)
    return 200, {"status": "READY", "row": dict(zip(COLUMNS, ordered_row))}


@functions_framework.http
def main_tehdas(request):
    """Cloud Run entry point. Ingests one already-approved content package."""
    payload = request.get_json(silent=True)
    if payload is None:
        return {"error": "Request body must be valid JSON."}, 400

    creds, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    sheets = build("sheets", "v4", credentials=creds).spreadsheets()

    status_code, body = ingest(payload, sheets)
    return body, status_code
