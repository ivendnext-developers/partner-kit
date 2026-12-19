---
id: service-and-installation-appointments
title: Fitting and service visits booked for a customer
area: customers
topic: history-and-crm
asks: Book a fitting or a service visit for a customer, give it to a free installer, and never book more visits at once than we have installers
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: salon-booking-software
verified: run on our test bench 2026-12-19 · POS 2.1.0.0 on v16 · settings saved, two overlapping visits given to two installers, a third refused, a visit closed and its hour booked again, as a Sales User; the same code read in release 26.12.0; not run: the reminder e-mail delivered
---
## What you build
Nothing to build. In iVendNext Desk, a System Manager fills **Appointment Booking Settings**: *Appointment Duration (In Minutes)*, one length for every visit; *Number of Concurrent Appointments*, how many visits can run at once (your installers or crews); each installer under *Agents*; and *Notify Via Email* for the reminders. Staff book from the **Appointment** list (CRM): *Scheduled Time*, *Name* and *Email* (typed: nothing fills them from the customer), *Appointment With* Customer and *Party* the customer, **Save**.

Each visit goes to a free installer (the one with the fewest visits that day) and shows in their to-do list and on a calendar event *Appointment with ⟨name⟩*. Closing the visit closes both. A visit that would pass the number at once is refused: *Time slot is not available*.

## Limits
- Whoever books needs a Desk login and the Sales User or Sales Manager role: a cashier who works only in iVendNext POS cannot book, and the till has no booking key.
- Each installer needs a Desk login with a role that opens the Desk (Employee does); the visit is shared with them. When every installer is busy at that hour the visit is saved with nobody on it.
- One diary for the whole company: the length, the number at once and the installers are one set for every store. A visit names no store, crew, item or sale, so a store-limited user sees every store's visits, and the calendar event's title is seen by every Desk user.
- The customer's e-mail is required. With no customer picked, the e-mail finds the customer, or a new Lead is made.
- Fill *Number of Concurrent Appointments*: left empty, no visit is ever refused (read in the code, not run).
- Nothing checks opening hours: a mistyped time saves. *Enable Appointment Scheduling* adds that check, and then needs a holiday list and the opening slots for every day.
- *Notify Via Email* sends every Desk user a morning e-mail listing that day's visits; the visitor gets no reminder. Not run: an e-mail delivered.

## Tell the customer
Store staff book a fitting or a service visit in iVendNext Desk; each visit goes to a free installer's to-do list and calendar, and the company never books more visits at once than it has installers.
