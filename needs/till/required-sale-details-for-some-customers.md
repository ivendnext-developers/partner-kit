---
id: required-sale-details-for-some-customers
title: Sale details some customers must give before paying
area: till
topic: payment
asks: An account customer's purchase order number, an insured patient's policy number or a contractor's project required at Checkout, and nothing asked of other customers
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/required_sale_details.md
sample: samples/s50_required_sale_details
request: -
verified: run on our test bench 2026-10-24 · a rule per customer group refusing Checkout while a needed sale detail is empty, a group taking the rule above it, a rule held only at its POS Profiles
popular: yes
---
## What you build
A rule record per customer group naming the sale details it needs (Sale Attribute) and, optionally, the POS Profiles it holds on, and a service that answers the check before payment with `refuse` and the retailer's words while one of them is empty. A group with no rule takes the rule of the nearest group above it.

## Limits
- Answered when the cashier presses Checkout, not when the customer is chosen.
- The detail must be filled, not checked: its shape is the Sale Attribute's own pattern.
- The sale's details only, not a line's.
- Refunds are not judged. An exchange's new items are, as a sale, except an exchange rung without its sale when nothing is owed.
- A detail switched off, or hidden by a field rule, cannot be filled at the till.
- An exchange, a sale made from a quote, an order from a quote and an order change each draw a *Sale details* row after a refusal.
- A group's own rule replaces the rule above it entirely.
- Offline sales are flagged when they reach iVendNext, never refused.

## Tell the customer
At Checkout the till asks for the details your rule needs for that customer's group, in your words; other customers are never asked.
