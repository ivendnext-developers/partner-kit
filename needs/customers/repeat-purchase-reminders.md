---
id: repeat-purchase-reminders
title: Remind customers when an item they buy on a cycle is due again
area: customers
topic: history-and-crm
asks: Each store sees which customers are due to buy their monthly medicine or contact lenses again, and the customers who agreed get a reminder that names no item
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/repeat_reminders.md
sample: samples/s78_repeat_reminders
request: -
verified: 2026-12-16 · laptop (37 tests, every canary RED) · our test bench, v16 (till sales of a repeat item to five customers and a walk-in: records Due by the date, one reminder each on the channel consented with the store's name, a withdrawn and an absent consent left on the list, a whole return closed, staff fenced to their store take Done, a new sale moves it back)
---
## What you build
A number on Item, how many days one unit lasts, and one record per customer and item, your manifest's own, kept by a service every hour from the till's sales: *Waiting*, *Due* a few days before the date, *Done* (the staff's own workflow step), *Closed* when it lapses or is returned. One reminder per customer a day, on the channels the customer agreed to in Consent, carrying no item; the retailer's own Notification sends it.

## Limits
- Only the till's sales are read; a sale in Desk or on a web store is not.
- Two sales of the item to one customer on one day count the later one's units.
- The app never messages the customer itself: the retailer's Notification or WhatsApp app does.

## Tell the customer
If you agree, we send you a short reminder when your regular items are due again, naming the store and never the item; you can withdraw at any time.
