---
id: remind-customers-of-a-layaway-payment
title: A reminder before a layaway payment is due
area: customers
topic: history-and-crm
asks: Remind a customer a few days before a layaway payment is due
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: layaway-and-special-orders, repeat-purchase-reminders
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791): the alert, 8 days before, picked the one payment due that day; its condition passed over a paid deposit and a cancelled plan
---
## What you build
No app: a notification in iVendNext Desk on the layaway's payment rows (*Retail Layaway Schedule*), so many days before each *Due date*. The row holds no e-mail address, so the address (in *CC*) and the condition are short expressions a partner writes. The condition leaves out what is paid and any plan that is not *Active*. Word it with no amount: *A payment on your layaway at ⟨store⟩ is due by ⟨date⟩.*

## Limits
- E-mail on release 26.12.0. A text message before the last payment, and a report *Layaway payments due* for the store to ring from, come with release 27.1.0. No text message before each payment of a longer plan.
- The condition compares what the plan's order has received with what is due by that date. The payment row's own *Paid* mark is not enough: a payment taken in Desk does not set it.
- A bank transfer counts once it is booked against the plan's order.
- A customer with no e-mail address gets nothing: most customers made at the till have a phone number only.
- The condition is refused at run time if it adds rows up with `sum()`: ask the database for the total.
- The mail was not sent, and the plan tried had a customer with no address: send it to yourself first, on a plan with one payment paid and one open.

## Tell the customer
Customers with an e-mail address on record can be reminded a few days before each layaway payment is due; those who have paid get none. It is set up and tried on your site first.
