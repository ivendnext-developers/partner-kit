---
id: till-fields-shown-renamed-hidden
title: The retailer's own fields on the till, renamed or hidden
area: till
topic: till-screen
asks: Show our own fields on the till, call them by our words, hide the ones we never use
status: ready-with-limits
door: field-rules
blocked-by: -
recipe: recipes/field_rules.md
sample: samples/s21_field_rules
request: -
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791): three more item fields, three more customer fields and four actions (hide, relabel, require, show), as the recipe says; not run on a site
popular: yes
---
## What you build
Field rules per till theme: hide a field, call it by the retailer's word, or show up to three more item and three more customer fields, offline too. It is data: no code runs.

## Limits
- Up to three more item fields and three more customer fields; the field rules page lists which fields.

## Tell the customer
The till shows your fields in your words and hides what you never use, within the listed fields.
