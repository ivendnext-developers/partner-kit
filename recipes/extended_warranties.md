# Keep an extended warranty with the unit it covers

A plan sold beside a laptop is an item like any other. The sale knows which laptop it was sold with; two years later, nobody does. This recipe keeps each plan against its unit's serial number, and shows two things you can use elsewhere: how to find which line an option was sold with, and how to follow a unit through returns and exchanges without keeping a history of your own. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s100_extended_warranties/` (*Extended warranties*).

**When to use it.** Your customer sells plans, installation or accessories that belong to one unit, and somebody has to answer for that unit later. Selling the plan is set-up, with no app: [an extended warranty chosen when a product is sold](../needs/prices/extended-warranty-as-item.md).

**Who needs a licence** for *Extended warranties*: the app itself needs none. A Desk user for each person who looks a unit up or clears what waits; cashiers need nothing more. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Which unit was it sold with

On a booked **POS Invoice**, a line that was chosen as an item option, or taken from a cross-sell offer, holds the name of the line it was sold with in `custom_cross_sell_parent_line_item_name`. It is that line's own `name`, on the same sale.

1. Read the sale and find that line. Its `serial_no` is the unit: a till rings a serial-tracked item one unit a line.
2. An item with no serial numbers can have several units on a line, and the option's quantity follows it. The units are alike, so keep a record for each and count them.
3. Take no other sign for the pair. A plan on a line of its own, beside one laptop, may be for the laptop the customer bought last week. Ask a person.

An option can't go on an order: there the plan is a line of its own, and names no unit. The till's exchange screen makes no cross-sell offer, so there only an item option names its unit.

## Work it out again, every time

The sale can change after you read it: a return, an exchange, a return that is canceled. Do not write a rule for each change. Work the record out from the documents as they stand now, and write it where it differs (`exw.wanted`):

- **The plan came back:** a submitted return whose line names the plan's line in `pos_invoice_item`.
- **The unit came back:** the same, for the unit's line.
- **It was exchanged:** the return holds the new sale's key in `custom_mpos_exchange_key`, and the new sale holds it in `custom_mpos_idempotency_key`. From release 27.1.0 the key stands behind `today:` when the new sale was priced as of today. Release 26.12.0 writes no key then, so ask a person.
- **It was exchanged on a phone and paid at a till:** the till books the new sale under a key of its own, and keeps the exchange's in `custom_mpos_sale_ref`, behind `sent:`.
- **It was canceled:** nothing to do. A canceled return is no longer among the submitted ones, so the record comes out as it was before.

Follow the unit to the new sale and ask the same questions there: it can be exchanged twice.

What must not move is the record's own promise. Keep the months and the dates the plan was sold with, so that a change on the item next year leaves this year's customers alone.

## Which sales to look at

Read by `modified`, and go back ten minutes at each pass: tills book out of order.

| Ask for | Because |
|---|---|
| submitted sales with a plan's item on a line, made since the install | new plans |
| every return, submitted or canceled | it may be of a unit of yours; look its `return_against` up among your records |
| canceled sales | the plan's own, or the new sale of an exchange |

Move your place only as far as you have read: when one of these lists is full, stop at its last row, or the longer list loses what came after. Keep the place outside the site, in the shops store ([S26](../samples/s26_derived_prices/README.md) does the same).

The new sale of an exchange is booked after its return. Between the two the record says *Unit returned*; keep the key on it, and ask for that key at each pass.

## The record

- **One for each plan.** `source` holds the sold line and the plan's place on it, and is unique on the site. Two passes at one moment then make one record.
- **The serial number twice.** A plain text field, shown and searched: the counter types or scans it into the box above the list, and needs no right on *Serial No*. And a hidden link, so that the serial number lists its plans under Connections.
- **The sale's number twice too.** The link to the sale shows its plans under the sale's Connections, but as a box above the list it asks for a right on *POS Invoice*, which a service counter has not. A plain text copy (`sale_no`) is searched by anybody who may read the record.
- **One field for a person,** *Covers this serial number*. Everything else is read only. The service checks the answer: a unit that was sold and has not come back. Take one sold to another customer too, and say so on the record: a laptop is often sold with nobody named, and its plan later to the owner. *Serial No* holds its *Customer* once the stock is booked, which can be at the day's close, so look for the number on the till's sales first. A product with no serial number has one name only, its sale's number.
- **The store fence stands.** The record links to its store, so a user who is held to one store sees that store's plans and no others.
- **Never name a field `item_name` beside two links to *Item*.** Desk shows that field after every item link on the form, and the plan then reads as if it were the laptop.
- **A certificate** as a print format, and a `default_print_format` that names it. It prints *This is not a certificate of cover* for a plan that has ended or still waits.

## The maker's warranty

iVendNext writes a serial number's *Warranty Expiry Date* when the stock is booked: the item's **Warranty Period (in days)** from the sale day. A store that books its stock at the close has no date yet when you read the sale. So work it out the same way, from the item; and read the serial number's own date only where the item has no days.

**That field takes any text.** *12 months*, or a date, is no number of days (`period` in the sample). iVendNext reads such words as 0; a plan that did would start on the sale day and keep that date for good. So let the plan wait, say on its record which item to correct, and read that item again at each pass. Never let one item's text stop the pass: every plan sold after it would wait with it, and nobody would know. (On release 26.12.0 a till cannot sell a product that has serial numbers and words in that field, with or without an app.)

## Limits

- Till sales only.
- A return without a receipt names no sale.
- A unit the maker swapped outside the till was never sold, so it is not accepted as an answer.
- The answer a person types is looked at within 5 minutes, not at once. One that is refused is looked at again at each pass, because its sale may still be on its way.
- **Removing the app** removes its records and the two fields on *Item*. The uninstall's export file keeps them.

## See also

- [Repairs](repairs_by_serial.md): the repair itself, by the same serial number.
- [Connect your app](connected_app.md).
