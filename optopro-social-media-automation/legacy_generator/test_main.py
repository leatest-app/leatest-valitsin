#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the OpenAI-based writer. All OpenAI and Sheets access is
mocked; nothing real is contacted, no real API key is required, no real
spreadsheet is touched."""

import ast
import datetime as dt
import json
import pathlib
from unittest.mock import patch

import pytest

import main


VALID_PUBLICATION = {
    "topic": "Kontrastinherkkyyden merkitys lasten näönseulonnassa",
    "linkedin_text": "LinkedIn-teksti kliinisestä havainnosta.",
    "facebook_text": "Facebook-teksti samasta aiheesta.",
    "instagram_text": "Instagram-teksti tiiviisti.",
    "hashtags": "#optometria #näkeminen #kliininendiagnostiikka",
}


class FakeResponse:
    def __init__(self, output_text=None, status="completed", incomplete_details=None):
        self.output_text = output_text
        self.status = status
        self.incomplete_details = incomplete_details


class FakeResponses:
    def __init__(self, response=None, exception=None):
        self.response = response
        self.exception = exception
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.exception:
            raise self.exception
        return self.response


class FakeOpenAIClient:
    def __init__(self, response=None, exception=None):
        self.responses = FakeResponses(response=response, exception=exception)


class FakeSheets:
    def __init__(self, append_response=None):
        """append_response: override the raw API response for every append
        call, to simulate a malformed/unconfirmed Sheets write. Defaults to
        a realistic success response (1 row, full width, correct worksheet)."""
        self.appended = []
        self._op = None
        self.append_response = append_response

    def values(self):
        return self

    def append(self, spreadsheetId, range, valueInputOption, insertDataOption, body):
        self._op = ("append", body["values"][0])
        return self

    def execute(self):
        op, row = self._op
        assert op == "append"
        self.appended.append(row)
        if self.append_response is not None:
            return self.append_response
        return {
            "updates": {
                "updatedRange": f"Schedule!A{len(self.appended) + 1}:J{len(self.appended) + 1}",
                "updatedRows": 1,
                "updatedColumns": len(row),
            }
        }


class SequenceResponses:
    """A responses.create() stand-in that returns/raises a different
    outcome on each successive call, to test retry behaviour."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class SequenceOpenAIClient:
    def __init__(self, outcomes):
        self.responses = SequenceResponses(outcomes)


def valid_response():
    return FakeResponse(output_text=json.dumps(VALID_PUBLICATION), status="completed")


TARGET_DATE = dt.date(2026, 7, 21)


# 1 & 3. Correct model is passed; valid structured output is accepted.
def test_generate_publication_passes_model_and_accepts_valid_output():
    client = FakeOpenAIClient(response=valid_response())

    result = main.generate_publication(client, "gpt-5.6", "system prompt text")

    assert result == VALID_PUBLICATION
    assert client.responses.calls[0]["model"] == "gpt-5.6"
    assert client.responses.calls[0]["instructions"] == "system prompt text"
    assert client.responses.calls[0]["text"]["format"]["type"] == "json_schema"
    assert client.responses.calls[0]["text"]["format"]["strict"] is True


# 2. System prompt is loaded from the expected file.
def test_load_system_prompt_reads_given_path(tmp_path):
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("hello prompt", encoding="utf-8")

    assert main.load_system_prompt(prompt_file) == "hello prompt"


def test_default_prompt_path_exists_and_is_nonempty():
    assert main.PROMPT_PATH.exists()
    assert main.load_system_prompt().strip() != ""


# 4, 5, 6, 7. Field mapping, ten-column row, quality filter, exactly one append.
def test_generate_and_append_maps_fields_and_appends_once():
    client = FakeOpenAIClient(response=valid_response())
    sheets = FakeSheets()

    outcome = main.generate_and_append(client, sheets, "gpt-5.6", "prompt", TARGET_DATE)

    assert len(sheets.appended) == 1
    row = sheets.appended[0]
    assert len(row) == 10
    assert row[0] == "07/21/2026"
    assert row[1] == "09:00"
    assert row[2] == "LinkedIn"
    assert row[3] == VALID_PUBLICATION["topic"]
    assert row[4] == VALID_PUBLICATION["linkedin_text"]
    assert row[5] == VALID_PUBLICATION["facebook_text"]
    assert row[6] == VALID_PUBLICATION["instagram_text"]
    assert row[7] == VALID_PUBLICATION["hashtags"]
    assert row[8] == "READY"
    assert outcome["status"] == "READY"


def test_quality_filter_still_produces_review_status():
    bad_publication = dict(VALID_PUBLICATION, linkedin_text="Tämä on huikea uutinen!")
    client = FakeOpenAIClient(response=FakeResponse(output_text=json.dumps(bad_publication)))
    sheets = FakeSheets()

    outcome = main.generate_and_append(client, sheets, "gpt-5.6", "prompt", TARGET_DATE)

    assert outcome["status"] == "REVIEW"
    assert sheets.appended[0][8] == "REVIEW"


