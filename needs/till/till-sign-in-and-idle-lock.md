---
id: till-sign-in-and-idle-lock
title: Signing in to the till with an ID and PIN, a badge or a password, and the idle lock
area: till
topic: till-screen
asks: Each person signs in with their own ID and PIN or a staff badge, and the till locks itself when nobody uses it
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: single-sign-on, staff-clock-in-at-till
verified: read 2026-12-13 · the help site's *Signing In* and the till's sign-in, badge, lock and device code in the December release; not run on a site
---
## What you build
Nothing to build. A person's Associate ID is the user name on their User in Desk; they set their own six-digit PIN on the till, and the password route is always there. For badges, tick *Allow Login using QR Code* in System Settings, then issue each badge from *Retail Badge Credential* in Desk (*Mint badge*, an expiry date, printed as a QR code or a barcode); the till reads it with its camera or a connected scanner. After 15 minutes untouched the till locks and signs the person out; the sale waits, and their PIN alone opens it again, or *Not you?* hands the till to someone else.

## Limits
- The 15 minutes is fixed in the till: no setting changes it.
- One register is signed in on one device at a time, but one person may be signed in on a counter till and a handheld at once. A colleague who takes over the register, or a manager who frees it, signs the first device out.
- A badge is a QR code or a Code 128 barcode, never a magnetic stripe or a contactless card. The camera needs a secure (HTTPS) address.
- PIN sign-in on a device needs one connected sign-in there first. The built-in Administrator, and an account with two-factor sign-in, use the password.
- Revoking a badge clears the person's PIN too; they set a new one at their next sign-in.
- Not run on a site.

## Tell the customer
Each person signs in to the till with their Associate ID and PIN, a printed staff badge or their password, and a till left untouched for 15 minutes locks itself, keeping the sale for when they come back.
