---
id: e-invoicing-mexico-cfdi
title: Mexico e-invoicing, a CFDI stamped for each sale
area: integrations
topic: payments-and-fiscal
asks: A CFDI stamped for each sale as it is submitted, credit-note CFDIs for returns and SAT's QR code on the receipt
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: none
sample: none
request: -
app: ivend_mexico_localization = Mexico e-invoicing (CFDI)
related: country-tax-rules
verified: read 2026-12-13 · the App library's Mexico e-invoicing (CFDI) card; not run on a site
---
## What you build
Our Mexico e-invoicing app, an App library app sold by key. It sends each till sale to FacturAPI when it is submitted, which stamps the CFDI with SAT; returns get a credit-note CFDI and later payments a payment CFDI. The till's receipt prints SAT's verification QR code and the digital seal once the sale is stamped.

## Limits
- A sale waits for FacturAPI's answer, up to 60 seconds; if it refuses or does not answer, the sale is not completed.
- A sale is refused when its customer has no legal name, address, tax ID, tax system or postal code, or an item has no SAT product key: set up a walk-in customer with these filled.
- The till's multiple transaction mode is switched off, and stays off, while the app is on the site.
- Needs the customer's own FacturAPI account.

## Tell the customer
Each sale gets its CFDI as it is submitted and the receipt carries SAT's QR code; a sale waits for FacturAPI and is not completed while it cannot be reached, and customers and items need their tax details first.
