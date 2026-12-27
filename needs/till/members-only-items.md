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
verified: run 2026-12-27 · the App library's Members-only items (1.2.0), on a test site
---
## What you build
A check before payment: at Pay, the retailer's server asks your service, which refuses a sale holding a members-only item for a customer who is not a member, in its own words. The retailer writes the rules in Desk: a members-only item, a members-only item group, a member customer group, or *Ask for ID at or above* an amount. Start from sample S18.

## Limits
- Our listed app comes set to refuse every sale while its service does not answer or the app is not connected, and offline: an outage never sells a members-only item, but stops the till's sales until it is back. The retailer can change *When the service is down* on the check to let sales go on, and *Sales to review* lists them. A service of your own chooses the first setting in its manifest.
- The service reads the switched-on rules and keeps them a minute, so a change takes up to a minute.

## Tell the customer
At Pay the till stops a sale that holds a members-only item for a customer who is not a member, and the retailer sets the rules in Desk. If the checking service is unavailable, the till cannot take payment until it returns, unless the retailer has chosen to let sales go on.