# 8, 9, 10. Missing / empty / unexpected-property fields are all rejected.
@pytest.mark.parametrize(
    "broken_publication",
    [
        {k: v for k, v in VALID_PUBLICATION.items() if k != "hashtags"},  # missing field
        dict(VALID_PUBLICATION, topic="   "),  # whitespace-only field
        dict(VALID_PUBLICATION, extra_field="not allowed"),  # unexpected property
    ],
)
def test_invalid_field_shapes_prevent_append(broken_publication):
    client = FakeOpenAIClient(response=FakeResponse(output_text=json.dumps(broken_publication)))
    sheets = FakeSheets()

    with pytest.raises(main.GenerationFailure):
        main.generate_and_append(client, sheets, "gpt-5.6", "prompt", TARGET_DATE)

    assert sheets.appended == []


# 11. Malformed JSON prevents append.
def test_malformed_json_prevents_append():
    client = FakeOpenAIClient(response=FakeResponse(output_text="{not valid json"))
    sheets = FakeSheets()

    with pytest.raises(main.GenerationFailure):
        main.generate_and_append(client, sheets, "gpt-5.6", "prompt", TARGET_DATE)

    assert sheets.appended == []


# 12 & 13. API exception (including timeouts) prevents append.
def test_api_exception_prevents_append():
    client = FakeOpenAIClient(exception=TimeoutError("request timed out"))
    sheets = FakeSheets()

    with pytest.raises(main.GenerationFailure):
        main.generate_and_append(client, sheets, "gpt-5.6", "prompt", TARGET_DATE)

    assert sheets.appended == []


# 14. Refusal (empty output_text) prevents append.
def test_refusal_or_empty_output_prevents_append():
    client = FakeOpenAIClient(response=FakeResponse(output_text="", status="completed"))
    sheets = FakeSheets()

    with pytest.raises(main.GenerationFailure):
        main.generate_and_append(client, sheets, "gpt-5.6", "prompt", TARGET_DATE)

    assert sheets.appended == []


# 15. Incomplete response prevents append.
def test_incomplete_response_prevents_append():
    client = FakeOpenAIClient(
        response=FakeResponse(output_text=None, status="incomplete", incomplete_details={"reason": "max_output_tokens"})
    )
    sheets = FakeSheets()

    with pytest.raises(main.GenerationFailure):
        main.generate_and_append(client, sheets, "gpt-5.6", "prompt", TARGET_DATE)

    assert sheets.appended == []


