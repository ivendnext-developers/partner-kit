---
id: prescription-before-payment
title: A prescription number before payment
area: till
topic: questions-during-the-sale
asks: A prescription number is required before a prescription item is paid for
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/pharmacy_counter.md
sample: samples/s39_pharmacy_counter
request: -
verified: read 2026-12-22 · the App library's Pharmacy counter card (1.1.11), the help site's pharmacy page and sample S39's README; not run on a site
---
## What you build
Drug schedules, pharmacists and prescriptions as the retailer's own records, and a service that answers the check before payment and the Desk's document checks. A prescription line is paid only against a prescription for this customer, in date for its class, with a fill and quantity left; the fill is reserved when the check answers, so two tills cannot both spend the last one. A pharmacist-only line is paid by a pharmacist whose licence is in date, or at the till it is sent to; a controlled line needs the customer's identity fields; caps per sale and per patient hold; a prescription line, a line that needs an identity field and a line with a cap per patient are never sold to a walk-in customer; dispensed medicine is refused at a return and on a Desk credit note where its schedule does not allow returns.
The prescription number typed in Sale details fills the prescription's date, the prescriber and the prescriber's licence (and address, where it has one); a pharmacist's scan puts the prescription's directions on the line as its Dose, and the dispensing label prints from the line.

## Limits
- Answered when the cashier presses Checkout, not when the line is entered.
- The till cannot ask for the patient's identity when it adds a customer: it is entered on the Desk.
- A sale booked outside the till (the API, the Desk form) is refused: ring it up on a till.
- The install makes the line detail Dose; one the site already has must be active. Keep *Prescription date* shown on the till's Sale details.
- The dose fills once the customer is on the sale, before or after the medicine.
- A POS day left open holds its reserved fills until it closes.
- 10 seconds at most for one pass of a POS Profile's checks; this app takes one per profile.

## Tell the customer
A sale with a prescription item cannot be paid until a pharmacist takes the payment, or passes the sale to a cashier, against a valid prescription for that customer, and the same holds for sales orders, deliveries and invoices on the Desk.
