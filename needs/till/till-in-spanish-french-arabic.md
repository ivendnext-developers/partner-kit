---
id: till-in-spanish-french-arabic
title: The till in Spanish, French or Arabic
area: till
topic: till-screen
asks: A multilingual till: each cashier works in their own language, and the receipt prints in the store's
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: receipt-own-lines
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791), its translations, its notes and the help site's *Preferences*; not run on a site
---
## What you build
A setting: each user picks their language in the till's *Preferences*, and the till's screens and messages read in Spanish, French or Arabic (right to left). The receipt never follows the cashier: it prints in the customer's *Print Language*, else the receipt layout's own language, else the site's.

## Limits
- The language applies from the next sign-in, and to that user everywhere, iVendNext Desk included.
- The receipt layouts we ship are set to English: for another language, copy the layout, set the copy's language and name it on the POS Profile. A till whose profile names no layout prints in the site's language.
- Item names, reasons, questions and receipt header lines read as you typed them.
- Another language needs a translation of its own: ask us before you promise one.

## Tell the customer
Your cashiers read the till in English, Spanish, French or Arabic, each in their own. Receipts print in English as shipped; for another language we set up a copy of the layout, and a customer with a print language of their own gets that.
