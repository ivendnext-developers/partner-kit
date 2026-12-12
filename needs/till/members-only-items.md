---
id: members-only-items
title: Members-only items refused for a customer who is not a member
area: till
topic: limits-on-a-sale
asks: Some items or item groups may be sold only to members, and the till refuses the sale otherwise
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/rule_guard.md
sample: samples/s18_rule_guard
request: -
verified: carried 2026-12-12 from sample S18's README · not re-run
---
## What you build
A check before payment: at Pay, the retailer's server asks your service, which refuses a sale holding a members-only item for a customer who is not a member, in its own words. The retailer writes the rules in Desk: a members-only item, a members-only item group, a member customer group, or *Ask for ID at or above* an amount. Start from sample S18.

## Limits
- If your service is down, the sale goes on and is flagged on *Sales to review*, unless the retailer sets *When the service is down* to refuse.
- The service reads the switched-on rules and keeps them a minute, so a change takes up to a minute.

## Tell the customer
At Pay the till stops a sale that holds a members-only item for a customer who is not a member, and the retailer sets the rules in Desk.
