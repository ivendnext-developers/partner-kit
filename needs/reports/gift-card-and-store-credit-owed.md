---
id: gift-card-and-store-credit-owed
title: What is still owed on gift cards and store credit, by store
area: reports
topic: reports-and-bi
asks: One figure for finance of what customers can still spend on our gift cards and store credit, by store and market
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: sell-and-top-up-gift-cards, refund-to-store-credit, loyalty-liability
verified: run on our test bench 2026-12-16 · POS 2.1.0.0 on v16 · stand-in gift cards and store credit (made directly, not sold at the till) at two stores, one expired; finance could not read them before the grant; the saved report gave each store's balance owed, expired cards left out, equal to the cards' own balances
---
## What you build
Nothing to build. Store credit is kept on a gift card too (*Use as Store Credit*), so one list holds both. Two steps in Desk:
1. Role Permissions Manager: give finance's role (for example Accounts Manager) *Read* on **Gift Card**. Out of the box only System Manager and the retail roles read it.
2. In the Gift Card list, filter *Expired* = No and *Balance* above 0, group by *Warehouse* (the store that issued the card) with the sum of *Balance*, and save the report view (**Save As**).

## Limits
- By issuing store, not by where the card will be spent. For a market, add up its stores, or filter the list by them.
- A card issued with no store shows on a row of its own.
- It is the cards' own balances, not reconciled with the accounts: expired cards are left out, so it will not tie to a gift card account that still holds them.
- The balance is today's; the *Gift Card Ledger* report (System Manager, unless you add finance's role to it) shows each card's movements.
- A deposit paid on an order or a layaway is not on a card: it is in the customer's account, in the receivables reports.

## Tell the customer
Finance reads one list of what customers can still spend on gift cards and store credit, by store, from the cards themselves, with no app to install.
