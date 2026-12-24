---
id: only-named-people-buy-on-account
title: Only named people buy on a customer's account
area: customers
topic: customer-records
asks: An account customer sends a list of its staff or crew, and only they may buy on its account, up to a last day and a largest sale
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/required_sale_details.md
sample: samples/s50_required_sale_details
request: -
related: account-customers-and-credit-limits, required-sale-details-for-some-customers
verified: run on our test bench 2026-12-24 · a list for each customer, by name or number, a last day and a largest sale; anyone else keeps cash and cards and loses On Account
---
## What you build
A record for each account customer with the people who may buy on it, and a service that answers the check before payment with `exclude_tenders`: every payment method of type *On Account* that the till offers, unless the buyer typed in a sale detail is on that customer's list. The clerk pastes the list from Excel.

## Limits
- It checks the name on the sale; the cashier checks the person's card.
- The largest sale is for one sale, not one day.
- When the service does not answer, the sale goes on and is flagged, unless the retailer sets the check to refuse.
- Refunds, a Sales Invoice made in Desk and an order billed later are not checked.
- People who are customers themselves, whose employer pays: a [third-party payer](../../recipes/third_party_payer.md) instead.

## Tell the customer
Send us your list. Only the people on it can buy on your account; anyone else can still pay by cash or card.
