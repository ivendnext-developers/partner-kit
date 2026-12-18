---
id: customer-consent
title: Each customer's consent by purpose and channel, for every sender to ask before a message
area: customers
topic: customer-records
asks: Record each customer's consent by purpose and channel with its source, date and evidence, let the customer change or withdraw it, and check it before any message or any sharing with a partner
status: ready-with-limits
door: manifest
blocked-by: -
recipe: recipes/consent.md
sample: samples/s69_consent
request: -
verified: 2026-12-10 · laptop (22 tests, 36 of 36 canaries RED) · our test bench (consent given in Desk and over the record API with its evidence kept private, a second refused, a withdrawal that asks for its date and keeps the history, consents imported with Data Import, the sender's check answering given, withdrawn and no record for three purposes on two channels, a customer's consents erased with what the site keeps afterwards, 23 of 23) · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
A manifest with two record types: the **Consent** (customer, purpose, channel, Given or Withdrawn with the date of each, source, evidence kept private) and its **purposes**, one of which needs no consent (service messages). Save rules keep one consent per customer, purpose and channel. Every sender asks by reading the consent records with its own key: no record, or Withdrawn, is no. The sample S69 does it, with `ask.py` for the sender's read.

## Limits
- A sender that does not ask is not stopped: each sender reads the consent before it sends.
- From release 27.1.0, uninstalling keeps the evidence files, private, among the app's package record's attachments, where a System Manager opens or deletes them; on 26.12.0 keep a copy of the evidence before you uninstall (not run); erasing a customer afterwards does not reach them, so delete the consents you no longer keep first.
- E-mail's own unsubscribe link stays as it is; the app does not read it.

## Tell the customer
You choose what we may contact you about, and how: offers by SMS, feedback by WhatsApp, sharing with our partners. Change your mind at any time at the store or by calling us, and every message that checks your choice stops.
