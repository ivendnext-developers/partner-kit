---
id: find-a-medicine-by-generic-or-maker
title: A medicine found by its generic name or its maker
area: till
topic: till-screen
asks: The cashier finds a medicine by its generic name or its maker, not only by its brand
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: prescription-before-payment
verified: read 2026-12-27 · release 26.12.0's code (POS 3.0.0.791); not run on a site
---
## What you build
Nothing to build: write the generic name and the maker in each item's *Description*. The till's search reads an item's code, name and description from three letters typed, so either word finds it.

## Limits
- The till's search list can take another item field (the *Search Sequence* of the *Input Control* record), but every update of the site puts that list back as shipped. Do not rely on it.
- With no connection the till searches the code and the name only.
- No field for a generic name ships; *Brand* does. The till does not suggest a substitute.
- Read in the code of release 26.12.0, not run.

## Tell the customer
Staff type a generic name or a maker and a connected till lists the matching medicines, once those words are on each item's description.
