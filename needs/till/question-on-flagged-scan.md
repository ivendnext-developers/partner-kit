---
id: question-on-flagged-scan
title: A beep and a question when a flagged item is scanned
area: till
topic: questions-during-the-sale
asks: A beep and a yes-or-no question when the cashier scans an item we flagged
status: ready-with-limits
door: capture-on-event
blocked-by: -
recipe: recipes/capture.md
sample: samples/s20_capture
request: -
app: ivendnext_tgr = Till guard rules
verified: run on a sandbox 2026-12-22 · release 26.12.0 (POS 3.0.0.791), our listed app Till guard rules 1.3.4 through the till's own scan call: a ticked item came back with the question set in the app, an item not ticked with none; the beep and the offline answer read in the recipe
---
## What you build
Our listed app Till guard rules (free) asks your question on each item you tick. In an app of your own, your service is asked when an item your filter names is scanned; it answers with a beep and a question, a refusal, or values for the line.

## Limits
- Online, your service answers. Offline, the answer you declared applies to the items ticked at the start of the day.
- Your service may answer a notice instead: the item goes on with no tap and your sentence shows for 8 seconds (`recipes/capture.md`, step 6b). Something that must stop the cashier stays a question.

## Tell the customer
Scanning a flagged item makes the till beep and ask the cashier your question before the line is added.
