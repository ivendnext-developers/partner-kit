---
id: forecast-and-suggested-orders
title: Reorder levels worked out from each store's sales, with requests drafted for review
area: stock
topic: alerts-and-reorder
asks: Work out what each store should reorder from what it sells, and draft the requests for us to check
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: low-stock-reminder
verified: read 2026-12-24 · the help site's *Setting up AI agents* and *Approving what agents draft*; not run on a site
---
## What you build
Nothing to code. The report *Reorder Levels by Store* works out each store's levels from its own sales, and a buyer with the right to change items (the *Item Manager* role) accepts them with one button. The AI agent *Replenishment* then drafts a purchase or transfer request each morning for every store where an item has reached its level, and *PO Builder* drafts one purchase order for each supplier once a request is submitted. The administrator switches both agents on in the App library, on the card *AI agents*.

Where the customer sets its own par levels and wants the request raised without a review, no agent is needed: see the card low-stock-reminder.

## Limits
- Every request and order is a draft. A person changes it, submits it or deletes it.
- The agents run on the customer's own account with an AI provider, which bills them for what the agents use. The report uses no AI.
- With the automatic-request setting on in Stock Settings, *Replenishment* drafts nothing: choose one of the two.
- The levels come from the last 90 days of sales, the item's lead time and the days each order should last. The buyer changes them before a season or a big promotion.
- A store with an open draft gets a new one only after that draft is submitted or deleted.

## Tell the customer
iVendNext works out each store's reorder levels from what the store sells and drafts the purchase requests every morning; your buyers check each one and nothing is ordered until they submit it.
