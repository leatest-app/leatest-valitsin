# OES-002 — Optopro Editorial Governance v1.0

## Optopro Editorial System (OES)

**Document ID:** OES-002
**Version:** 1.0 (Draft)
**Status:** Draft for Product Owner Review
**Depends on:** OES-001 Editorial DNA v1.0
**Document Owner:** Product Owner
**Editorial Architect:** ChatGPT

## 1. Purpose

Optopro Editorial Governance määrittelee, miten editoriaalinen järjestelmä toimii käytännössä.

Dokumentin tarkoituksena on varmistaa, että:

- editoriaaliset päätökset tehdään johdonmukaisesti
- tekoälyn roolit ovat selkeästi rajatut
- hyväksymisvastuut ovat yksiselitteiset
- tekninen automaatio ei muuta hyväksyttyä sisältöä
- järjestelmä säilyy hallittavana myös tulevaisuudessa

## 2. Scope

Tämä dokumentti määrittelee:

- editoriaaliset roolit
- vastuut
- hyväksymismenettelyn
- versionhallinnan periaatteet
- editoriaalisen laadunhallinnan
- tekoälyn käyttöperiaatteet

Tämä dokumentti ei määrittele:

- kirjoitustyyliä
- sisältörakennetta
- kanavakohtaisia ohjeita
- teknistä toteutusta
- pilviarkkitehtuuria

Ne määritellään omissa dokumenteissaan.

## 3. Editorial Governance Principles

Kaikkea toimintaa ohjaavat seuraavat periaatteet.

### 3.1 Editorial Independence

Sisältö ohjaa automaatiota.
Automaatio ei koskaan ohjaa sisältöä.

### 3.2 Human Responsibility

Lopullinen vastuu kaikesta julkaistusta sisällöstä kuuluu ihmiselle.
Tekoäly ei julkaise sisältöä omalla vastuullaan.

### 3.3 Traceability

Kaikkien editoriaalisten päätösten tulee olla jäljitettävissä.

On pystyttävä myöhemmin selvittämään:

- kuka hyväksyi
- milloin hyväksyttiin
- minkä version mukaisesti hyväksyttiin

### 3.4 Transparency

Tutkimusnäyttö, kliininen kokemus ja editoriaalinen tulkinta erotetaan toisistaan.

## 4. Editorial Roles

### Product Owner

Vastaa koko editoriaalisesta järjestelmästä.

Hyväksyy:

- Editorial DNA
- Governance
- Editorial Guide
- Writing Framework
- julkaisut

Lopullinen päätösvalta kuuluu Product Ownerille.

### Editor-in-Chief (ChatGPT)

Vastaa:

- editoriaalisesta arkkitehtuurista
- dokumentaatiosta
- tekstien ensimmäisestä versiosta
- sisällön laadusta
- rakenteesta
- opetuksellisesta näkökulmasta

Ei tee lopullisia hyväksymispäätöksiä.

### Technical Architect (Claude Code)

Vastaa:

- versionhallinnasta
- dokumenttien tallennuksesta
- teknisestä toteutuksesta
- automaation rakenteesta
- testauksesta
- teknisestä dokumentaatiosta

Ei muuta hyväksyttyä sisältöä.
Ei tee editoriaalisia päätöksiä.

### Production Automation (Gemini)

Vastaa:

- hyväksytyn sisällön vastaanottamisesta
- teknisestä validoinnista
- tallentamisesta
- ajastuksesta
- julkaisuputkesta

Ei kirjoita sisältöä.
Ei muuta sisältöä.
Ei tee editoriaalisia päätöksiä.

## 5. Editorial Workflow

Virallinen työnkulku.

```text
Idea

↓

Research

↓

Editorial Draft

↓

Editorial Review

↓

Product Owner Approval

↓

Approved Content

↓

Technical Validation

↓

Automation

↓

Publication
```

Julkaisu voi siirtyä seuraavaan vaiheeseen vain, kun edellinen vaihe on hyväksytty.

## 6. Editorial Version Control

Kaikki editoriaaliset dokumentit versioidaan.

Esimerkiksi:

- OES-001 Editorial DNA
- OES-002 Editorial Governance
- OES-003 Editorial Guide
- OES-004 Writing Framework
- OES-005 Channel Guides

Julkaisujen tulee viitata hyväksyttyihin dokumenttiversioihin silloin, kun jäljitettävyys sitä edellyttää.

## 7. AI Governance

Tekoäly saa:

- jäsentää sisältöä
- ehdottaa rakennetta
- kirjoittaa luonnoksia
- tehdä kieliasun parannuksia
- auttaa tutkimustiedon kokoamisessa

Tekoäly ei saa:

- julkaista sisältöä itsenäisesti
- muuttaa hyväksyttyä sisältöä
- lisätä uusia väitteitä ilman perustetta
- tehdä editoriaalisia hyväksymispäätöksiä
- ohittaa Product Owneria

## 8. Editorial Quality Assurance

Julkaisun tulee läpäistä seuraavat tarkastukset:

- tutkimusnäyttö
- kliininen perusteltavuus
- opetuksellinen arvo
- ymmärrettävyys
- Optopron arvot
- Editorial DNA:n mukaisuus

Jos jokin kohta ei täyty, julkaisu palautetaan valmisteluun.

## 9. Change Management

Editorial DNA:n muuttaminen edellyttää Product Ownerin hyväksyntää.

Muut editoriaaliset dokumentit voivat muuttua useammin, mutta niiden tulee aina olla yhteensopivia Editorial DNA:n kanssa.

Kaikki muutokset dokumentoidaan versionhallinnassa.

## 10. Editorial Independence from Technology

Editorial Governance on teknologianeutraali.

Sen tulee olla voimassa riippumatta siitä:

- mitä tekoälymallia käytetään
- missä julkaisu tehdään
- mitä automaatiota käytetään
- missä pilvipalvelussa järjestelmä toimii

Teknologian vaihtuessa editoriaaliset periaatteet eivät muutu.

## 11. Future Evolution

Editorial Governance on tarkoitettu pitkäikäiseksi dokumentiksi.

Sen tulee mahdollistaa:

- uusien AI-mallien käyttöönotto
- uusien julkaisukanavien lisääminen
- uusien editoriaalisten dokumenttien syntyminen

ilman, että Editorial DNA:n perusperiaatteita tarvitsee muuttaa.

## 12. Closing Statement

Optopron editoriaalinen järjestelmä perustuu ajatukseen, että teknologia on väline, ei tavoite. Sisällön laatu, tutkimukseen perustuva ajattelu ja lukijan ymmärryksen lisääminen ovat pysyviä periaatteita, joiden ympärille tekninen automaatio rakennetaan.
