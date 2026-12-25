---
id: own-records-in-desk
title: Your own records in iVendNext Desk
area: documents
topic: own-records-and-fields
asks: Keep our own records, such as a warranty register, in iVendNext with their own screens and print formats
status: ready-with-limits
door: manifest
blocked-by: -
recipe: recipes/manifest.md
sample: samples/s2_bins
request: -
app: none
verified: read 2026-12-13 · the till app's manifest check and installer in the December release, and the kit's *Manifests* chapter; not run on a site
---
## What you build
A manifest declares your record types (child tables, multi-select fields and a settings record too), fields on ours, print formats, notifications, reports, number cards, charts, list settings, workflows and a Desk page, with Desk's own screens; a link lists your records on ours.

## Limits
- Your Desk page is not a heading of its own in Desk's menu, and opens for your app's roles and the administrator: the administrator opens it from the App library, and users find it with the search bar. From release 27.1.0 it is also in the *Retail* menu, in the app's group.
- An HTML field and a custom block on your page are refused: both run script in the browser.
- A settings record has no list, report or date notification, and an update cannot turn a record type into one or back: ship a new one.

## Tell the customer
Your records live in iVendNext Desk, with their own screens, lists, reports and print formats.
