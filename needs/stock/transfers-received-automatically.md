---
id: transfers-received-automatically
title: A transfer a store forgot to receive, received after some hours
area: stock
topic: moves-and-orders
asks: Stock in transit to a store that nobody has received is confirmed automatically after a period set for each store, in full and with its batches and serial numbers, and the store's manager is told and can say what is missing
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/auto_receive_transfers.md
sample: samples/s98_auto_receive_transfers
request: -
related: stock-in-transit-between-stores, transfers-on-handheld, document-from-its-source
verified: 2026-12-28 · laptop · our test bench, v16
---
## What you build
Three settings on each store (the hours, a first day, who is told) and a service that looks every 15 minutes. It asks the site for the entry Desk's **End Transit** builds, checks that it is exactly what was sent, posts it, and reads it back. Each shipment leaves a record a manager answers: everything arrived, or something is missing.

## Limits
- It needs release 27.1.0.
- Only a shipment sent against a store's stock request: the request is what names the store.
- A shipment somebody has begun to receive is left alone.
- It is left to a person, with why, when its batches were picked in Desk's *Serial and Batch* window, or the store has counted one of its items since.
- Your app can't know whether the goods arrived. It books what was sent and asks a person to check.

## Tell the customer
You choose how long each store has to receive a shipment. If nobody does, iVendNext receives it as it was sent, tells the people you named, and keeps asking until somebody says it all came.
