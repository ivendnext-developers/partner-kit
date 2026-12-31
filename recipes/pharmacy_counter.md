# Pharmacy counter

A pharmacy must not take money for prescription medicine without a valid prescription, and only a licensed pharmacist
may sell it. A controlled medicine needs the patient's identity, quantities are capped, and dispensed medicine is not
taken back. Each rule differs by country and drug class. This recipe checks those rules from outside the retailer's iVendNext: at **Pay**
on the till, at a return's confirm, and at **Submit** of a sales order, delivery or sales invoice on the Desk. Every rule
is a record the retailer fills. It is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s39_pharmacy_counter/` (*Pharmacy counter*).

**When to use it.** Use it for a rule that the till must apply before it takes money, and that needs state shared
between tills: a refill that two tills must not both spend, or a cap per patient over days. The check before payment
applies the rule at the till. A document check applies it on the Desk. Your records in the retailer's iVendNext keep
the state, so the service that answers presses keeps nothing.

**Who needs a licence** for *Pharmacy counter*: the app itself needs none. Its people: a Desk user for the pharmacist in charge and any pharmacist who works in Desk; at the till, no licence beyond the till. Patients: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Declare, in your manifest** (`samples/s39_pharmacy_counter/manifest.json`):
   - **record types the retailer fills:**
     - `<PREFIX> Drug Schedule`: one class per axis, or a limit added to a class, with its rules as fields;
     - `<PREFIX> Pharmacist`: user (a **Link** to *User*, unique), license, *valid until*. Number these records and head them
       with the person's name (`"title_field": "full_name"`, filled from the user where it is left blank, and in `property_setters`
       an `autoname` of `format:PHARMACIST-{#####}`; the sample was listed with `field:user` on the type, which an update cannot
       change, and the setter wins; a new app puts the `format:` on the type itself), and find a pharmacist by *User*, never by the record's name: a
       record type named by a field writes its own name back into that field at each save, so after a user is renamed, the next
       save would take the pharmacist off the list;
     - `<PREFIX> Prescription`, with an item table;
     - `<PREFIX> Premises Licence`;
     - `<PREFIX> Patient`: one per customer, the identity and consent a schedule may need (below);
     - `<PREFIX> Settings`.
   - **one record type** that only your service writes, `<PREFIX> Dispensing`, named by a field (`autoname: field:key`) so
     its name can serve as a lock (step 5);
   - **permission rows** that say who writes what:
     - only `<PREFIX> Pharmacist in Charge` writes the pharmacist list;
     - only pharmacists write prescriptions;
     - only `<PREFIX> Integration` writes dispensings;
     - only `<PREFIX> Records Officer`, a role nobody has until iVendNext gives it, deletes a prescription, a
       dispensing or a patient record: laws keep a prescription for years, and a permission row cannot say *not once dispensed*.

     the install makes any role the manifest names that the site lacks, with no one in it;
   - **fields on the retailer's record types:**
     - a schedules table on Item (one class per axis and any limits, with *effective from*);
     - a schedule on Item Group;
     - ⭐ **not** the patient's identity and consent: a field on Customer is read by everyone who reads customers, and a
       permission level does not keep it from the form's change history, the list's group-by count or the link
       search. Put them on a separate record type that your app adds, one per customer (a `customer` Link, unique), named by a hash,
       readable only by the pharmacist roles, the integration role and the records officer, with a System Manager
       row of read alone (else the install gives that role every right, and a row with no right is refused). S39
       0.1.2's *Patient*;
     - the prescription fields on Sales Order, Delivery Note and Sales Invoice, the prescription's date among them (a
       `Date` a user can fill: never read only, fetched or levelled, or the document check may not fill it);
   - **sale details** for the prescription number, prescriber, license, directions and the prescription's date. ⛔ Never
     `required`: a required sale detail stops every sale on every till of the site;
   - **two `check` subscriptions** with different down answers:
     - the dispensary's `refuse`: it sells only medicine, online only. Its settings list the prescription's date,
       `{"fill_attributes": ["<PREFIX> Rx Date"]}`, so its answer may fill it, and it calls a separate address
       (`/rxc/dispensary/fill`): a till still on a version whose list is empty would refuse a fill whole, and its down
       answer would then refuse every sale, so the service fills only at that address. Deploy the service before any
     retailer updates: it still answers 0.1.3's address as before;
     - the front's `allow_and_flag`, with no settings: it refuses every prescription line before the date matters.

     Inside one manifest the checker counts them as one POS Profile, so they total 10 s at most (5 s + 5 s);
   - **`"send_cashier": 1` on both checks and on the two dose services below:** they judge who sells. From release
     27.1.0 a new install sends the cashier's sign-in name only to a service that asks; without it a pharmacist is refused every
     pharmacist-only medicine.
   - **three `doccheck` subscriptions,** one per record type (Sales Order, Delivery Note, Sales Invoice). Each is
     `on_validate: false` (a draft check is refused on these types), sends `stock_qty` and the lines' parent links, and
     names the prescription's date in `fill_fields`;
   - **a Report Builder report** on `<PREFIX> Dispensing` for the prescriptions register, for the pharmacist roles only
     (the readers of the dispensings are the readers of the patient record);
   - **two *Days Before* notifications** on the licenses' *valid until*, to the pharmacist-in-charge's role;
   - a feed registration (no user named: the install makes a separate user for the app and names it), and a help address on each record type;
   - **a dispensing label** (`label_layouts`, below) and the three Item fields it prints, `<prefix>_strength`,
     `<prefix>_route` and `<prefix>_storage` (Data);
   - **the same medicine from another maker** (1.6.0): two more Item fields, `<prefix>_ingredients` and `<prefix>_form`; a tick
     `substitution_allowed` on the drug schedule; a read-only tick on *Item Alternative* that marks your rows; and *write* on Item and *read*, *create* and
     *delete* on Item Alternative for your integration role;
   - **the erasure** (below): a keeping period on `<PREFIX> Settings` (`keep_years`, an Int with no default), a record
     type `<PREFIX> Erasure` with a table of patients, and two `desk_action` buttons on it for the Records Officer,
     answered by two `desk_action` subscriptions. The integration role gets *delete* on the patient, the prescription and
     the dispensing, which only the second button uses.

