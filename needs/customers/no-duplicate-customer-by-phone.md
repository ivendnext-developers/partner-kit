---
id: no-duplicate-customer-by-phone
title: No second customer with the same phone number
area: customers
topic: customer-records
asks: A cashier creating a customer whose mobile number is already on another one gets the existing customer, not a duplicate
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/save_rules.md
sample: none
request: -
answer: standard
verified: run on a sandbox 2026-12-27 · release 26.12.0 (POS 3.0.0.791) through the till's own calls: a new customer typed with a number already on a customer got that customer, also with the number punctuated another way; the same number without its country code, or with 00 in front, made a second customer; with two customers on one number the till listed both, and a new one could still be made. Read in the code: the leading 0, the e-mail match and offline
related: unique-across-records
---
## What you build
At the till, nothing: when the cashier adds a new customer, a phone number already on an enabled customer attaches that customer instead of making a second one. The till compares digits only, reading a leading 0 with your site's dialling code (on a UAE site, 0501234567 is +971 50 123 4567), and looks in both the till's *Phone Number* and Desk's *Mobile No*. Online it also matches a known e-mail. For customers made in Desk, by an import or over the API, add save rules of kind *unique across* on the customer's *Mobile No* and on its *Phone Number* (card unique-across-records), and a *pattern* rule of shape *international number* if every number must be written the same way.

## Limits
- A save rule compares the number as written, in one field: 0501234567 and +971501234567 are two values to it, and a number in *Mobile No* is not compared with one in *Phone Number*. Use the pattern rule, so every number is written the one way.
- A disabled customer still holds its number for the save rule, while the till skips it when matching: with a rule on *Phone Number*, the till's new customer with that number is then refused.
- Offline, the till matches by phone only, and attaches the customer only when the name agrees too; otherwise the sale stays on the walk-in, with a note that names the matches.
- A number written with 00 in front, or without its country code where the stored one has it, is not matched: a second customer is made.
- Two people sharing one number: the till attaches the customer changed most recently, says how many have the number and lists them, up to six. The cashier picks another, or presses *Create new customer* (online only). A *unique across* save rule on that number still refuses the new one. (The save rules on this card were read, not tried.)

## Tell the customer
The till finds a returning customer by the phone number, typed as it was saved, so they are not created again; a number typed without its country code can make a second record. With the save rules set, the back office refuses a second customer with the same number written the same way.
