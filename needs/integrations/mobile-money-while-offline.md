---
id: mobile-money-while-offline
title: Mobile money taken while the till is offline
area: integrations
topic: payments-and-fiscal
asks: Mobile-money payments taken while the till or the provider is down, and matched afterwards
status: not-yet
door: request
blocked-by: product-work
recipe: none
sample: none
request: -
related: mpesa-at-the-till
verified: read 2026-12-18 · release 26.12.0's notes and their list of work after the tag (mobile money offline is built on the till's development branch, trains T80 to T82, not in 26.12.0); not run on a site
---
## What you build
Nothing a builder adds: offline the till takes cash or a card on the bank's own machine.

## Limits
- Online, a mobile-money payment method needs the provider's code (the card *mpesa-at-the-till*).
- **Ask us:** mobile money taken while offline, and the provider's confirmations matched after an outage. It is being built for release 27.1.0; ask us before you quote it.

## Tell the customer
During an outage your tills take cash and card; mobile money needs the till online today.