2. **Check every call** with the secret of its route (`<app>:sub:<key>`), and refuse a timestamp more than five minutes
   from yours.

3. **Work out each line's rule.**
   - Read the schedules and item groups once a minute, and the walk-in customers in your every-minute job.
   - Read the lines' items with `variant_of` and `stock_uom`. Then read the template of every variant the
     same way, its rows and units too, also where the variant has rows of its own: a limit on one strength must not hide
     its medicine's class.
   - Read their schedule rows (`GET /api/resource/<PREFIX> Item Schedule?parent=Item`, filtered by `parent`) and units
     (`UOM Conversion Detail`, `parent=Item`).
   - Tell a class from an addition. A schedule that says who may sell (a prescription, a pharmacist, any cashier) is a
     class. One that only sets a limit, or asks for an ID, is an addition.
   - An item's classes are, per axis, the item's row effective most recently; else its template's; else the nearest group's
     that has a class. Add every addition to them, on the item, its template or a group below that class: a limit must never
     take a class's place, whatever axis someone typed on it.
   - The strictest applies: any need, the least limit, returnable only if all say so (a schedule of limits alone has no say).
   - Read the schedules with every field (`["*"]`), so the service can move before the sites have your new field.
   - Convert the till line's unit to the stock unit; on the Desk, use `stock_qty`.

