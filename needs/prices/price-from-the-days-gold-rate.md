---
id: price-from-the-days-gold-rate
title: Gold priced from the day's gold rate, weight and making charge
area: prices
topic: price-lists
asks: Price each gold piece from today's gold rate, its weight and its making charge, in every store
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/gold_rate.md
sample: samples/s91_gold_rate
request: -
related: derived-price-list, items-with-no-price, no-placeholder-price
verified: 2026-12-24 · laptop (94 tests, 73 of 73 canaries RED; the module's 21 cases on both hosts) · our test bench, v16 (the module on the server and on an offline till; each price beside the till's own on two releases' price choice; 2,000 items on three lists; returns, orders, layaways, quotations and parked sales after a rate change; the service down; the workflow changed three ways)
---
## What you build
Someone at head office types the day's rate per gram for each purity (24K, 22K, 18K) and confirms it. Before that they see the last rate beside each new one and how many items it reprices, and a rate far from the last one is stopped. Your service then writes each gold item's price for that day only: rate × weight + making charge, rounded as the retailer chose, on every price list they name. Stores ring it at once, and an offline till rings it from its next contact.

At Pay, a gold line that is not at today's price is refused with what to do next: a sale parked yesterday, an old quotation, a price from another list. A line with no price at all is refused too, also on an offline till, by a small check module that we certify.

The same shape prices anything that follows a daily figure: silver, cable by its copper, fish at the auction price.

## Limits
- One weight and one making charge an item: coins, bars and pieces made to a standard weight, not jewelry weighed piece by piece.
- One rate a day for every store, in one currency. One tax for the piece.
- Gold sells only on a day with a confirmed rate. Add the next day's rate the evening before when nobody is in.
- A sale rung offline, or while the service is not answering, is not checked against today's price. It is flagged for review.
- From the install, a line with no price is refused at every till with the check on. A free extra needs a price and a full discount.

## Tell the customer
You type the gold rate once each morning and confirm it. Every gold item in every store is then priced for that day by its weight and making charge, and a connected till sells it at no other price.
