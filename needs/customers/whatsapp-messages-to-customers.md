---
id: whatsapp-messages-to-customers
title: Order confirmations, receipts, reminders and campaigns sent on WhatsApp
area: customers
topic: history-and-crm
asks: Send our customers order confirmations, receipts and payment reminders on WhatsApp, and campaigns
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
app: ivend_whatsapp = WhatsApp messages
related: receipt-by-whatsapp
verified: read 2026-12-13 · the App library's WhatsApp messages card; not run on a site
---
## What you build
Our WhatsApp messages app, an App library app sold by key. A rule sends a template when a sale or an order is saved; campaigns go to a list of customers from the back office; customers' replies are kept in iVendNext. The till's receipt on WhatsApp uses the same app (the card *receipt-by-whatsapp*).

## Limits
- Needs the customer's own WhatsApp Business account with Meta, or a WASender subscription.
- A template can be sent only once Meta has approved it.
- Messages go to Meta, or to WASender, at the addresses the customer enters.

## Tell the customer
Your customers get order confirmations, receipts and reminders on WhatsApp from your own business account, and you send campaigns from the back office.
