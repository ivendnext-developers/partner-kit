---
id: prescriptions-register
title: The prescriptions register, for the pharmacist
area: documents
topic: own-records-and-fields
asks: A register of every prescription dispensed, day by day, with patient, prescriber, medicine and directions, for the pharmacist and the inspector
status: ready-with-limits
door: manifest
blocked-by: -
recipe: none
sample: samples/s39_pharmacy_counter
request: -
related: prescription-before-payment, controlled-drug-register
verified: read 2026-12-14 · S39 0.3.1's manifest (the report *Prescriptions register* on its dispensing records) and README; not run on a site · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
Our app *Pharmacy counter rules* (the sample S39) writes a dispensing record for each prescription sold at the dispensary's till, and its report *Prescriptions register* lists them in order: the day, the patient, the prescriber, the medicine and its directions, the pharmacist, the prescription and whether it was dispensed. Printed or exported from iVendNext Desk like any report.

## Limits
- It lists prescription sales only; a controlled drug's running register is the card *controlled-drug-register*.
- Only the app's pharmacists open it.
- A sale booked outside the till (the API, the Desk form) is refused, so every sale on the register was rung at a till.
- A sale abandoned at Pay (*Released* once its day closes) or a prescription returned drops off the list.
- A country's own printed book layout (Kenya's Prescription Book, Mexico's control book) is a print format the retailer or a partner lays out; the app fills the fields it asks for.
- Not run on a site.

## Tell the customer
Every prescription dispensed at the dispensary's till is entered in a prescriptions register, in order, with the patient, prescriber, medicine, directions and pharmacist, ready to print for the inspector.
