---
id: customer-history-on-till
title: A customer's recent visits on the till
area: customers
topic: history-and-crm
asks: A customer's shopping history or trend on the till: recent visits, the store, who served and the discount on each
status: ready-with-limits
door: partner-page
blocked-by: -
recipe: recipes/customer_history_page.md
sample: samples/s28_merge_and_history
request: -
verified: run on a sandbox 2026-10-16 · POS 2.0.0.648 · the sample's page with the context the retailer signed in Desk; the till's own customer card and its sale view run 2026-12-30 · release 26.12.0 (POS 3.0.0.791); not run: the page's till key and card (no till sign-in)
---
## What you build
**Look at what ships first:** the till's customer card and the sale opened from it (the card *past-sales-by-phone*) show the visits, the store and who served.

**For the discount on each line, or a trend of your own:** a partner page, opened by a till key with the customer on the sale (in Desk, it opens only at an address that names the customer); your server reads the sales over the record API and shows who served and the discount on each.

## Limits
- The till's own customer card shows: name, phone, e-mail, member since, credit limit and balance, lifetime spend, visits, what they buy, loyalty and the last 10 sales, each with its number, first item, store, amount, whether a return and its mode.
- A sale opened from it shows its date, who served, its items, how it was paid and a discount on the whole sale, not the discount on one line: your page adds that, read from the sale records (run on a sandbox).
- The sales come from till sales and non-consolidated Desk sales; an opening invoice (a balance from the old system) is no visit; the day's roll-up invoice is skipped, or each sale shows twice (Desk sales and a hand-made roll-up run on a sandbox; till sales and a roll-up made by a till's closing: laptop only).
- Online only; the cashier presses the key; a customer and an item must be on the sale. A default walk-in customer on every sale opens the page for the walk-in.
- The app's key reads every sale and every user's full name; the built-in Administrator's name is not readable (run).

## Tell the customer
The till's customer card shows a customer's recent visits, and a sale opened from it shows who served. The discount on each item, or a trend, is an added page opened by a key on the till. Both need a connection.
