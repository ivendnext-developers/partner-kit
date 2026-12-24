---
id: returns-store-checked-and-sent-on
title: Returned goods checked, then sent on with what was found
area: stock
topic: moves-and-orders
asks: Reverse logistics: returned goods wait in quarantine in a returns store; someone checks each one, records what they found, and decides to restock or scrap it, repair it or send it to the supplier
status: ready-with-limits
door: configure
blocked-by: -
recipe: guide/04_configure_first.md
sample: none
request: -
related: returned-goods-checked-by-app, return-disposition, return-to-supplier-on-handheld, write-off-damaged-stock, reason-codes
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791), for the returns store, the stock entry and *Stock Ageing*; the set-up as a whole not run on a site
---
## What you build
Settings in iVendNext Desk, about half a day a retailer:
1. **Returns land in one store.** Each till's profile names a returns store (the card *return-disposition*).
2. **What was found is recorded.** The administrator adds two fields to the rows of the Stock Entry: *Finding* (a list of the retailer's own words, such as *As new*, *Faulty*, *Opened*) and *Return number*.
3. **What waits, and since when,** is *Stock Ageing* filtered on the returns store.
4. **Each piece is sent on** with a stock entry that carries the finding: a transfer back to the shelf or to a repair store, or an issue for waste.
5. **A saved report** on the two fields lists what was found and where it went.

## Limits
- Right for a store with a few returns a week. The person types each item, looks up the return and its reason, and makes each entry; for a store with returns every day, see the card *returned-goods-checked-by-app*.
- Nothing links a waiting piece to its return: *Stock Ageing* shows items, quantities and days, and *Return number* is typed by hand.
- The two fields are filled in Desk: Handheld's moves do not ask for them.
- Goods going back to the supplier are booked as a return against their receipt, not as a stock entry (the card *return-to-supplier-on-handheld*).

## Tell the customer
For stores with only a few returns a week, staff check returns in a separate store and record what they found on each transfer or write-off (not on returns to the supplier). The list of what is waiting shows items and days, not which return they came from. For returns every day, the app *Returned goods check* lists each piece with its return.
