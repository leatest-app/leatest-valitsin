# Optopro Social Media Automation

Kaksi Cloud Run -palvelua, jotka yhdessä vievät ChatGPT:n hyväksymän
julkaisusisällön Google Sheetsiin ja lähettävät siitä yhden koostetun
sähköpostin julkaisupäivänä.

- **`tehdas/`** — vastaanottaa ChatGPT:n hyväksymän sisältöpaketin HTTP
  JSON -pyynnöllä ja kirjoittaa sen muuttumattomana yhtenä rivinä
  `Schedule`-välilehdelle. Ei kutsu mitään generatiivista mallia, ei keksi
  aiheita, ei muuta tai rikasta tekstiä.
- **`postimies/`** — lukee päivän `READY`-rivit ja lähettää jokaisesta
  yhden sähköpostin, jossa kaikki kanavatekstit (LinkedIn, Facebook,
  Instagram) ovat samassa viestissä.

## Alkuperä

Molempien palvelujen lähdekoodi on ladattu tuotannossa olevista Cloud Run
-palveluista (`timo-botti-tehdas`, `timo-botti-postimies`) ja siirretty
tähän hakemistoon paikallista analyysia ja korjausta varten. Tuotantoa ei
ole muutettu eikä mitään ole deployattu tästä hakemistosta.

## Sisältövastuu

ChatGPT kirjoittaa ja hyväksyy kaiken julkaisusisällön (Editor-in-Chief).
Tehdas ei enää kirjoita eikä rikasta tekstiä — se on puhtaasti tekninen
vastaanotto- ja siirtopalvelu hyväksytylle sisällölle.

## Tila

Koodi on paikallisesti korjattu ja testattu mockatuilla Sheets-/SMTP-
riippuvuuksilla. **Ei ole deployattu.** Ks. `docs/VALIDATION_REPORT.md`
testituloksista ja `docs/DEPLOYMENT_PLAN.md` käyttöönotto-ohjeista.

## Testien ajaminen

```bash
pip install -r requirements-dev.txt -r tehdas/requirements.txt -r postimies/requirements.txt
cd tehdas && python -m pytest -q
cd ../postimies && python -m pytest -q
```

Testit eivät ota yhteyttä oikeaan Google Sheetsiin tai lähetä oikeita
sähköposteja — kaikki ulkoiset riippuvuudet on mockattu.
