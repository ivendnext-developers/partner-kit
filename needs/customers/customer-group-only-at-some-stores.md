---
id: customer-group-only-at-some-stores
title: Some customers may buy only at some stores
area: customers
topic: customer-records
asks: Trade customers buy only at the trade counter, account customers only at the store that keeps their account, staff only at the staff store
status: ready-with-limits
door: capture-on-event
blocked-by: -
recipe: recipes/customers_by_store.md
sample: samples/s47_customers_by_store
request: -
related: question-on-existing-customer, account-customers-and-credit-limits
verified: the kit sample S47 on the programme's test bench 2026-10-23 (allow, refuse, a group's parent's rule, the payment held until the answer); read 2026-12-14 · its README and the help site's *What iVendNext offers a hardware chain*; read 2026-12-30: the README and the capture contract
---
## What you build
Our app *Customers by store* (the sample S47): one rule per customer group, naming the stores or POS Profiles where that group may buy, and the words the cashier reads. When the cashier puts a customer on a sale at another store, the till takes the customer off the sale with that reason. The retailer keeps the rules in iVendNext Desk.

## Limits
- The store's walk-in customer is never checked: someone sold as a walk-in buys anywhere.
- Offline the app is not asked: the sale goes on and is flagged when it syncs.
- One app answers the customer check on a POS Profile: a loyalty app that asks for a code at the same moment needs its own stores.
- A rule per customer, rather than per group, needs a field you add to Customer.

## Tell the customer
Each customer group can be kept to its own stores: a trade customer picked at a store that is not a trade counter is taken off the sale, with your words telling the cashier why.
