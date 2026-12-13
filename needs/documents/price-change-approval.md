---
id: price-change-approval
title: A price change approved by someone other than the person who asks
area: documents
topic: approvals
asks: A price change is requested by one person, approved by another, and set on the price list from the day it takes effect
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/approvals_stores.md
sample: none
request: -
app: ivendnext_apr = Price change approvals
related: approval-by-store
verified: read 2026-12-13 · the App library's Price change approvals card; not run on a site
---
## What you build
Our free Price change approvals app. Staff raise a request with the item, the price list, the new price, the reason and the day; it shows the price now, the cost, the margin and the margin change at the last four weeks' sales. An approver approves or rejects it; once approved, the price is set on the list from its day, and the request names the tills still to take it. For a store manager's limit with head office above it, the card *approval-by-store*.

## Limits
- A hosted function of ours reads the customer's requests, items, price lists and prices, tills, stores and quantities sold, and writes the price and the request's figures.
- The roles come empty: give each person one, and no one both Requester and Approver.
- A till "in touch since" means any contact, not proof that it took the price.
- A price for a later day goes on the list at once, dated, so each till takes it before the day.

## Tell the customer
Every price change is asked for, approved by someone else and set on its day, with the margin shown before approval.
