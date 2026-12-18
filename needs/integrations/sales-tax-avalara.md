---
id: sales-tax-avalara
title: US and Canadian sales tax worked out by Avalara
area: integrations
topic: payments-and-fiscal
asks: Avalara works out the sales tax on every till sale, order and invoice, and what we file matches what the stores charged
status: not-yet
door: request
blocked-by: product-work
recipe: guide/10_integrations.md
sample: none
request: -
related: country-tax-rules
verified: read 2026-12-18 · the help site's *Which systems connect today* (*Coming soon*, page checked 13 Dec, unchanged at 18 Dec) and the App library's Avalara AvaTax card; not run on a site
---
## What you build
Nothing yet: our Avalara AvaTax connector is *Coming soon* on the help site's *Which systems connect today*, with no date, and cannot be added to a site until that page marks it *Available*. As built today, it asks Avalara for the tax on each till sale, sales order and sales invoice, by the store's or the customer's address, records each sale in Avalara within five minutes of its submission and voids it within five minutes of its cancellation, and in Canada books GST/HST, PST and QST to their own accounts. Two reports compare the customer's records with Avalara's.

## Limits
- **Ask us:** whether it will be released in time for the customer's go-live; what it does can still change before its release.
- As built today: US and Canada only, on the customer's own Avalara AvaTax account.
- As built today: a sale never waits on Avalara past the till's time budget: if Avalara does not answer, the store's own rate is charged.
- As built today: each taxed document's lines, the customer's code and any exemption number, and the store's and ship-to addresses go to Avalara.
- As built today: marketplace and web-store orders keep the tax their storefront charged.
- As built today: items, item groups or surcharges need an Avalara tax code, and exempt customers an exemption number or use code.

## Tell the customer
Our Avalara AvaTax connector is coming, with no date yet; until then each store charges its own rates from its tax templates (the card *sales-tax-by-store-and-item*).
