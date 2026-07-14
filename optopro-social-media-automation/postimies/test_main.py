#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for Postimies. All Sheets and SMTP access is mocked; nothing real
is contacted, no real email is sent."""

import datetime

import pytest

import main


class FakeSheets:
    """Minimal stand-in for spreadsheets().values() used by main.py.

    fail_on: optional dict mapping (row_number, status) -> True to make
    that particular status update raise, so failure-path behaviour can be
    exercised deterministically.
    """

    def __init__(self, rows, fail_on=None):
        self.rows = rows  # list of 10-element row lists, index 0 == sheet row 2
        self.fail_on = fail_on or {}
        self.update_calls = []
        self._op = None

    def values(self):
        return self

    def get(self, spreadsheetId, range):
        self._op = ("get",)
        return self

    def update(self, spreadsheetId, range, valueInputOption, body):
        sheet_ref = range.split("!")[1]
        col_letter, row_number = sheet_ref[0], int(sheet_ref[1:])
        value = body["values"][0][0]
        self._op = ("update", row_number, col_letter, value)
        return self

    def execute(self):
        if self._op[0] == "get":
            return {"values": [HEADER] + self.rows}
        if self._op[0] == "update":
            _, row_number, col_letter, value = self._op
            self.update_calls.append((row_number, value))
            if self.fail_on.get((row_number, value)):
                raise RuntimeError("Simulated Sheets update failure")
            if col_letter == "I":
                self.rows[row_number - 2][8] = value
            return {}
        raise AssertionError("unexpected operation")


HEADER = [
    "publish_date", "publish_time", "channel", "title",
    "post_text", "fb_text", "ig_text", "hashtags", "status", "notes",
]

TODAY = datetime.date(2026, 7, 21)


def ready_row(title="Otsikko", li="LI-teksti", fb="FB-teksti", ig="IG-teksti"):
    return ["07/21/2026", "09:00", "LinkedIn", title, li, fb, ig, "#tag", "READY", "Kuva"]


class FakeSender:
    """Records calls; raises if configured to simulate SMTP failure."""

    def __init__(self, fail=False):
        self.fail = fail
        self.sent = []

    def __call__(self, msg, gmail_pass):
        if self.fail:
            raise RuntimeError("Simulated SMTP failure")
        self.sent.append(msg)


# 1. READY row -> PROCESSING -> one email -> SENT.
def test_ready_row_is_sent_and_marked_sent():
    sheets = FakeSheets(rows=[ready_row()])
    sender = FakeSender()

    results = main.process_today(sheets, "sheet-id", "pw", today=TODAY, send_fn=sender)

    assert results == [{"row": 2, "outcome": "sent"}]
    assert len(sender.sent) == 1
    assert sheets.rows[0][8] == "SENT"
    assert sheets.update_calls == [(2, "PROCESSING"), (2, "SENT")]


# 2. SMTP failure -> ERROR, no SENT.
def test_smtp_failure_marks_error():
    sheets = FakeSheets(rows=[ready_row()])
    sender = FakeSender(fail=True)

    results = main.process_today(sheets, "sheet-id", "pw", today=TODAY, send_fn=sender)

    assert results == [{"row": 2, "outcome": "smtp_failed"}]
    assert sheets.rows[0][8] == "ERROR"
    assert sender.sent == []


# 3. PROCESSING row -> ignored.
def test_processing_row_ignored():
    row = ready_row()
    row[8] = "PROCESSING"
    sheets = FakeSheets(rows=[row])
    sender = FakeSender()

    results = main.process_today(sheets, "sheet-id", "pw", today=TODAY, send_fn=sender)

    assert results == []
    assert sender.sent == []
    assert sheets.rows[0][8] == "PROCESSING"


# 4. ERROR row -> ignored.
def test_error_row_ignored():
    row = ready_row()
    row[8] = "ERROR"
    sheets = FakeSheets(rows=[row])
    sender = FakeSender()

    results = main.process_today(sheets, "sheet-id", "pw", today=TODAY, send_fn=sender)

    assert results == []
    assert sender.sent == []


# 5. SENT row -> ignored.
def test_sent_row_ignored():
    row = ready_row()
    row[8] = "SENT"
    sheets = FakeSheets(rows=[row])
    sender = FakeSender()

    results = main.process_today(sheets, "sheet-id", "pw", today=TODAY, send_fn=sender)

    assert results == []
    assert sender.sent == []


# 6. Empty FB/IG -> one email with only populated sections.
def test_empty_channels_omit_sections_but_still_send_one_email():
    sheets = FakeSheets(rows=[ready_row(fb="", ig="")])
    sender = FakeSender()

    results = main.process_today(sheets, "sheet-id", "pw", today=TODAY, send_fn=sender)

    assert results == [{"row": 2, "outcome": "sent"}]
    assert len(sender.sent) == 1
    html_part = sender.sent[0].get_body(preferencelist=("html",)).get_content()
    assert "LinkedIn</h3>" in html_part
    assert "Facebook</h3>" not in html_part
    assert "Instagram</h3>" not in html_part


# 7. PROCESSING update failure -> no SMTP call.
def test_claim_failure_prevents_smtp_call():
    sheets = FakeSheets(rows=[ready_row()], fail_on={(2, "PROCESSING"): True})
    sender = FakeSender()

    results = main.process_today(sheets, "sheet-id", "pw", today=TODAY, send_fn=sender)

    assert results == [{"row": 2, "outcome": "claim_failed"}]
    assert sender.sent == []
    assert sheets.rows[0][8] == "READY"


# 8. SMTP success plus SENT update failure -> remains PROCESSING, logs DELIVERY_UNCERTAIN.
def test_sent_update_failure_leaves_row_processing(caplog):
    sheets = FakeSheets(rows=[ready_row()], fail_on={(2, "SENT"): True})
    sender = FakeSender()

    with caplog.at_level("ERROR"):
        results = main.process_today(sheets, "sheet-id", "pw", today=TODAY, send_fn=sender)

    assert results == [{"row": 2, "outcome": "delivery_uncertain"}]
    assert len(sender.sent) == 1  # the email really was sent
    assert sheets.rows[0][8] == "PROCESSING"  # never advanced to SENT
    assert any("DELIVERY_UNCERTAIN" in record.message for record in caplog.records)


# 9. Two READY rows -> one email per row.
def test_two_ready_rows_send_two_emails():
    sheets = FakeSheets(rows=[ready_row(title="Julkaisu 1"), ready_row(title="Julkaisu 2")])
    sender = FakeSender()

    results = main.process_today(sheets, "sheet-id", "pw", today=TODAY, send_fn=sender)

    assert [r["outcome"] for r in results] == ["sent", "sent"]
    assert len(sender.sent) == 2
    assert sheets.rows[0][8] == "SENT"
    assert sheets.rows[1][8] == "SENT"


# 10. Simulated overlapping invocation -> the same row is not sent twice
# under the documented single-instance configuration and PROCESSING
# protocol: once a row has been claimed (or sent) by the first call, a
# second call against the same sheet state must not send it again.
def test_second_invocation_does_not_resend_claimed_row():
    sheets = FakeSheets(rows=[ready_row()])
    sender = FakeSender()

    first = main.process_today(sheets, "sheet-id", "pw", today=TODAY, send_fn=sender)
    second = main.process_today(sheets, "sheet-id", "pw", today=TODAY, send_fn=sender)

    assert first == [{"row": 2, "outcome": "sent"}]
    assert second == []
    assert len(sender.sent) == 1
