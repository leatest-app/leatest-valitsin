#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for Tehdas. All Sheets access is mocked; nothing real is contacted."""

import ast
import pathlib

import pytest

import main

HEADER = main.COLUMNS


class FakeSheets:
    """Minimal stand-in for spreadsheets().values() used by main.py."""

    def __init__(self, existing_rows=None):
        self.rows = existing_rows or []  # list of 10-element row lists
        self.appended = []
        self._op = None

    def values(self):
        return self

    def get(self, spreadsheetId, range):
        self._op = ("get",)
        return self

    def append(self, spreadsheetId, range, valueInputOption, insertDataOption, body):
        self._op = ("append", body["values"][0])
        return self

    def execute(self):
        if self._op[0] == "get":
            return {"values": [HEADER] + self.rows}
        if self._op[0] == "append":
            row = self._op[1]
            self.rows.append(row)
            self.appended.append(row)
            return {}
        raise AssertionError("unexpected operation")


def valid_payload(**overrides):
    payload = {
        "publish_date": "2026-07-21",
        "publish_time": "09:00",
        "channel": "LinkedIn",
        "title": "Julkaisun otsikko",
        "post_text": "Hyväksytty LinkedIn-teksti",
        "fb_text": "Hyväksytty Facebook-teksti",
        "ig_text": "Hyväksytty Instagram-teksti",
        "hashtags": "#optometria #näkeminen",
        "notes": "ChatGPT approved",
    }
    payload.update(overrides)
    return payload


# 1. Valid payload -> one unchanged READY row.
def test_valid_payload_creates_one_ready_row():
    sheets = FakeSheets()
    status, body = main.ingest(valid_payload(), sheets)

    assert status == 200
    assert len(sheets.appended) == 1
    row = dict(zip(HEADER, sheets.appended[0]))
    assert row["status"] == "READY"
    assert row["title"] == "Julkaisun otsikko"
    assert row["post_text"] == "Hyväksytty LinkedIn-teksti"
    assert row["fb_text"] == "Hyväksytty Facebook-teksti"
    assert row["ig_text"] == "Hyväksytty Instagram-teksti"
    assert row["hashtags"] == "#optometria #näkeminen"
    assert body["row"]["status"] == "READY"


# 2. Missing title -> HTTP 400, no append.
def test_missing_title_rejected():
    sheets = FakeSheets()
    payload = valid_payload()
    del payload["title"]

    status, body = main.ingest(payload, sheets)

    assert status == 400
    assert sheets.appended == []
    assert "title" in body["error"]


# 3. Missing post_text -> HTTP 400, no append.
def test_missing_post_text_rejected():
    sheets = FakeSheets()
    payload = valid_payload(post_text="")

    status, body = main.ingest(payload, sheets)

    assert status == 400
    assert sheets.appended == []
    assert "post_text" in body["error"]


# 4. Empty FB and IG -> accepted.
def test_empty_fb_and_ig_accepted():
    sheets = FakeSheets()
    payload = valid_payload(fb_text="", ig_text="")

    status, body = main.ingest(payload, sheets)

    assert status == 200
    assert len(sheets.appended) == 1
    row = dict(zip(HEADER, sheets.appended[0]))
    assert row["fb_text"] == ""
    assert row["ig_text"] == ""


# 5. Duplicate key -> HTTP 409, no append.
def test_duplicate_key_rejected():
    existing_row = [
        "07/21/2026", "09:00", "LinkedIn", "Julkaisun otsikko",
        "Eri teksti", "", "", "", "READY", "",
    ]
    sheets = FakeSheets(existing_rows=[existing_row])

    status, body = main.ingest(valid_payload(), sheets)

    assert status == 409
    assert sheets.appended == []
    assert body["existing_row"] == 2


def test_duplicate_key_blocked_regardless_of_existing_status():
    for blocking_status in ["READY", "PROCESSING", "SENT", "REVIEW", "ERROR"]:
        existing_row = [
            "07/21/2026", "09:00", "LinkedIn", "Julkaisun otsikko",
            "Eri teksti", "", "", "", blocking_status, "",
        ]
        sheets = FakeSheets(existing_rows=[existing_row])

        status, _ = main.ingest(valid_payload(), sheets)

        assert status == 409, f"expected 409 to be blocked by status={blocking_status}"


# 6. Gemini imports and model calls absent.
def test_no_gemini_usage_in_source():
    source = pathlib.Path(__file__).with_name("main.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert "genai" not in alias.name, f"unexpected import: {alias.name}"
        if isinstance(node, ast.ImportFrom):
            assert not (node.module and "genai" in node.module), f"unexpected import from: {node.module}"

    assert "generate_content" not in source
    assert "google.genai" not in source


# 7. Payload text preserved byte-for-byte where encoding permits.
def test_text_preserved_exactly():
    tricky_text = "Rivitesti ei ole \"huikea\", vaan kliinisesti täsmällinen.\nToinen rivi.  Kaksoisvälilyönti."
    sheets = FakeSheets()
    payload = valid_payload(post_text=tricky_text, fb_text=tricky_text, ig_text=tricky_text)

    status, _ = main.ingest(payload, sheets)

    assert status == 200
    row = dict(zip(HEADER, sheets.appended[0]))
    assert row["post_text"] == tricky_text
    assert row["fb_text"] == tricky_text
    assert row["ig_text"] == tricky_text


# 8. Externally supplied status cannot override READY.
def test_external_status_cannot_override_ready():
    sheets = FakeSheets()
    payload = valid_payload(status="SENT")

    status, body = main.ingest(payload, sheets)

    assert status == 200
    row = dict(zip(HEADER, sheets.appended[0]))
    assert row["status"] == "READY"
