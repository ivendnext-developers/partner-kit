---
id: extend-handheld
title: Your own behaviour inside Handheld
area: stock
topic: handheld-and-scanning
asks: Add our own step or screen to Handheld
status: ready-with-limits
door: partner-page
blocked-by: -
recipe: recipes/partner_page.md
sample: samples/s66_store_tasks
request: -
verified: 2026-12-16 · bench walk (S66's checklist placed on the Handheld, opened under Apps by a device-only colleague at their store, all seven answers written as them)
---
## What you build
A page of your own, placed on the Handheld (`page_placement` *Handheld page*): it is listed under **Apps** on the Handheld's home for the people its roles allow, and opens framed, with the store the person chose there. Your service reads and writes through iVendNext.

## Limits
- From iVendNext release 27.1.0.
- Your page is its own screen, framed under **Apps**: no Handheld screen changes, Handheld calls no key of yours, and it books nothing on your behalf.
- The page needs a connection.
- **Ask us:** a step inside a Handheld screen (receiving, a count, a pick).

## Tell the customer
Your staff open our page on the Handheld under Apps, signed in as themselves, with no back-office login; Handheld's own screens stay as they are.