4. **Decide, in this order** (`rxrules.decide`):
   - a returned line of a non-returnable schedule (P5);
   - on the front profile, medicine that needs a prescription, a pharmacist or the dispensary;
   - pharmacist only: the operator's `<PREFIX> Pharmacist` row, active, not a delegate, license in date. Or the sale
     is one a pharmacist sent to this till and this operator rang up there (0.1.5): a draft POS Invoice of this
     customer with `custom_settle_at_register` set, `custom_disabled` 1, and `custom_pos_recall_reference` naming a
     draft this operator owns. Then judge the pharmacist who owns that park, for no more of each pharmacist-only item
     than its lines have. A cashier still refused reads what to do (*Ask a pharmacist to ring it up; they can send it
     to this till.*);
   - a named customer, never the walk-in: the *Cash Customer* on the store's Warehouse (`custom_cash_customer`), where the
     till rings a sale nobody is named on, the `customer` set on each POS Profile, and the settings' list. Read the first
     two side by side, for that one field each, in your every-minute job, ahead of the sales. When either cannot be
     read, HTTP 403 among them (the app's role has no right on it), judge what you still can (a cap, a
     walk-in customer you know, prescription medicine at the front), and answer 503 for a line that needs a named
     customer: never let it through as if the customer were known;
   - the identity fields the schedule needs, on the customer's `<PREFIX> Patient` record. Ask iVendNext *whether* each
     is set, both ways (`filters [["customer", "=", customer], ["<field>", "is", "set"]]` and `"is", "not set"`,
     `fields ["name", "customer"]`), so the value never leaves it; no record means none is set; an answer that names
     another customer, or answers a field of a record iVendNext does not list, is unreadable (503), never filled;
   - the quantity cap per sale;
   - the prescription: known, this customer's, active, in validity, a fill and quantity left, unchanged since its first
     dispense (a fingerprint);
   - in place of the medicine prescribed (1.6.0): a line on no prescription that has the facts of one that is, where its schedules and
     those of the one prescribed tick *Substitution allowed* and a pharmacist sells it. Count it against the prescribed line, and record both names;
   - the prescription's date: the check refuses prescriptions written on different days in one sale where a date is
     booked or typed. At the till it refuses a typed date that is not the prescription's, and an empty one where the
     schedule ticks *Its register books the prescription's date* (the sentence shows the date to type);
   - directions and a doctor's name, where the group or schedule asks;
   - the frequency cap.

   **From release 27.1.0, before the prescription and the cap,** read what the till says of an exchange and of a changed order
   (`rxrules.given_back`, `Service.taken_in`):
   - `exchange_of`: find the dispensing of the sale it names, and take off what the return is about to give back, by the rule
     the return itself follows (step 5's give-back). Take nothing off for goods whose schedule gives nothing back, for
     another patient's sale, for a dispensing older than the cap's days, or for a quantity that an earlier return gave back.
     An exchange taken up again after its return was booked comes without `exchange_of`: keep on your own reservation where the
     goods came from. Count a give-back only while the dispensing it came from counts, or it makes room for as much again.
   - `changes_order`: leave out that order's dispensing (step 6 finds it). Write on the new reservation which ones it stands in
     for, and release them only when the change is booked: until then the old order still stands.
   - **Release 26.12.0 asks about a change and does not say so,** nor of which order. Its `sale_ref` starts with `foc-`, the key
     of a change: take the patient's waiting order that is closest to the lines you were sent (`rxrules.changed_order`).
     Without this, a patient at the limit could never move a delivery.
   **An order canceled** is asked about as a return whose `return_of.invoice` is the order itself (its `transaction_mode` is
   *Order*): nothing of it left the store, so a rule against taking medicine back does not apply.
   Answer `refuse` with one sentence of at most 140 characters, naming the line. On the Desk, an allowed document whose
   prescriptions share one date answers `fill` with that date (`{"verdict": "fill", "fields": {"<prefix>_rx_date":
   "2026-10-19"}}`), which writes it over whatever was typed; a fill reserves as an allow does. Fill only a document
   that sent the field: a subscription still on older settings does not list it to fill, and refuses the answer
   whole. At the till, the dispensary's filling address answers `{"verdict": "allow", "fill": {"<PREFIX> Rx Date":
   "2026-10-19"}}` (the sale detail by its name, built from the prefix), where none or the right date was typed; a wrong typed date
   is refused, since an order's or a layaway's placement writes no fill. The till
   writes it, prices the sale again and asks once more on the filled sale: answer the same value, and keep the
   reservation (step 5). Never fill on a return. 0.1.3's address keeps the typed date: a wrong one is refused, and
   an empty one where the schedule books it.

5. **Reserve a fill**, with the record's name as the lock.
   - On allow, insert `<PREFIX> Dispensing` named `<an opaque key for the customer>~<next number>`. Never the patient's
     name: a record's name appears in access logs and Desk addresses.
   - Never reserve once the check has run 4 s: the till gives up at 5 s, and a reservation it never sees would keep
     the fill until the day closes.
   - If the insert fails because the name exists (409), another till took that number: read again and decide again.
   - Every dispensing of one patient is thereby decided in turn.
   - Checkout pressed again for the same transaction keeps its reservation. A changed transaction releases it. When nothing
     that you count is left on it, or it is another customer's by now, write that on the reservation too: the rest is then booked under the same `sale_ref`, and
     a reservation that still held the medicine would read *Dispensed* again.
   - A sent sale paid at the cash till takes over the reservation the pharmacist's Checkout made (the parked sale keeps that
     sale's `sale_ref`; the till gives the rung-up transaction a new one): it is not counted against the sale, the new
     reservation names the park, and the old one is released.
   - Write on it what the prescriptions register prints: the prescriber, the prescriber's directions (the dose: never
     a default standing in) and a licensed pharmacist's name from their record; the patient's name is fetched from the
     customer.

6. **Read back what iVendNext says.** Never use a timer. At the next decision for that patient:
   - **a reservation becomes *Dispensed*** when a booked POS Invoice carries its `sale_ref` (`custom_mpos_sale_ref`,
     stripped and lower-cased), or, for a changed order, its change's key (`custom_mpos_idempotency_key`);
   - **an order carries no `sale_ref` on release 26.12.0** when it was placed on the till's order screen or as a layaway. From
     release 27.1.0 it carries the one your check was asked with, as a sale does; an order placed before the site moved still
     has none. Read the patient's POS Invoices of mode *Order* (not returns), and give each one with no reference the reservation of its POS day
     (`custom_pos_opening_entry`) that was made before it and holds its own quantities (`rxrules.matched`). An order that finds none looks at the
     patient's other days: a layaway's cash deposit may be taken at another till. Do this before you read the day as closed;
   - **a changed order is a new document** that names the one it replaced in `custom_pos_recall_reference`, on every release.
     Of an order and its changes, count one reservation, the furthest along;
   - **what still stands of an order is on its Sales Order** (`custom_sale_order_reference_number`): the rows that are left, or
     what was delivered once it is *Closed*. A cancel of a part, at the till or on the Desk, takes its rows off. So a canceled
     order frees the patient at once, and a part that was collected still counts. Until goods are handed over, let the prescription
     be corrected: nothing was dispensed yet;
   - **it becomes *Released*** when its booked sale is canceled, or when it was never booked and its POS day (`POS
     Opening Entry`) is *Closed*, or when the park it names is gone and its sale was never booked (a sent sale voided
     at the cash till after Checkout). Read the park before the sale: paying deletes the park and books the sale in one step;
   - **a Desk reservation** follows its document's `docstatus`: canceled or deleted releases it;
   - **a give-back counts** only once its return is booked (the till's return stores the refund's key in
     `custom_mpos_idempotency_key`).
   - **Ask by name** for a document missing from a list. A 404 means gone. Any other refusal means that iVendNext
     hides it from your user: never read that as gone.
   - Write each status back so the Desk list reads it.

7. **On the Desk, spend once per chain.**
   - A document whose medicine lines all carry a parent row (`against_sales_order` with `so_detail` on a delivery,
     `sales_order` with `so_detail` or `delivery_note` with `dn_detail` on an invoice) is allowed at once. The row
     reference matters: the engine ties the line to that row's item, while a parent's name alone can be typed onto
     any line.
   - A return line is always judged.
   - ⚠ A request that already booked a till sale leaves every later submit in it unchecked (the door's rule,
     logged *not asked*). Test your Desk path in a separate request.

8. **Answer 503** when your service cannot read iVendNext, so the till or the Desk applies the declared down answer. Each read
   waits about 2 s; the till cuts the whole check at its 5 s.

9. **The dispensing label** (`label_layouts`, [label layout](../contracts/pages/label_layout.md)): one `html` layout
   printed from the sale's line, so `{uom}` is the line's unit (a strip sold from a box); the item's name, strength,
   route and storage (`{item.<field>}`: at most three, each Data, Select, Int or Check); the lot and its expiry; the
   store; and the dose, `{detail.Dose}`. No barcode: a part pack's unit has none, which refuses the label.
   - `{detail.…}` must name an **active Transaction Item Attribute** when the layout is saved. The install saves
     the layout, so the install stops without it. The install makes its default `records` before it saves the
     layout, so a `records` entry for the Transaction Item Attribute *Dose* (`attribute_name`, `sequence`, `active`; a sequence no other active line detail on the site holds, or the save is refused)
     makes it where the site has none. A *Dose* the site already has is kept as it is: switched off, the install stops.
   - **The dose at the scan**, from the prescription (a `capture` subscription, event `scan`,
     [partner capture](../contracts/pages/partner_capture.md)). The scan sends the sale's customer and the item, never
     its sale details, so the prescription number typed later cannot pick the prescription: the service reads the
     customer's newest active prescription that lists the item and answers *notice* with its directions for that item
     as the line value `Dose` (`line_attributes`), the sentence naming the prescription. The till shows both on a sheet
     before the line goes on: one press, *Add with these details*. The sentence names the prescription, the date it was
     written and the prescriber, so the pharmacist checks it against the paper; a medicine listed twice (a tapering
     dose) takes each distinct direction, joined by `; `. Answer with a value only when the scan's `operator` is an
     active pharmacist on your list: the directions are the patient's, and a counter assistant's scan gets `allow`.
   - Filter on the item field the label prints first (`<prefix>_strength`), so only medicines are asked. The drug
     schedule cannot be the filter: on Item it is a table, and the filter takes a field that has one value. Before POS
     build 2.1.0.749 (every release from 26.12.0 has it) an item field set on more than 2,000 enabled items stops the install (ship a copy naming the
     chain's item groups); from it the field may name any number, and offline the till carries the first 2,000 by item
     code (one past those goes on offline unasked and unflagged). The retailer limits the service to the dispensary's POS Profiles after the install.
   - `notice` needs POS build 2.0.0.654 or later; an older build applies the down answer (`allow_and_flag`: the item
     goes on, flagged, with no dose).
   - A scan's line is new, so a dose typed on the line is never replaced. Never answer a quantity change with a value:
     its line may carry one. A till key is no better here: its press sends the lines' items but not their values, so it
     would replace a typed dose. Directions longer than 140 characters are never cut short on a label: say so and add
     nothing.
   - **The doses when the patient comes last**, after the medicines (a second `capture` subscription, event
     `customer_select`; POS build 2.1.0.749 and later, in every release from 26.12.0). The select sends the customer and the operator, never the
     lines, so answer `allow` with `line_attributes` rows `{item_code, name: "Dose", value}` for every medicine on the
     customer's active prescriptions (the newest prescription that lists each; at most ten rows); the till fills only
     the rung lines of those items whose *Dose* is empty, after the pharmacist presses *Add with these details*. Only
     for an active pharmacist on your list, as at the scan. Down answer `allow_and_flag` (a capture takes no plain
     `allow`); an older till refuses the rows whole. A select service keeps Pay waiting until its answer is recorded, and a POS
     Profile takes one, so the retailer limits it to the dispensary's tills.
   - The layout installs switched on. A label layout cannot change in a later update: ship a changed one under a new
     name.
   - The markets that name a dispensing label's contents: Abu Dhabi (from a bulk pack) and Dubai (a part pack) ask the
     lot and expiry, and Saudi Arabia's part pack also the storage conditions. Egypt's registration number is the
     manufacturer's outer pack, not this label. Elsewhere it is a general label.

## The same medicine from another maker

The till lists an item's alternatives from iVendNext's own *Item Alternative* records, so fill those rather than build a list of your own
(`samples/s39_pharmacy_counter/substitutes.py`, `Service.match`):

- **Compare facts, never names:** the active ingredients, the strength, the form and the stock unit, each as the retailer typed it. Where a
  text can be read two ways, do not guess: a missed match is typed again, a wrong one is dispensed.
- **Mark your rows** with a field of your own, and make and delete those alone. Leave a pair for which a person made a record.
- **Tick *Allow Alternative Item* on both items first,** or the site refuses the record (417). A template is refused as an alternative.
- **Work the difference out from scratch each time:** read the items with facts and the records, then write what differs. Nothing is kept
  between two passes, so a pass cut short is finished by the next.
- **The site before your update has no such fields** and answers 417 to a list that names one: leave it alone.

## After the keeping period

The customer's act, never a timer. Laws keep a prescription for a period (25 years in the UAE, 10 in Egypt, 5 in
Saudi Arabia and Jordan, 2 in Ghana, Kenya and Nigeria), then want the person's data destroyed. The customer sets the
period in `<PREFIX> Settings`; until it does, nobody is due.

1. The Records Officer makes a `<PREFIX> Erasure` and presses **List patients due**. The service reads each customer's
   newest dispensing (`day`), prescription (`date_written`) and change to the patient record (`modified`), grouped by customer
   (``max(`<field>`) as last``, the column in backticks, and `group_by`), and lists up to 100 whose newest record of every kind is older than today
   less the period, with their counts.
2. They press **Erase these patients**, typing the market's destruction record (a committee's minutes, the inspector
   present). For each row the service reads the patient's records again: one dated since the cut-off keeps the patient
   (*Kept*), and so does a value still on the customer's five fields of 0.1.1, asked set or not (cleared, the patient
   goes on a new erasure). Patients run six at a time. Otherwise it
   deletes the dispensings, then the prescriptions (a dispensing names its prescription), then the patient record.
3. The record keeps the period, the cut-off, who pressed and when, the destruction record and each patient's outcome.
   Nobody changes or deletes it, and once a patient is erased it is never listed again. A press works about 7
   seconds: one that runs out says so, and the next goes on.

What stays: a copy of each deleted record in the Desk's *Deleted Documents* (a delete through the API is never
permanent), which a System Manager deletes; the button's last answer says so. The framework deletes each record's
change history after the delete. Also the
till's sales and their sale details, and the register's lines, which the register
erases after its retention period.

## Proof

- **Laptop:** `python3 -m unittest discover -s samples/s39_pharmacy_counter/tests -p 'test_*.py'`.
  - It includes two tills on real threads (exactly one is allowed) and the stand-in iVendNext's 409.
  - `canaries.py` breaks each guarded rule.
- **A sandbox:** `ivn try`, with the service's user having your role alone plus the card's reads. Then run:
  - the prescription line refused for a counter assistant and booked for the pharmacist;
  - no prescription, or an expired one, refused;
  - the last fill refused;
  - an abandoned sale's fill released at day close;
  - a lapsed license refused;
  - a till return refused;
  - a Desk invoice refused, and an order, delivery and invoice chain spending one fill;
  - the service stopped, so the dispensary refuses and the front lets the sale through.

## Limits to tell the customer

- **Where the date is filled.** The service fills the prescription's date at the dispensary's till and at Desk submit,
  never at an order's or a layaway plan's placement at the till, which fills nothing: type it there.
- **The label's contents.** The dispensing label has no patient name and no dispensing date: the label door's list has
  neither. It needs a connection, and prints the dose only from a line of the sale.
- **When the dose fills itself.** The dose fills itself when the customer is on the sale before the medicine is rung,
  from their newest active prescription that lists it. From POS build 2.1.0.749 (every release from 26.12.0), it also fills when the customer is put on after (one press for the rung
  lines; where a customer-add service is on, a customer the cashier just created there is not asked). Otherwise, the pharmacist types it on the line. Train the dispensary's staff to put the
  customer on the sale first, then the medicines, and to press ＋ for more packs rather than scan again (a line with a
  dose is never merged).
- **The register's contents.** The prescriptions register prints no age and no price: a print or report may not read
  the patient's record, and the dispensing keeps no price (S39's README).
- **The patient's identity.** The till cannot take or show it: enter it on the patient's record on the Desk. A clerk is
  refused that record whole, but an assignment on it, the customer's Connections count and one engine export still
  tell a clerk something.
- **Desk POS and API sales.** A POS Invoice made on the Desk POS screen or through the API is refused while the app's
  check before payment is on: *"This sale needs a partner's check before it is paid. Ring it up on a till."* A document check never sees a POS Invoice.
- **The sentence shows at Pay,** not when the line is added.
- **A day left open keeps its reservations.**
- **The item's *Returnable* tick** refuses a till return before any check runs. This app adds the schedule's rule
  and the Desk credit note.
