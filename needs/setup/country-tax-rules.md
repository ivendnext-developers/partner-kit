---
id: country-tax-rules
title: A country's tax or e-invoicing rules
area: setup
topic: companies-and-servers
asks: Our country's e-invoicing: each sale reported to the tax authority, with its answer kept
status: ready-with-limits
door: fiscal-reader
blocked-by: -
recipe: none
sample: none
request: -
related: outside-fiscal-result, e-invoicing-saudi-zatca, e-invoicing-mexico-cfdi, e-invoicing-kenya-etims
verified: read 2026-12-13 · the till's and the engine's code in the December release (the fiscal-reader door) and the App library's country apps; not run on a site
---
## What you build
The tax rates themselves are set up in iVendNext Desk (the card *sales-tax-by-store-and-item*). The country's e-invoicing link is a partner's app on the fiscal-reader door (the card *outside-fiscal-result*), which records the tax authority's answer on each sale.

## Limits
- Our own apps cover Saudi Arabia, Mexico and Kenya (the cards *e-invoicing-saudi-zatca*, *e-invoicing-mexico-cfdi* and *e-invoicing-kenya-etims*). US and Canadian sales tax by Avalara is coming, with no date (the card *sales-tax-avalara*).
- The fiscal reader records the authority's result; it does not work out the tax. The limits of the card *outside-fiscal-result* apply: a receipt waits for the authority, and an offline customer leaves with a provisional slip.
- **Ask us:** a full localisation of our own for another country.
- Not run on a site.

## Tell the customer
Your tax rates are set up in iVendNext and charged at every till; your country's e-invoicing link is built by a partner, or is one of our apps where we have one.
