---
id: electronic-shelf-labels
title: Electronic shelf labels changed when a price changes
area: prices
topic: price-lists
asks: Electronic shelf labels changed when an approved price or promotion starts
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/connected_app.md
sample: none
request: -
related: price-change-approval
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
An outside app reads price and promotion changes over the API and sends them to the label vendor, each on the day it starts.

## Limits
- A price dated from a later day must be sent when that day starts.
- Item prices are not among the event feed's published events: reading them on a timer, or following them raw: not run.
- The label vendor's confirmation is your app's own.

## Tell the customer
Approved price changes can reach your electronic shelf labels from the day they take effect, through the app that talks to your label vendor.
