---
id: liquor-excise-returns
title: Liquor excise returns
area: documents
topic: own-records-and-fields
asks: A liquor store's excise return figures, volume and pure alcohol per duty class, per store and period, from its own stock, kept as filed
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/liquor_excise_returns.md
sample: samples/s62_liquor_excise_returns
request: -
verified: 2026-12-23 · our test bench: an area manager's check added before the filing and a state after it, in the workflow's form, every figure worked by hand (a late receipt and a sale while a return waits, two stores, the next period) · 2026-12-22 · our test bench (thirteen kinds of month end, each return filed at the figures worked by hand: a late receipt, a count, a till day closed late, a closing of 50 sales queued, failed and put right, an order handed over and one waiting) · 2026-10-31 · bench
---
## What you build
A duty class as your manifest's own record type, and three fields on Item: the item's class, its millilitres per stock unit and its strength. A return per store and period with a Desk button whose service reads the store's own stock ledger with the list API's sums: each item's balance at both ends of the period, and the period's movements by kind. It writes twelve lines per duty class, from the opening stock through what came in, what went out and what counts changed to the closing stock, each in units, volume and pure alcohol. A return's store, period and unit are set once. A second button, the Stock Manager's, works the return out again and files it only when nothing changed since and every till closing of the period has posted; a save rule then keeps its figures as filed. The retailer can add a step of their own before the filing, such as an area manager's check: the button then files from that step, and sends a return whose figures changed since back to a draft.

## Limits
- The figures are the books as they stand when the return is filed; a till sync or a back-dated entry after that changes the next return's opening, never a filed one.
- One store and one period a press; a store with very many liquor items can run out of the press's time.
- The authority's own form, codes, duty rates and an electronic filing are a version of your own, built on these figures.

## Tell the customer
Your excise return's volumes and pure alcohol per duty class come from your own stock, split the way the authority asks, and stay as you filed them.
