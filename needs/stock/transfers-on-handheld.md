---
id: transfers-on-handheld
title: Stock requested, sent and received between stores on a handheld
area: stock
topic: handheld-and-scanning
asks: Ask another store for stock, send it and receive it by scanning on a handheld, or move stock to another store in one step
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/12_handheld_and_other_apps.md
sample: none
request: -
app: ivendnext_handheld = iVendNext Handheld
related: receiving-and-counts-on-handheld
verified: read 2026-12-13 · the help site's industry pages (grocery, hardware, electronics, distributor) and the Handheld's code in the December release; not run on a site
---
## What you build
iVendNext Handheld, our app, set up for the stores. Three steps: a store requests stock from another, the sending store scans it out against the request into transit, and the receiving store scans it in. Or one step: *Move stock to another store* posts one transfer straight from one store to the other, with nothing in transit. Each step posts iVendNext's own stock documents.

## Limits
- Needs *Use Inter Store transactions* on; the three steps also need an in-transit warehouse set on the store or the company.
- In the three steps, stock is sent only against a request, one request ships from one store, and a short shipment leaves the rest owed on the request.
- A serial-tracked item is scanned unit by unit when it is sent and when it is received; a unit of another store, or one not on the shipment, is refused.
- Each user needs *May Post Stock Documents* (off by default).
- Posting needs a connection. Lines scanned without one stay on the device, and the user reviews and posts them from *Held work* when it is back; nothing posts on its own.

## Tell the customer
Stores request, send and receive stock between them by scanning on a handheld, or move it in one step, each posted to the same stock records as the rest of iVendNext.
