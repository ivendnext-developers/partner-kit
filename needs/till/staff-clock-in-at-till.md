---
id: staff-clock-in-at-till
title: Staff clock in and out at the till, for payroll
area: till
topic: till-screen
asks: Staff clock in and out at the till, and payroll reads the hours
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: read 2026-12-13 · the till's code in the December release; not run on a site
---
## What you build
The till's time clock, on its *Me* screen: each person signed in at the till clocks their own start and end, and each shift's hours are a record a payroll provider reads over the API with the *iVendNext POS Payroll* role.

## Limits
- Each person clocks only their own hours, after signing in, and needs a connection.
- Times are in the site's one time zone: a store in another zone reads shifted, and a shift across a daylight-saving change counts an hour long or short.
- A shift open more than 16 hours is marked for a manager to correct in iVendNext Desk.
- Nothing is sent to payroll by itself: the payroll provider reads the hours.

## Tell the customer
Staff clock in and out at the till, and your payroll provider reads the hours from iVendNext over the API.
