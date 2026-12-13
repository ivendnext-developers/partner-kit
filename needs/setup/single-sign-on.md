---
id: single-sign-on
title: Staff sign in with the company's own directory
area: setup
topic: roles-and-data-rules
asks: Staff sign in with our own directory and a second factor
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the framework's code in the December release; not run on a site
---
## What you build
In iVendNext Desk, back-office sign-in by OpenID (Office 365, Keycloak or another provider) or LDAP, with two-factor sign-in.

## Limits
- SAML is not offered.
- Cashiers sign in to the till with their own PIN, badge or password; an account with two-factor sign-in cannot use the PIN.
- The directory's sign-in on the till: not run.

## Tell the customer
Back-office staff sign in with your company directory, by OpenID or LDAP (no SAML); cashiers use their till PIN or badge.
