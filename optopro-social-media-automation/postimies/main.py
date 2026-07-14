#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Postimies: sends one compiled email per Schedule row.

Status lifecycle is READY -> PROCESSING -> SENT, or PROCESSING -> ERROR on
send failure. A row is claimed (moved to PROCESSING) before the email is
sent, so a crash after a successful send never causes an automatic resend --
PROCESSING and ERROR rows are never retried automatically and require
manual review. This reduces duplicate-send risk; it is not a transactional
exactly-once guarantee, since SMTP and Google Sheets are two independent
systems.
"""

import datetime
import html
import logging
import os
import smtplib
from email.message import EmailMessage

import google.auth
from googleapiclient.discovery import build

VALILEHDEN_NIMI = "Schedule"
SENDER_EMAIL = "info@visioly.com"
RECIPIENT_EMAIL = "info@leatest.fi"
STATUS_COLUMN_LETTER = "I"

logger = logging.getLogger("postimies")


def clean_for_header(text):
    rep = {"ä": "a", "ö": "o", "å": "a", "Ä": "A", "Ö": "O", "Å": "A"}
    for k, v in rep.items():
        text = text.replace(k, v)
    return text.encode("ascii", "ignore").decode("ascii")


def normalisoi_ja_parsea_pvm(pvm_str):
    muodot = ["%m/%d/%Y", "%d.%m.%Y", "%Y-%m-%d"]
    for muoto in muodot:
        try:
            return datetime.datetime.strptime(pvm_str.strip(), muoto).date()
        except ValueError:
            continue
    return None


def build_email(pvm_str, otsikko, li, fb, ig, tags, kuva):
    msg = EmailMessage()
    otsikko_clean = clean_for_header(otsikko)
    msg["Subject"] = f"Paivan somenostot: {otsikko_clean}"
    msg["From"] = SENDER_EMAIL
    msg["To"] = RECIPIENT_EMAIL

    sections = ""
    if li.strip():
        sections += (
            '<h3 style="color: #0077b5;">LinkedIn</h3>'
            f'<p style="white-space: pre-wrap; background: #f3f6f8; padding: 15px;">{html.escape(li)}</p>'
        )
    if fb.strip():
        sections += (
            '<h3 style="color: #3b5998;">Facebook</h3>'
            f'<p style="white-space: pre-wrap; background: #edf2fa; padding: 15px;">{html.escape(fb)}</p>'
        )
    if ig.strip():
        sections += (
            '<h3 style="color: #e1306c;">Instagram</h3>'
            f'<p style="white-space: pre-wrap; background: #fdf2f4; padding: 15px;">{html.escape(ig)}</p>'
        )

    kuva_html = ""
    if kuva.strip():
        kuva_html = (
            '<p style="background: #f9f9f9; padding: 12px; border-left: 4px solid #3498db;">'
            f"<b>Kuvaehdotus:</b> {html.escape(kuva)}</p>"
        )

    html_body = f"""
    <html><body style="font-family: sans-serif; padding: 20px; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; border: 1px solid #eee; border-radius: 10px;">
        <h2 style="color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px;">Paivan julkaisut ({pvm_str})</h2>
        <p><strong>Aihe:</strong> {html.escape(otsikko)}</p>
        {kuva_html}
        <hr style="border: 0; border-top: 1px solid #eee;">
        {sections}
        <p><b>Hashtagit:</b> {html.escape(tags)}</p>
    </body></html>
    """
    msg.set_content("HTML-viesti.")
    msg.add_alternative(html_body, subtype="html")
    return msg


def send_email(msg, gmail_pass, smtp_class=smtplib.SMTP):
    with smtp_class("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(SENDER_EMAIL, gmail_pass)
        server.send_message(msg)


def read_rows(sheets, spreadsheet_id):
    tulos = sheets.values().get(
        spreadsheetId=spreadsheet_id, range=f"{VALILEHDEN_NIMI}!A1:J200"
    ).execute()
    rivit = tulos.get("values", [])
    return [(i, rivi) for i, rivi in enumerate(rivit[1:], start=2)]


def set_status(sheets, spreadsheet_id, row_number, status):
    sheets.values().update(
        spreadsheetId=spreadsheet_id,
        range=f"{VALILEHDEN_NIMI}!{STATUS_COLUMN_LETTER}{row_number}",
        valueInputOption="RAW",
        body={"values": [[status]]},
    ).execute()


def process_today(sheets, spreadsheet_id, gmail_pass, today=None, send_fn=send_email):
    """Core, testable logic: claims and sends today's READY rows.

    Returns a list of {"row": int, "outcome": str} dicts, one per row that
    matched today's date and was in READY status at the start of this call.
    """
    today = today or datetime.date.today()
    rows = read_rows(sheets, spreadsheet_id)
    results = []

    for row_number, rivi in rows:
        if len(rivi) < 9:
            continue

        pvm_str = rivi[0].strip()
        status = rivi[8].strip()
        pvm_obj = normalisoi_ja_parsea_pvm(pvm_str)

        if not (pvm_obj and pvm_obj == today and status == "READY"):
            continue

        while len(rivi) < 10:
            rivi.append("")

        logger.info("Row %s: READY -> PROCESSING", row_number)
        try:
            set_status(sheets, spreadsheet_id, row_number, "PROCESSING")
        except Exception:
            logger.exception(
                "Row %s: failed to claim row as PROCESSING; skipping without sending.",
                row_number,
            )
            results.append({"row": row_number, "outcome": "claim_failed"})
            continue

        otsikko, li, fb, ig, tags, kuva = rivi[3], rivi[4], rivi[5], rivi[6], rivi[7], rivi[9]

        try:
            msg = build_email(pvm_str, otsikko, li, fb, ig, tags, kuva)
            send_fn(msg, gmail_pass)
        except Exception:
            logger.exception("Row %s: SMTP send failed.", row_number)
            try:
                set_status(sheets, spreadsheet_id, row_number, "ERROR")
            except Exception:
                logger.exception(
                    "Row %s: failed to update status to ERROR after SMTP failure. "
                    "Row remains PROCESSING and requires manual review.",
                    row_number,
                )
            results.append({"row": row_number, "outcome": "smtp_failed"})
            continue

        logger.info("Row %s: email sent.", row_number)

        try:
            set_status(sheets, spreadsheet_id, row_number, "SENT")
            logger.info("Row %s: PROCESSING -> SENT", row_number)
            results.append({"row": row_number, "outcome": "sent"})
        except Exception:
            logger.error(
                "DELIVERY_UNCERTAIN: SMTP completed but SENT update failed for row %s. "
                "Row remains PROCESSING and requires manual review; it will not be "
                "resent automatically.",
                row_number,
            )
            results.append({"row": row_number, "outcome": "delivery_uncertain"})

    return results


def main_postimies(request):
    """Google Cloud Functions entry point."""
    today = datetime.date.today()
    logger.info("Postimies kaynnistetty paivalle %s...", today.strftime("%d.%m.%Y"))

    gmail_pass = os.environ.get("SENDER_PASSWORD")
    spreadsheet_id = os.environ.get("SPREADSHEET_ID")

    if not gmail_pass or not spreadsheet_id:
        return "Virhe: SENDER_PASSWORD tai SPREADSHEET_ID puuttuu.", 500

    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    sheets = build("sheets", "v4", credentials=credentials).spreadsheets()

    results = process_today(sheets, spreadsheet_id, gmail_pass, today=today)
    sent = sum(1 for r in results if r["outcome"] == "sent")
    return f"Postimies suoritettu. Lahetetty {sent} kpl somenostoja.", 200
