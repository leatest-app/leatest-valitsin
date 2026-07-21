#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Optopro social media writer -- OpenAI Responses API edition.

Replaces the Gemini-based writer with an OpenAI Responses API call using
Structured Outputs, so the model can never produce a response this code
would silently accept as partial or malformed. Everything downstream of
generation (quality filter, date calculation, Sheets append target,
Postman) is unchanged from the original Gemini-writing implementation.
"""

import datetime as dt
import json
import logging
import os
import re
import time
from pathlib import Path

import google.auth
import functions_framework
from googleapiclient.discovery import build
from openai import OpenAI

# =========================================================
# PERUSASETUKSET
# =========================================================
SPREADSHEET_ID = "1YSgzMouXKiRU5uk2c64XaKlhmFDpdXYF3TZa6l_-tp0"
VALILEHDEN_NIMI = "Schedule"

DEFAULT_OPENAI_MODEL = "gpt-5.6"
PROMPT_PATH = Path(__file__).with_name("prompts") / "optopro_social_writer_system_prompt_v1.0.txt"

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "topic": {"type": "string"},
        "linkedin_text": {"type": "string"},
        "facebook_text": {"type": "string"},
        "instagram_text": {"type": "string"},
        "hashtags": {"type": "string"},
    },
    "required": ["topic", "linkedin_text", "facebook_text", "instagram_text", "hashtags"],
    "additionalProperties": False,
}
REQUIRED_FIELDS = ["topic", "linkedin_text", "facebook_text", "instagram_text", "hashtags"]

logger = logging.getLogger("legacy_generator")


class GenerationFailure(Exception):
    """Raised whenever the writer step cannot produce a safe, valid publication.

    Any GenerationFailure must result in zero Sheets appends for that
    publication slot -- see the atomic write rule in main_tehdas.
    """


# =========================================================
# LAATUFILTTERI (unchanged from the original Gemini implementation)
# =========================================================
def tarkista_laatu(teksti: str) -> bool:
    kielletyt_sanat = [
        "hei kaikki", "tiesitkö", "jaa ajatuksesi", "kommentteihin",
        "valtava", "huikea", "parasta", "jaa kommenteissa", "tutustu lisää"
    ]

    teksti_louwer = teksti.lower()

    for sana in kielletyt_sanat:
        if sana in teksti_louwer:
            return False

    if any(char in teksti for char in ["👁️", "📢", "✨", "🔥", "🚀", "👍"]):
        return False

    if "!" in teksti:
        return False

    if "**" in teksti:
        return False

    hashtag_maara = len(re.findall(r"#\w+", teksti))
    if hashtag_maara > 5:
        return False

    return True


# =========================================================
# APUFUNKTIOT
# =========================================================
def laske_seuraavat_paivat():
    tanaan = dt.date.today()
    seuraava_ma = tanaan + dt.timedelta(days=(7 - tanaan.weekday()))
    return [seuraava_ma + dt.timedelta(days=1), seuraava_ma + dt.timedelta(days=3)]


def load_system_prompt(path: Path = None) -> str:
    if path is None:
        path = PROMPT_PATH
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as e:
        raise GenerationFailure(f"System prompt file unreadable: {e}") from e
    if not content.strip():
        raise GenerationFailure("System prompt file is empty.")
    return content


def validate_structured_output(payload) -> dict:
    if not isinstance(payload, dict):
        raise GenerationFailure("Model response is not a JSON object.")

    extra = set(payload.keys()) - set(REQUIRED_FIELDS)
    if extra:
        raise GenerationFailure(f"Unexpected properties in model response: {sorted(extra)}")

    for field in REQUIRED_FIELDS:
        if field not in payload:
            raise GenerationFailure(f"Field '{field}' is missing from model response.")
        value = payload[field]
        if value is None:
            raise GenerationFailure(f"Field '{field}' is null.")
        if not isinstance(value, str):
            raise GenerationFailure(f"Field '{field}' is not a string.")
        if not value.strip():
            raise GenerationFailure(f"Field '{field}' is empty or whitespace-only.")

    return payload


def generate_publication(client, model: str, system_prompt: str) -> dict:
    """Calls the OpenAI Responses API with a strict JSON schema and returns
    a validated publication dict. Raises GenerationFailure for every
    failure mode listed in the atomic write rule -- API errors, timeouts,
    refusals, incomplete responses, empty responses, and schema-invalid
    or malformed JSON.
    """
    try:
        response = client.responses.create(
            model=model,
            instructions=system_prompt,
            input="Create one publication package for the next scheduled post.",
            text={
                "format": {
                    "type": "json_schema",
                    "name": "optopro_social_publication",
                    "schema": RESPONSE_SCHEMA,
                    "strict": True,
                }
            },
        )
    except Exception as e:
        raise GenerationFailure(f"OpenAI API call failed: {e}") from e

    status = getattr(response, "status", None)
    if status not in (None, "completed"):
        details = getattr(response, "incomplete_details", None)
        raise GenerationFailure(f"Model response not completed (status={status!r}, details={details!r}).")

    output_text = getattr(response, "output_text", None)
    if not output_text or not output_text.strip():
        raise GenerationFailure("Model response contained no output text (possible refusal or empty completion).")

    try:
        payload = json.loads(output_text)
    except json.JSONDecodeError as e:
        raise GenerationFailure(f"Model response was not valid JSON: {e}") from e

    validated = validate_structured_output(payload)
    logger.info("OpenAI response validated: all required fields present and non-empty.")
    return validated


def build_schedule_row(pvm, publication: dict, lopullinen_status: str, huomautus: str) -> list:
    return [
        pvm.strftime("%m/%d/%Y"),
        "09:00",
        "LinkedIn",
        publication["topic"],
        publication["linkedin_text"],
        publication["facebook_text"],
        publication["instagram_text"],
        publication["hashtags"],
        lopullinen_status,
        f"{huomautus} ({dt.datetime.now().strftime('%d.%m. %H:%M')})",
    ]


def append_row(sheets, row: list) -> dict:
    """Appends one row and validates that the Sheets API actually confirms
    a one-row, full-width write into the expected worksheet. Raises
    GenerationFailure (aborting this publication) if the response doesn't
    confirm that -- see the forensic audit of the previous, unvalidated
    version of this function.
    """
    result = sheets.values().append(
        spreadsheetId=SPREADSHEET_ID,
        range=f"{VALILEHDEN_NIMI}!A:J",
        valueInputOption="USER_ENTERED",
        insertDataOption="INSERT_ROWS",
        body={"values": [row]},
    ).execute()

    updates = result.get("updates", {})
    updated_range = updates.get("updatedRange", "")
    updated_rows = updates.get("updatedRows")
    updated_columns = updates.get("updatedColumns")

    logger.info(
        "Sheets write success: updatedRange=%s updatedRows=%s updatedColumns=%s",
        updated_range, updated_rows, updated_columns,
    )

    if updated_rows != 1 or updated_columns != len(row):
        raise GenerationFailure(
            f"Sheets append did not confirm a full single-row write: "
            f"updatedRange={updated_range!r} updatedRows={updated_rows!r} "
            f"updatedColumns={updated_columns!r} (expected 1 row, {len(row)} columns)."
        )
    if VALILEHDEN_NIMI not in updated_range:
        raise GenerationFailure(
            f"Sheets append landed outside the expected worksheet "
            f"{VALILEHDEN_NIMI!r}: updatedRange={updated_range!r}."
        )

    return updates


def generate_and_append(client, sheets, model: str, system_prompt: str, pvm) -> dict:
    """One target date, one publication slot. Returns an outcome dict.
    Never partially writes a row: validation happens fully before the
    single append call.
    """
    publication = generate_publication(client, model, system_prompt)

    koko_teksti_paketti = " ".join(
        publication[f] for f in ["topic", "linkedin_text", "facebook_text", "instagram_text", "hashtags"]
    )

    if tarkista_laatu(koko_teksti_paketti):
        lopullinen_status = "READY"
        huomautus = "Laatufiltteri hyväksytty automaattisesti."
    else:
        lopullinen_status = "REVIEW"
        huomautus = "Laatuvirhe: vaatii manuaalisen korjauksen."

    row = build_schedule_row(pvm, publication, lopullinen_status, huomautus)
    append_row(sheets, row)
    return {"date": pvm.isoformat(), "status": lopullinen_status}


# =========================================================
# CLOUD RUN ALOITUSPISTE (main_tehdas)
# =========================================================
@functions_framework.http
def main_tehdas(request):
    logger.info("Optopro social writer (OpenAI) starting.")

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        logger.error("OPENAI_API_KEY is not set.")
        return "Virhe: OPENAI_API_KEY puuttuu.", 500

    model = os.environ.get("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)

    try:
        system_prompt = load_system_prompt()
    except GenerationFailure as e:
        logger.error("Prompt load failed: %s", e)
        return f"Virhe: {e}", 500

    try:
        creds, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform", "https://www.googleapis.com/auth/spreadsheets"]
        )
        sheets = build("sheets", "v4", credentials=creds).spreadsheets()
        client = OpenAI(api_key=api_key)
    except Exception as e:
        logger.error("Failed to initialize clients: %s", e)
        return f"Virhe: {e}", 500

    kohdepaivat = laske_seuraavat_paivat()

    results = []
    failures = []

    max_attempts = 2  # one retry, per Product Owner production-hardening instruction

    for pvm in kohdepaivat:
        outcome = None
        last_error = None

        for attempt in range(1, max_attempts + 1):
            logger.info(
                "Generating publication for %s (model=%s, attempt %d/%d)",
                pvm.isoformat(), model, attempt, max_attempts,
            )
            try:
                outcome = generate_and_append(client, sheets, model, system_prompt, pvm)
                break
            except GenerationFailure as e:
                last_error = str(e)
                logger.error(
                    "Generation attempt %d/%d failed for %s: %s",
                    attempt, max_attempts, pvm.isoformat(), e,
                )
            except Exception as e:
                last_error = f"unexpected error: {e}"
                logger.exception(
                    "Unexpected error on attempt %d/%d for %s", attempt, max_attempts, pvm.isoformat()
                )

        if outcome is not None:
            results.append(outcome)
            logger.info("Row appended for %s: status=%s", outcome["date"], outcome["status"])
        else:
            logger.error("Generation failed for %s after %d attempts (no row appended)", pvm.isoformat(), max_attempts)
            failures.append({"date": pvm.isoformat(), "reason": last_error})

        time.sleep(2)

    if failures:
        logger.error("Run completed with failures: %s", failures)
        return (
            f"Virhe: {len(failures)}/{len(kohdepaivat)} julkaisua epäonnistui. "
            f"Onnistuneet: {len(results)}. Katso lokit.",
            500,
        )

    if not results:
        logger.error("No publications were created; refusing to report success.")
        return "Virhe: ei yhtään julkaisua luotu.", 500

    logger.info("Finished successfully: %d/%d julkaisua luotu.", len(results), len(kohdepaivat))
    return f"OK. Luotiin {len(results)} julkaisua.", 200
