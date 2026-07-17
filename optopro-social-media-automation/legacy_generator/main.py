#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import datetime as dt
import re
import time
from google import genai
import google.auth
from googleapiclient.discovery import build
import functions_framework

# =========================================================
# PERUSASETUKSET
# =========================================================
PROJECT_ID = "leatest-chat"
LOCATION = "us-central1"
MODEL_ID = "gemini-2.5-flash"

SPREADSHEET_ID = "1YSgzMouXKiRU5uk2c64XaKlhmFDpdXYF3TZa6l_-tp0"
VALILEHDEN_NIMI = "Schedule"

# =========================================================
# TIMO-STRATEGIA (Pysyvä tyyliankkuri - ChatGPT optimoitu)
# =========================================================
TIMO_STRATEGY = """
Kirjoita Timo Juurisen asiantuntijaäänellä. 
Kohderyhmä on optometristit, optikot, silmäterveyden ammattilaiset, neuvolat ja alan B2B-asiakkaat.

TYYLI JA RAJOITUKSET:
- Rauhallinen, kliininen, asiantunteva, käytännönläheinen ja selkeä.
- EI ylisanoja (huikea, valtava, parasta), EI geneerisiä markkinointilauseita.
- EI somehömpötystä, EI emojeita, EI huutomerkkejä.
- EI markdown-lihavointeja (älä käytä **-merkkejä tekstissä).
- EI aloituksia tai lopetuksia kuten: "Hei kaikki", "Tiesitkö", "Mitä ajatuksia tämä herättää?", "Jaa kommenteissa", "Tutustu lisää".
- Säilytä kliininen ajatus. Älä muuta tekstiä kuluttajamaiseksi hyvinvointisisällöksi.
- Älä lisää väitteitä, joita alkuperäisessä aiheessa ei ole. Kirjoita LinkedIniin ammattilaiselta ammattilaiselle.

TEHTÄVÄ:
1. Keksi yksi ajankohtainen, käytännönläheinen ja kliinisesti kiinnostava aihe silmäterveyden, näkötutkimuksen tai silmäsairauksien alalta (esim. pediatrinen optometria, LEA-symbolit, kontrastinherkkyys, kliininen diagnostiikka).
2. Kirjoita siitä asiantuntijatekstit alla olevilla tunnisteilla.

MUOTOILE VASTAUS TÄSMÄLLEEN NÄIN:
---TOPIC---
[Lyhyt klioninen otsikko]
---LI---
[LinkedIn-teksti ammattilaisille]
---FB---
[Facebook-teksti ammattimainen mutta kansantajuinen]
---IG---
[Instagram-teksti tiivis klioninen havainto]
---TAGS---
[3-5 aiheeseen liittyvää hashtagia, ei geneerisiä kuten #hyvinvointi tai #terveys]
"""

# =========================================================
# LAATUFILTTERI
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
def extract_section(text: str, tag: str, next_tag: str = None) -> str:
    pattern = rf"---?{tag}---?"
    parts = re.split(pattern, text, flags=re.IGNORECASE)
    if len(parts) < 2: return ""
    content = parts[1]
    if next_tag:
        content = re.split(rf"---?{next_tag}---?", content, flags=re.IGNORECASE)[0]
    return content.strip()

def laske_seuraavat_paivat():
    tanaan = dt.date.today()
    seuraava_ma = tanaan + dt.timedelta(days=(7 - tanaan.weekday()))
    return [seuraava_ma + dt.timedelta(days=1), seuraava_ma + dt.timedelta(days=3)]

# =========================================================
# CLOUD RUN ALOITUSPISTE (main_tehdas)
# =========================================================
@functions_framework.http
def main_tehdas(request):
    print("--- Timo Botti Tehdas käynnistyy pilvessä (Automaattiset tunnukset) ---")

    try:
        # TÄMÄ RIVI KORJAA ONGELMAN: Käytetään pilven omia sisäänrakennettuja oikeuksia
        creds, project = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform", "https://www.googleapis.com/auth/spreadsheets"]
        )

        client = genai.Client(vertexai=True, project=PROJECT_ID, location=LOCATION, credentials=creds)
        sheets = build("sheets", "v4", credentials=creds).spreadsheets()

        kohdepaivat = laske_seuraavat_paivat()

        for pvm in kohdepaivat:
            response = client.models.generate_content(model=MODEL_ID, contents=TIMO_STRATEGY)
            txt = response.text

            topic = extract_section(txt, "TOPIC", "LI")
            li = extract_section(txt, "LI", "FB")
            fb = extract_section(txt, "FB", "IG")
            ig = extract_section(txt, "IG", "TAGS")
            tags = extract_section(txt, "TAGS")

            Koko_teksti_paketti = f"{topic} {li} {fb} {ig} {tags}"
            
            if tarkista_laatu(Koko_teksti_paketti):
                lopullinen_status = "READY"
                huomautus = "Laatufiltteri hyväksytty automaattisesti."
            else:
                lopullinen_status = "REVIEW"
                huomautus = "Laatuvirhe: vaatii manuaalisen korjauksen."

            uusi_rivi = [
                pvm.strftime("%m/%d/%Y"), 
                "09:00",                   
                "LinkedIn",                
                topic,                     
                li,                        
                fb,                        
                ig,                        
                tags,                      
                lopullinen_status,                   
                f"{huomautus} ({dt.datetime.now().strftime('%d.%m. %H:%M')})"
            ]

            sheets.values().append(
                spreadsheetId=SPREADSHEET_ID,
                range=f"{VALILEHDEN_NIMI}!A:J",
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": [uusi_rivi]}
            ).execute()

            time.sleep(2)

        return "OK", 200

    except Exception as e:
        print(f"Virhe ajossa: {e}")
        return f"Virhe: {e}", 500