# 16. Missing OPENAI_API_KEY fails safely (no client/sheets contact at all).
def test_missing_api_key_fails_safely(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with patch("main.google.auth.default") as mock_auth, patch("main.build") as mock_build, patch("main.OpenAI") as mock_openai:
        message, status = main.main_tehdas(request=None)

    assert status == 500
    assert "OPENAI_API_KEY" in message
    mock_auth.assert_not_called()
    mock_build.assert_not_called()
    mock_openai.assert_not_called()


# 17. Unreadable/missing prompt file fails safely, before any client is touched.
def test_unreadable_prompt_file_fails_safely(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(main, "PROMPT_PATH", tmp_path / "does_not_exist.txt")

    with patch("main.google.auth.default") as mock_auth, patch("main.build") as mock_build, patch("main.OpenAI") as mock_openai:
        message, status = main.main_tehdas(request=None)

    assert status == 500
    mock_auth.assert_not_called()
    mock_build.assert_not_called()
    mock_openai.assert_not_called()


# 18. OPENAI_MODEL overrides the default model.
def test_openai_model_env_var_overrides_default(monkeypatch, tmp_path):
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("prompt", encoding="utf-8")
    monkeypatch.setattr(main, "PROMPT_PATH", prompt_file)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.6-preview")
    monkeypatch.setattr(main, "laske_seuraavat_paivat", lambda: [TARGET_DATE])

    fake_client = FakeOpenAIClient(response=valid_response())
    fake_sheets = FakeSheets()

    with patch("main.google.auth.default", return_value=("creds", "project")), \
         patch("main.build") as mock_build, \
         patch("main.OpenAI", return_value=fake_client):
        mock_build.return_value.spreadsheets.return_value = fake_sheets
        message, status = main.main_tehdas(request=None)

    assert status == 200
    assert fake_client.responses.calls[0]["model"] == "gpt-5.6-preview"


def test_default_model_constant_is_gpt_5_6():
    assert main.DEFAULT_OPENAI_MODEL == "gpt-5.6"


# 19. No Gemini client is initialized or called anywhere in this file.
def test_no_gemini_usage_in_source():
    source = pathlib.Path(__file__).with_name("main.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.module != "google.genai" and node.module != "google"
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert "genai" not in alias.name

    assert "genai" not in source
    assert "generate_content" not in source
    assert "TIMO_STRATEGY" not in source
    assert "extract_section" not in source


# 20. Date calculation and ten-column contract unchanged.
def test_laske_seuraavat_paivat_unchanged_next_tuesday_thursday(monkeypatch):
    class FixedDate(dt.date):
        @classmethod
        def today(cls):
            return dt.date(2026, 7, 13)  # a Monday

    monkeypatch.setattr(main.dt, "date", FixedDate)

    result = main.laske_seuraavat_paivat()

    assert result == [dt.date(2026, 7, 21), dt.date(2026, 7, 23)]


def test_build_schedule_row_has_exactly_ten_values():
    row = main.build_schedule_row(TARGET_DATE, VALID_PUBLICATION, "READY", "note")
    assert len(row) == 10


# --- Production hardening: Sheets append-response validation ---

@pytest.mark.parametrize(
    "bad_response",
    [
        {"updates": {"updatedRange": "Schedule!A2:J2", "updatedRows": 0, "updatedColumns": 10}},
        {"updates": {"updatedRange": "Schedule!A2:J2", "updatedRows": 2, "updatedColumns": 10}},
        {"updates": {"updatedRange": "Schedule!A2:J2", "updatedRows": 1, "updatedColumns": 9}},
        {"updates": {"updatedRange": "Drafts!A2:J2", "updatedRows": 1, "updatedColumns": 10}},
        {},  # no "updates" key at all
    ],
)
def test_append_row_raises_on_unconfirmed_sheets_response(bad_response):
    sheets = FakeSheets(append_response=bad_response)

    with pytest.raises(main.GenerationFailure):
        main.append_row(sheets, ["x"] * 10)


def test_append_row_accepts_confirmed_response():
    sheets = FakeSheets()
    updates = main.append_row(sheets, ["x"] * 10)
    assert updates["updatedRows"] == 1
    assert updates["updatedColumns"] == 10
    assert "Schedule" in updates["updatedRange"]


def test_unconfirmed_sheets_response_prevents_generate_and_append_success():
    bad_response = {"updates": {"updatedRange": "Schedule!A2:J2", "updatedRows": 0, "updatedColumns": 10}}
    client = FakeOpenAIClient(response=valid_response())
    sheets = FakeSheets(append_response=bad_response)

    with pytest.raises(main.GenerationFailure):
        main.generate_and_append(client, sheets, "gpt-5.6", "prompt", TARGET_DATE)


# --- Production hardening: retry-once behaviour in main_tehdas ---

def _setup_main_tehdas_env(monkeypatch, tmp_path, dates):
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("prompt", encoding="utf-8")
    monkeypatch.setattr(main, "PROMPT_PATH", prompt_file)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(main, "laske_seuraavat_paivat", lambda: dates)


def test_retry_once_succeeds_after_first_failure(monkeypatch, tmp_path):
    _setup_main_tehdas_env(monkeypatch, tmp_path, [TARGET_DATE])
    fake_client = SequenceOpenAIClient([RuntimeError("transient API error"), valid_response()])
    fake_sheets = FakeSheets()

    with patch("main.google.auth.default", return_value=("creds", "project")), \
         patch("main.build") as mock_build, \
         patch("main.OpenAI", return_value=fake_client):
        mock_build.return_value.spreadsheets.return_value = fake_sheets
        message, status = main.main_tehdas(request=None)

    assert status == 200
    assert len(fake_client.responses.calls) == 2
    assert len(fake_sheets.appended) == 1


def test_retry_exhausted_after_two_failures_records_failure_not_ok(monkeypatch, tmp_path):
    _setup_main_tehdas_env(monkeypatch, tmp_path, [TARGET_DATE])
    fake_client = SequenceOpenAIClient([RuntimeError("fail 1"), RuntimeError("fail 2")])
    fake_sheets = FakeSheets()

    with patch("main.google.auth.default", return_value=("creds", "project")), \
         patch("main.build") as mock_build, \
         patch("main.OpenAI", return_value=fake_client):
        mock_build.return_value.spreadsheets.return_value = fake_sheets
        message, status = main.main_tehdas(request=None)

    assert status == 500
    assert len(fake_client.responses.calls) == 2
    assert fake_sheets.appended == []
    assert "OK" not in message


# --- Production hardening: never report OK with zero publications created ---

def test_empty_schedule_never_reports_ok(monkeypatch, tmp_path):
    _setup_main_tehdas_env(monkeypatch, tmp_path, [])  # no target dates at all
    fake_sheets = FakeSheets()

    with patch("main.google.auth.default", return_value=("creds", "project")), \
         patch("main.build") as mock_build, \
         patch("main.OpenAI") as mock_openai:
        mock_build.return_value.spreadsheets.return_value = fake_sheets
        message, status = main.main_tehdas(request=None)

    assert status == 500
    assert "OK" not in message
    assert fake_sheets.appended == []
