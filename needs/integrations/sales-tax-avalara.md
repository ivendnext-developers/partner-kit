---
id: sales-tax-avalara
title: US and Canadian sales tax worked out by Avalara
area: integrations
topic: payments-and-fiscal
asks: Avalara works out the sales tax on every till sale, order and invoice, and what we file matches what the stores charged
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: guide/10_integrations.md
sample: none
request: -
app: ivendnext_tax_avalara = Avalara AvaTax
related: country-tax-rules
verified: read 2026-12-13 · the App library's Avalara AvaTax card; not run on a site
---
## What you build
Our Avalara AvaTax connector, an App library app sold by key. It asks Avalara for the tax on each till sale, sales order and sales invoice, by the store's or the customer's address, records each sale in Avalara within five minutes of its submission and voids it within five minutes of its cancellation, and in Canada books GST/HST, PST and QST to their own accounts. Two reports compare the customer's records with Avalara's.

## Limits
- Ask us which release carries it for the customer before you quote it: each connector is proved against the customer's own system before it goes live.
- US and Canada only, on the customer's own Avalara AvaTax account.
- A sale never waits on Avalara past the till's time budget: if Avalara does not answer, the store's own rate is charged.
- Each taxed document's lines, the customer's code and any exemption number, and the store's and ship-to addresses go to Avalara.
- Marketplace and web-store orders keep the tax their storefront charged.
- Items, item groups or surcharges need an Avalara tax code, and exempt customers an exemption number or use code.

## Tell the customer
Avalara works out the sales tax at your tills and in the back office, and every sale and return is recorded in Avalara; if Avalara does not answer in time, the store's own rate is charged.
