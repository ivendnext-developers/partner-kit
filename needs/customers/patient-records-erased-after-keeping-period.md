---
id: patient-records-erased-after-keeping-period
title: Patient records erased after the keeping period
area: customers
topic: customer-records
asks: Erase a patient's records once the period the pharmacy law sets has passed since their last prescription or visit
status: ready-with-limits
door: manifest
blocked-by: -
recipe: none
sample: samples/s39_pharmacy_counter
request: -
related: personal-data-erased-on-request, customer-consent
verified: read 2026-12-14 · S39 0.3.1's README and manifest (the keeping period setting and the erasure record); not run on a site
---
## What you build
Our app *Pharmacy counter rules* (the sample S39): set *Keep a patient's records for (years)* to the longest period the pharmacy law sets for a prescription or a register. On an erasure record the Records Officer presses *List patients due* (the period counted from each patient's newest prescription, dispensing or change to their record), then *Erase these patients*, a batch at a time, typing the destruction record (the minutes, the inspector present); it keeps who erased them, when and under which period. A patient's dispensings, prescriptions and patient record are erased; the customer record and the sales stay.

## Limits
- A person presses it: nothing is erased on its own, so the Records Officer runs the list on a schedule the pharmacy keeps. A patient with a newer record, or whose details have moved, is kept, with the reason on the row.
- After an erasure, a System Manager also deletes the copies iVendNext Desk keeps in *Deleted Documents*.
- Erasing on a person's request is the card *personal-data-erased-on-request*.
- Not run on a site.

## Tell the customer
Once the period your pharmacy law sets has passed, your records officer lists the patients who are due and erases their prescriptions and dispensings, with a record of who erased them and when; the sales stay, and a system manager then clears the deleted copies.
