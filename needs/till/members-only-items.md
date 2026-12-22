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
verified: read 2026-12-22 · the App library's Members-only check before payment card and manifest (1.1.4); not run on a site
---
## What you build
A check before payment: at Pay, the retailer's server asks your service, which refuses a sale holding a members-only item for a customer who is not a member, in its own words. The retailer writes the rules in Desk: a members-only item, a members-only item group, a member customer group, or *Ask for ID at or above* an amount. Start from sample S18.

## Limits
- With our listed app a sale is refused while its service does not answer, so an outage never sells a members-only item but stops the till's sales until it is back; offline, the till refuses the same way. A service of your own chooses in its manifest: refuse, or let the sale go on and flag it on *Sales to review*.
- The service reads the switched-on rules and keeps them a minute, so a change takes up to a minute.

## Tell the customer
At Pay the till stops a sale that holds a members-only item for a customer who is not a member, and the retailer sets the rules in Desk. If the checking service is unavailable, the till cannot take payment until it returns.
