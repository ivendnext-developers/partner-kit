---
id: several-companies-one-site
title: Several companies in one site
area: setup
topic: companies-and-servers
asks: Several companies, countries or currencies in one site, with connectors
status: not-yet
door: request
blocked-by: product-work
recipe: none
sample: none
request: -
related: multi-currency
verified: read 2026-12-14 · the help site's accounting overview and Integration Core's *Limits to expect* (several companies), and the POS engine's Retail Setting (one for the whole site) in the December release; not run on a site with two companies
---
## What you build
Nothing a builder can do yet. The back office keeps several companies apart on one site, each with its own country, currency and books, and each connector connection belongs to one company; stores and tills of two companies on one site have not been proved.

## Limits
- Today: one site per company, so several countries usually mean several sites. Invoices in other currencies within one company are the card *multi-currency*.
- The retail settings (layaway terms and the till's other site-wide settings) are one record for the whole site, shared by every company on it.
- Before a second company goes live on a site, each connector team must confirm its connector keeps to its own company.
- **Ask us:** several companies, with their stores and tills, on one site.

## Tell the customer
Each company, with its own country and currency, runs on its own site today; ask us before planning several companies on one site.
