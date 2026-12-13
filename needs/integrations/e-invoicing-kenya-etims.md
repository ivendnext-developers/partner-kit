---
id: e-invoicing-kenya-etims
title: Kenya, each sale reported to the tax authority's eTIMS
area: integrations
topic: payments-and-fiscal
asks: Each sale, the till's included, reported to KRA's eTIMS as it is submitted
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: none
sample: none
request: -
app: kenya_compliance_via_slade = Kenya eTIMS
related: country-tax-rules
verified: read 2026-12-13 · the App library's Kenya eTIMS card; not run on a site
---
## What you build
Our Kenya eTIMS app, an App library app sold by key. It sends each till invoice to KRA through the customer's Slade360 account when it is submitted, keeps KRA's QR link, invoice number and signature on the invoice in the back office, registers items with KRA and lists the invoices that did not reach it.

## Limits
- The till's receipt does not carry KRA's QR code: it is on the invoice in the back office.
- The sale completes even if KRA refuses it or cannot be reached; an invoice not accepted is sent again from the invoice.
- A return is a credit note against its sale; if that sale did not reach KRA, the return is saved and not sent.
- An item cannot be saved while any of its six eTIMS fields is empty; a sale naming an unregistered item is not sent.
- All of a company's stores report as one. Needs a Slade360 account.
- The till's own sales reported, as the app's card says: not run.

## Tell the customer
Each sale is sent to KRA through your Slade360 account as it is submitted, and any KRA did not accept is listed to send again; KRA's QR code is on the invoice, not on the till's receipt.
