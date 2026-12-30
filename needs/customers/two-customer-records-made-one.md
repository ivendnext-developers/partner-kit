---
id: two-customer-records-made-one
title: Two records of one customer made one
area: customers
topic: customer-records
asks: Merge two records of the same customer (a duplicate or double profile) into one, with their sales and their loyalty points
status: ready-with-limits
answer: standard
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: no-duplicate-customer-by-phone
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791): two members of one programme with 40 and 25 loyalty points became one with 65, seen at the till; in another merge the dropped customer's sale moved to the kept one and still carried the old name
---
## What you build
Nothing to build. In iVendNext Desk open the record to drop, click its title, type the ID of the customer to keep as the new name and tick *Merge with existing*. Its sales, invoices and loyalty points entries move to the customer you keep, and the dropped record is gone.

## Limits
- It cannot be undone. Whoever does it must be able to edit both customers: the store manager's role as shipped may not merge.
- The dropped record's own details (phone, birthday, credit limit) are not copied: write them on the kept one first.
- Loyalty points add up inside one programme only: if the kept customer is not a member, the balance shows 0. The level is not worked out again by the merge.
- Refused when the two have ledger entries in different currencies.
- Past sales keep the customer's name as it was printed.
- Stopping duplicates at the till is the card *no-duplicate-customer-by-phone*.

## Tell the customer
A duplicate customer is merged into the right one in the back office, with its sales; loyalty points carry over when both are in the same programme. A merge cannot be undone.
