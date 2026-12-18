---
id: till-estate-monitor
title: Every till in every store on one list, with an e-mail when sales are at risk
area: reports
topic: scheduled-jobs
asks: Head office sees every till across the stores, which have sales they have not sent, which left their day open and which no one is using, and is told when unsent sales are at risk, as is the store's manager
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/till_monitor.md
sample: samples/s71_till_monitor
request: -
verified: 2026-12-15 · laptop (49 tests, 26 of 26 canaries RED) · our test bench (the listed 0.1 and its update kept; Handheld rows from a stand-in of Handheld's own device record: refused before the read is granted, listed after it on Handheld's 14 days, one e-mail when unsent work goes silent) · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
One record a till device, your manifest's own, that your service works out every 15 minutes from what the till already records: when the device last reached iVendNext, the sales it last reported as not yet sent, the till it is using and that till's store, and the till's day if it is still open. The rows are sorted worst first (unsent sales with no contact, day not closed, unsent sales, no contact, off, OK) and only a row that changed is written. iVendNext's own notification e-mails head office and the store's named person once when a device with unsent sales has had no one signed in for an hour.

## Limits
- A till checks in only while a cashier is signed in, it is not locked and it has a connection: *no contact* is never *down*, so the e-mail goes only when unsent sales are at risk. A till with no connection reports the sales it takes only once it reconnects.
- A device shared by two cashiers reports the last reporter's unsent sales.
- iVendNext Handheld's devices are, once the retailer gives the app's role Read on Handheld Device Trust; a Handheld's unsent count is the one it last reported.
- The e-mail goes to the retailer's own users; a service desk's own address is added in Desk by the retailer.

## Tell the customer
Head office sees every till across the stores on one list, and hears at once when a till has sales it has not sent and no one is signed in to send them; each store manager hears about their own tills.
