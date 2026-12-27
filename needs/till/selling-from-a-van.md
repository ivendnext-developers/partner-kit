---
id: selling-from-a-van
title: Selling from a van with no signal
area: till
topic: till-screen
asks: Our drivers sell from a van (van sales, route sales), often with no signal, and cash up at the depot
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: till-on-phone-tablet-counter, final-receipt-offline, transfers-on-handheld
verified: read 2026-12-27 · release 26.12.0's code (POS 3.0.0.791); not run on a site
---
## What you build
Nothing to build: a van is a store of its own, with a till on a tablet. The tablet is set up as a till with a cash drawer, and its day is opened at the depot, online. On the road the till sells with no connection, and its sales are sent once it is back online. Stock goes onto the van by a transfer (the card *transfers-on-handheld*).

## Limits
- With no connection the till takes cash, in the store's currency, and a card run on the bank's own machine, its slip typed in. It takes no sale on account, gift card, store credit, loyalty points or split payment.
- No return, cash in, cash out or expense with no connection, and the day is not opened or closed without one.
- A known customer is found from the tablet's own list, which holds only customers who have bought from this van until Retail Setting's *Offline Customer Book Scope* is *Full Book*. A new one is kept as a name and phone, and made when the sales are sent.
- It sells for 24 hours after it last reached iVendNext, on prices up to 72 hours old (two Retail Setting figures). The stock it shows is as last read.
- The slip printed with no connection is provisional, through the tablet's own print dialog: try your printer with the tablet before you promise it. The final receipt follows (the card *final-receipt-offline*).
- Offline selling is switched on for the site (*Offline Selling Enabled*) and for the profile (*POS Offline Selling*).
- Read in the code of release 26.12.0, not run in a van.

## Tell the customer
Your reps sell for cash from the van with no signal, for up to 24 hours after the till last connected, and the sales reach head office when they are back in range; account sales, returns and expenses wait for a connection.
