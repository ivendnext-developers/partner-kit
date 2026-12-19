---
id: tax-free-forms-from-a-refund-operator
title: A refund operator's tax-free form issued from the sale
area: integrations
topic: outside-systems
asks: A visitor from abroad gets the refund operator's tax-free form from the sale, with nothing typed twice
status: ready-with-limits
door: partner-page
blocked-by: -
recipe: recipes/partner_page.md
sample: none
request: -
related: what-a-sale-earned, duty-free-allowance-and-boarding-pass
verified: read 2026-12-19 · the till's page, earn and event feed code on development, and release 26.12.0's till; not run on a site
---
## What you build
The refund operator's app, a partner's build: a till key opens the operator's page on the sale, where the cashier scans the visitor's passport into the operator's own system and the operator makes the form. After Pay, a service on extension point `earn` shows the form's number and prints it on the receipt. On the event feed, a return of a sale with a form tells the operator to void or reduce it.

## Limits
- The page gets the sale's lines without prices: the form's amounts come at `earn`.
- `earn` is from release 27.1.0. On a site on 26.12.0 the amounts come from the sale on the event feed after Pay, the page may write the form's number into a sale detail, and the receipt does not print it.
- A receipt printed before `earn` answers lacks the form's number; a reprint carries it.
- `earn` is asked on every booked sale at the stores it serves, not only sales with a form: the service receives each sale's customer, sale details, lines and totals, and answers *none* at once when the sale has no form. Say so in the consent.
- It waits at most 5 seconds (10 for every app on one sale): make the form on the page, and only confirm it at `earn`.
- The passport stays in the operator's system: never in a sale detail, the customer record, the page's answer or the receipt.
- The page opens from a Desk sale too only when it is not limited to POS Profiles.
- The app's user reads sales at every store, with no User Permissions.
- Each country's scheme and the refund itself are the operator's.

## Tell the customer
The cashier issues the refund operator's tax-free form from the sale, with nothing retyped, and the passport never enters iVendNext.
