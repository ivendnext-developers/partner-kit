---
id: returned-goods-checked-by-app
title: Returned goods listed with their return and reason, checked and sent on in one press
area: stock
topic: moves-and-orders
asks: Inspection findings and a disposition recorded for each return, with the stock movement made from it and linked to the return
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/returned_goods.md
sample: samples/s88_returned_goods
request: -
related: returns-store-checked-and-sent-on, return-disposition, reason-codes, write-off-damaged-stock
verified: 2026-12-24 · laptop (98 tests, 51 of 51 canaries RED) · our test bench, v16 (returns with and without a receipt, a set, serial numbers, a case, a weighed item; lots moved in by hand; a draft the site refuses; the count after a draft is deleted, lowered, canceled and amended; two presses at once; posting at the close; a step of the retailer's own before and after *Sent on*; among a million till sales a press in 3 seconds)
---
## What you build
Your manifest adds a *Returned goods sheet* for each returns store and a field on Stock Entry that names it. Your service lists the pieces the store holds, each with the return it came from and the cashier's reason. The person who checks picks an outcome (back to the shelf, repair, back to the supplier, write off) and what they found, and presses **Send on**. Your service drafts one stock entry for each store the goods go to and one write-off; a person submits them. What nobody has looked at stays on the next sheet.

## Limits
- The app drafts; it never submits. Until a person submits the entry, the goods count in the returns store.
- Two like pieces with no serial number cannot be told apart, so the return beside one may be the other's.
- The customer's reason is there only where the till asks for one: two ticks on Retail Setting, both off at first.
- From release 27.1.0 only what the cashier marks *Not for sale* is listed, unless the till's profile starts every return that way.
- A return to the supplier is still booked by the buyer in Desk, against the receipt.
- Up to 200 rows that nobody has worked on are listed, the newest first.

## Tell the customer
Goods brought back wait on one list with their return and, where the till asks for it, the customer's reason. Your staff say what they found and where each piece goes, and one press prepares the stock entries for them to submit.
