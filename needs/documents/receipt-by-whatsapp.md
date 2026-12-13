---
id: receipt-by-whatsapp
title: The receipt sent by e-mail, text message or WhatsApp
area: documents
topic: receipts
asks: Send the customer the receipt on WhatsApp, by e-mail or by text message instead of paper
status: ready-with-limits
door: receipt
blocked-by: -
recipe: contracts/pages/receipt.md
sample: none
request: -
app: ivend_whatsapp = WhatsApp messages
verified: read 2026-12-13 · the help site's *What iVendNext offers a beauty chain* and *a restaurant*, the App library's WhatsApp messages card and the till's code in the December release; not run on a site
---
## What you build
Store settings, no code. On the till's finish screen the cashier picks Print, Email, SMS or WhatsApp. Email is offered unless the POS Profile's Email box is off; the Notification named there writes the mail, else a short summary with the receipt attached. SMS is offered where the site's SMS Settings name a gateway. WhatsApp is offered where the WhatsApp messages app is installed, the POS Profile's WhatsApp box is ticked and a WhatsApp Notification is named there.

## Limits
- WhatsApp needs the WhatsApp messages app with its own sender account (the card *whatsapp-messages-to-customers*); SMS needs an SMS gateway the retailer contracts; e-mail needs the site's outgoing mail and no app.
- The receipt goes to the customer's own e-mail or mobile on file; WhatsApp and SMS use the same mobile. On a walk-in sale the cashier adds the customer first. A contact typed for a customer with none is kept on the customer; one already on file is never changed from the till.
- Offline, the provisional receipt offers Print and *Share…*: the phone's own share sheet sends its text by whatever the device has, WhatsApp, a text or e-mail, from the device's own account. Not run.

## Tell the customer
The cashier sends the receipt by e-mail, text message or WhatsApp to the customer's contact on file, or prints it; WhatsApp needs your own WhatsApp Business account.
