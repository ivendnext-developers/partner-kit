---
id: rung-on-a-phone-paid-at-a-till
title: Rung on a phone, paid in cash at a till
area: till
topic: payment
asks: Queue busting (line busting): staff ring the sale on the floor on a phone or handheld and the customer pays cash at the counter
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: hold-and-recall-a-sale, till-on-phone-tablet-counter
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791) and the help site's *Cash and Card*; run on a sandbox: a sale sent to a till at another store was refused; the whole journey was not run on a site
---
## What you build
A setting: *Enable Suspend / Recall Transactions* on in Retail Setting. Then on a phone or tablet with no cash drawer the cashier sends the sale to a till. It waits there as a held sale, and the person at that till opens it and takes the payment. A slip prints if the store has set one up.

## Limits
- Only a till with a drawer at the same store takes it: the cashier cannot send to another store's till (*Pick a till here*).
- The sale carries no payment until the till takes it: a card part taken on the phone cannot travel with it.
- A sale with delivery or collection lines cannot be sent; ring it on the till that will take the money.
- Where the store asks for a reason to hold a sale, the cashier gives one first.
- With *Scan every line before Hold* on, each line that was typed or picked must be scanned before it is sent.

## Tell the customer
Your staff ring the basket beside the customer, and a customer who wants to pay cash finishes at a till in the same store without anything being rung twice.
