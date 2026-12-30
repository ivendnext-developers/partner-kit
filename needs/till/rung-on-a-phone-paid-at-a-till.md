---
id: rung-on-a-phone-paid-at-a-till
title: Rung on a phone, paid in cash at a till
area: till
topic: payment
asks: Queue busting (line busting): staff ring the sale on the floor on a phone or handheld and the customer pays cash at the counter
status: ready-with-limits
answer: standard
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: hold-and-recall-a-sale, till-on-phone-tablet-counter
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791), through the till's own calls: a sale of two items rung on a device with no drawer, sent to the till in the same store, opened there and paid in cash as the till's own sale, with nothing left on hold. On 2026-12-27: a till at another store refused (*Pick a till here*)
---
## What you build
A setting: *Enable Suspend / Recall Transactions* on in Retail Setting. Then on a phone or tablet with no cash drawer the cashier sends the sale to a till. It waits there as a held sale, and the person at that till opens it and takes the payment. A slip prints if the store has set one up.

## Limits
- Only a till with a drawer at the same store takes it: the cashier cannot send to another store's till (*Pick a till here*).
- The sale carries no payment until the till takes it: a card part taken on the phone cannot travel with it.
- A sale with delivery or collection lines cannot be sent; ring it on the till that will take the money.
- Where the store asks for a reason to hold a sale, the cashier gives one first.
- With *Scan every line before Hold* on, each line that was typed or picked must be scanned before it is sent.
- The slip printed for the customer to carry was not tried.

## Tell the customer
Your staff ring the basket beside the customer, and a customer who wants to pay cash finishes at a till in the same store without anything being rung twice.
