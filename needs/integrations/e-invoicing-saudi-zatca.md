---
id: e-invoicing-saudi-zatca
title: Saudi e-invoicing, each sale signed and sent to the tax authority
area: integrations
topic: payments-and-fiscal
asks: Each invoice, the till's included, signed, given its QR code and sent to ZATCA for Phase 2
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: none
sample: none
request: -
app: zatca_erpgulf = Saudi e-invoicing (ZATCA)
related: country-tax-rules
verified: read 2026-12-13 · the App library's Saudi e-invoicing (ZATCA) card; not run on a site
---
## What you build
Our Saudi e-invoicing app, an App library app sold by key. It signs each till and back-office invoice when it is submitted and sends it to ZATCA: business sales for clearance, consumer sales for reporting (live, in batches or in the background). ZATCA's status, the invoice's UUID, the QR code and ZATCA's answer stay on the invoice, with a dashboard and VAT reports.

## Limits
- A customer not marked as a simplified (consumer) sale is a business sale: it needs the buyer's ID number and a full address, or the sale is refused. Mark the till's walk-in customer.
- A cleared or reported invoice cannot be edited or cancelled: correct it with a credit note.
- With live sending the receipt carries ZATCA's QR code; with batches or the background, a reprint after reporting has it.
- Item tax templates cannot be used with prices that include tax.
- Setup needs the customer's access to ZATCA's FATOORAH portal for its one-time code.

## Tell the customer
Every sale, from the till or the back office, is signed and sent to ZATCA with its QR code; a sent invoice is corrected with a credit note.
