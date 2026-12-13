---
id: transfers-on-handheld
title: Stock requested, sent and received between stores on a handheld
area: stock
topic: handheld-and-scanning
asks: Ask another store for stock, send it and receive it by scanning on a handheld
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/12_handheld_and_other_apps.md
sample: none
request: -
app: ivendnext_handheld = iVendNext Handheld
related: receiving-and-counts-on-handheld
verified: read 2026-12-13 · Handheld's code in the December release; not run on a site
---
## What you build
iVendNext Handheld, our app, set up for the stores: a store requests stock from another, the sending store scans it out against the request, and the receiving store scans it in. Each step posts iVendNext's own stock documents.

## Limits
- Needs *Use Inter Store transactions* on, and an in-transit warehouse set on the store or the company.
- Stock is sent only against a request, and one request ships from one store.
- Each user needs *May Post Stock Documents* (off by default).
- Posting needs a connection. Lines scanned without one stay on the device, and the user reviews and posts them from *Held work* when it is back; nothing posts on its own.

## Tell the customer
Stores request, send and receive stock between them by scanning on a handheld.
