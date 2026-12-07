# S39 — Pharmacy counter rules (a check before payment and document checks)

A pharmacy sells medicine under a licence. A prescription line is paid only against a valid prescription for this customer. A controlled or prescription-only line is sold only by a pharmacist whose licence is in date. A controlled sale needs the patient's identity. Quantity caps hold, and dispensed medicine is not taken back. The same rules hold when a sale is made on the Desk.

The app checks these at **Pay** on the till, at a return's confirm, and when a sales order, delivery or sales invoice is submitted on the Desk. Each rule is a record the retailer fills: its drug schedules, its pharmacists, the prescriptions its pharmacist enters and its patients' records. Nothing is written in per country.

Where the pharmacist rings the prescription and a counter assistant takes the money at the dispensary's cash till, the pharmacist presses Pay (the check reserves the fill) and sends the sale to that till (a POS Terminal ticked *Has Cash Drawer*; the pharmacist's is not). Whoever rings it up there pays it in one press: the app judges the sale on the pharmacist who sent it, for no more than they sent, and the dispensing names both. A sent sale the cashier voids at the cash till after pressing Pay gives its fill back at once; one voided before, or from Held sales, keeps it until the pharmacist's POS day closes or the pharmacist in charge releases it.

The dispensary's till fills the prescription's date at Pay, a medicine scanned for a customer takes its dose from that customer's prescription, a dispensing label prints from the basket line, and after the keeping period the Records Officer lists the patients due and erases them on a *PP RXC Erasure*, which keeps who did it, when and under which period.

**Industries:** Pharmacy

## Start from it

```bash
ivn new acme_rx --from s39
```

## What to change

What a partner usually changes:

- **The market's schedules and their rules:** loaded as *PP RXC Drug Schedule* records, no code.
- **A rule:** a pharmacist's exception with a reason, a fixed price on medicine, an e-prescription link (`decide` in `rxrules.py`).
- **The words the cashier reads:** `rxrules.py`.
- **Your service's address:** every `host.docker.internal` address in `manifest.json` is the sample's test address; write your own.
- **The service's prefix:** `RXC_PREFIX`, in step with the app's name.

More: the [recipe](../../recipes/pharmacy_counter.md).

**The customer sets:** its drug schedules (one per class, each with its rules); who gets **Pharmacist** (`PP RXC Pharmacist`), and the pharmacist in charge, who gets **Pharmacist in charge** (`PP RXC Pharmacist in Charge`), adds each pharmacist with their licence number and *valid until*, and enters the premises licence; and each patient's identity and consent on their *Pharmacy patient* (`PP RXC Patient`) record, entered on the Desk (the till cannot take them). The app's role has its reads from the manifest (`role_rights`); the administrator gives none.

**Sale details in the shop's words:** the till shows a sale detail by its name (*PP RXC Rx Number*). On the dispensary's till theme, in POS Studio's **Fields** tab, relabel the six on the *Sale details* screen: *Prescription number*, *Prescriber*, *Prescriber's licence*, *Directions*, *Prescription date*, *Prescriber's address*. Hide *Prescriber*, *Prescriber's licence*, *Prescriber's address* and *Directions* where the pharmacists never type over what the prescription says: the check reads them from the prescription. Keep *Prescription date* shown: the check fills it.

The label carries what Abu Dhabi, Dubai and Saudi Arabia ask of a part pack (the lot, expiry and storage). For the label: before installing, the line detail **Dose** (a Transaction Item Attribute, active), or the install stops; the install gives *PP RXC Pharmacist* and *PP RXC Pharmacist in Charge* *Print* on Retail Label Layout (`role_rights`, as the label contract asks; another role that prints it, the retailer gives); each medicine's *Strength*, *Route* and *Storage*. The dose's service asks about every medicine with a *Strength* when it is scanned or picked; after the install, in iVendNext Desk, open the Retail Extension Subscription *Dose from the prescription* and list the dispensary's POS Profiles under *Only for these POS Profiles*, so the front's tills never ask it. It answers only a pharmacist on the app's Pharmacist list (active); anyone else's scan gets nothing. For the erasure: *Keep a patient's records for (years)* in *PP RXC Settings*, the longest period its pharmacy law sets for a prescription or a register, and who gets **PP RXC Records Officer**; afterwards a System Manager deletes the copies the Desk keeps in *Deleted Documents*.

## Run it

Make the line detail **Dose** first, or the install stops.

```bash
ivn check
ivn try
```

## Try it at the till

- Sell a prescription medicine with no prescription number; the till stops it at Pay.
- Add the prescription number in Sale details and press Pay again: the prescription's date, the prescriber, the prescriber's licence and (where the prescription has one) the prescriber's address fill themselves.
- As a pharmacist, put the customer on the sale first, then scan the medicine once: the till shows *Directions from prescription ⟨number⟩ of ⟨date⟩, ⟨prescriber⟩* and the line's *Dose*. Check that number against the prescription in your hand, then press *Add with these details*. For more packs, press ＋ on that line: a line with a dose is never merged, so a second scan makes a second line. Press Print label on the line: the dispensing label prints the dose, in the line's unit. To give another dose, add the line and type over its *Dose*. A medicine on none of their prescriptions gets no dose: type it on the line. From POS build 2.1.0.749, ring the medicine first and put the customer on after: the till lists *⟨medicine⟩ · Dose: ⟨directions⟩* and *Add with these details* fills the dose on each rung line of it that has none (before that build, a medicine rung before the customer gets no dose).
- As the pharmacist, press Pay and send the sale to the cash till; sign in there as a cashier who is not a pharmacist, ring it up from Held sales and pay it.
- Close the till day when you are done.

## Versions

### 1.3.1

- **The update to 0.3.0 now installs.** The new service's label is *Doses when the customer is added* (it was 45 characters; a site takes a label of 1 to 40), so the 0.3.0 update stopped on every site and the app stayed on its earlier version. Its manifest is now 0.3.1; nothing else changed.

### 1.3.0

- **Doses when the patient is put on after the medicines** (POS build 2.1.0.749 and later). A new till service, *Doses when the customer is added*: when a pharmacist on the app's list puts the customer on a sale whose medicines are already rung, it answers the dose of every medicine on the customer's active prescriptions (the newest prescription that lists each, at most ten medicines, the newest prescriptions first), named by item. A medicine past the first ten, or whose directions do not fit a line's *Dose* (over 140 characters, or holding `<` or `>`), gets none and nothing says so: type it on the line. The till lists those that would land on a rung line and, on *Add with these details*, fills each rung line of that medicine whose *Dose* is still empty; a dose the pharmacist typed stays. Where a customer-add service is on for the till, a customer the cashier created there in the last ten minutes is passed without this service being asked, so that new patient's medicines take no dose this way: type it, or put them on first and scan.
- Its manifest is now 0.3.0: one new subscription (`doses`, extension point `capture`, event `customer_select`, at `/rxc/doses`, down answer `allow_and_flag`), and the service's optional secret `IVN_SECRET_DOSES`.
- **Limit it to the dispensary's tills** (*Only for these POS Profiles* on the service, as for the scan's): a select service holds Pay until its answer for the customer is recorded, and a POS Profile takes one select service, so where a loyalty app's select (S47, S48) already answers a profile, this one installs switched off with a To-do, and the other way round.
- **The POS build it needs:** 2.1.0.749. An older till refuses the answer's doses whole and applies the down answer: the customer goes on with no dose and the sale is flagged. Switch the service off on a till older than 749.
- **Updating to 0.3.0:** move the service first (an old service answers the new address 404, so the customer goes on flagged), then update the app: the update names the new service and asks its consent.

### 1.2.5

- **The dose from the prescription.** When the pharmacist scans or picks a medicine with a *Strength* on a sale that already has its customer, a new till service (*Dose from the prescription*, a scan capture) reads that customer's newest active prescription that lists the medicine and puts its directions for it on the line as *Dose*, so the dispensing label prints them without her typing them again. The till shows them first, with the prescription's number, the date it was written and the prescriber, and she presses *Add with these details* (one press per medicine). Only a pharmacist on the app's Pharmacist list (active) is answered: a counter assistant's scan shows no prescription, since a prescription is the patient's. Add to that list whoever dispenses at your counter (a pharmaceutical technologist too) so their scans fill the dose. A medicine listed twice on one prescription (a tapering dose) takes each direction, joined by "; ". A medicine on none of the customer's prescriptions, or whose newest prescription gives no directions, gets nothing; directions longer than a line detail holds are never cut short: the till says to type them. Only a new line is filled, so a dose the pharmacist typed is never replaced. When the service is down, the item goes on with no dose, flagged.
- Why at the scan: the till sends a kit app the sale's customer and the item when the medicine is rung, but never the sale details, so the prescription number typed later at Pay cannot pick the prescription; a till key could not see a typed dose and would replace it.
- Its manifest is now 0.2.5: one new subscription (`dose`, extension point `capture`, event `scan`, filter `pp_rxc_strength`, at `/rxc/dose`).
- **Updating to 0.2.5:** move the service first (a service without the new address leaves every medicine undosed, flagged), then update the app: the update names the new service and what it is sent, and asks one consent. Then give the service the dispensary's POS Profiles (above). On your own server for one shop, set `IVN_SECRET_DOSE` to the secret the install hands back.
- **The POS build it needs:** the service answers `notice` with the line's value, which the till accepts from POS build 2.0.0.654. An older build refuses `notice` and applies the service's down answer: the item goes on, flagged, with no dose, as before this version.
- **More than 2,000 medicines with a Strength:** before POS build 2.1.0.749, a scan service's item field may name at most 2,000 enabled items, so the install or update stops with the till's message (*"pp_rxc_strength is set on ⟨n⟩ items; a scan capture's field may name at most 2000. Name item groups instead."*) and the version you had stays. From POS build 2.1.0.749 the save takes any number (online every one is asked; offline the till carries the first 2,000 by item code, and a medicine past those goes on offline unasked and unflagged). Before that build, nothing in Desk can change the filter before the service exists: the app's publisher ships your chain a copy whose `dose` service names your medicines' item groups (`"item_groups"` in its settings) instead of the field.

### 1.2.4

- **The prescriber's address.** A prescription has a *Prescriber's address* box, and at Pay the dispensary's check fills the sale detail *PP RXC Prescriber Address* from it, as it fills the prescriber and the licence, so a register book that lists the address (Kenya's Prescription Book) prints the line whole without the pharmacist typing it at the till. It never fills over an address the pharmacist typed, nor beside a prescriber they typed, nor when the sale's prescriptions give two addresses. The Desk's sales order, delivery and sales invoice get a *Prescriber's address* field of the same name, which the register reads on a Desk sale.
- The dispensary's check has a new address (`/rxc/dispensary/fills-address`), listing the new detail to fill; a site still on 1.2.3 keeps calling the old one and is answered as before. Its manifest is now 0.2.4.
- **Updating to 0.2.4:** move the service first (it answers 1.2.3's tills as before), then update the app: the dispensary's check calls the new address, and a service that does not have it yet refuses every dispensary sale at Pay. The update names the new address and the detail it fills, and asks one consent.

### 1.2.3

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get its own user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.2.2

- Manifest 0.2.2: the install gives *PP RXC Pharmacist* and *PP RXC Pharmacist in Charge* print on Retail Label Layout (`role_rights`), so the dispensing label prints without a step in Role Permissions. The service is unchanged.

### 1.2.1

- Desk shows plain names (Pharmacy patient, Pharmacy prescription, Dispensing, Prescriptions register) through the manifest's `translations` block, so a search for *pharmacy* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.1.

### 1.2.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.1.2

- Its manifest is now 0.1.6. The dispensary's check also fills the prescriber and the prescriber's licence from the prescription at Pay, as it fills the date, so an insurer's claims file names them. It fills neither when the pharmacist typed either one, or when the sale's prescriptions name two prescribers.
- Each minute the service sweeps the reservations of the last three days: a sale booked since reads *Dispensed* on the prescriptions register, and one abandoned at Pay whose day has closed reads *Released*, without waiting for the patient's next visit. On CitiXsys hosting the sweep is the function's schedule (app.json `schedule`); on a server of your own, the server's own loop. A till's check never sweeps.
- **Updating to 0.1.6:** move the service first (it answers 0.1.5's tills as before). The update names the dispensary check's new address and the two details it fills, and asks one consent; every check you had switched on stays on.

### 1.1.1

- Its manifest is now 0.1.5. A sale the pharmacist sent to a cash till is paid there by whoever rings it up: the check judges it on the pharmacist who sent it, for no more than they sent, takes over its reserved fill, and the dispensing names both (*Sold by* the cashier, *Pharmacist* the one who sent it). Voided there after Pay, its fill comes back at once.
- A cashier refused a pharmacist-only line reads what to do (*Ask a pharmacist to ring it up; they can send it to this till.*), and a fill an unpaid sale holds says who frees it if that sale was voided. A walk-in sale paid this way is recorded under the walk-in customer, with no patient data.
- **Updating to 0.1.5:** move the service first (it answers a 0.1.4 shop as before). The update adds one field to the dispensing and asks nothing new.

### 1.1.0

- Its manifest is now 0.1.4: the dispensary's check fills the prescription's date, the dispensing label, and the erasure after the keeping period.
- **Updating to 0.1.4:** move the service first (it still answers 0.1.3's tills as before). Make the line detail *Dose*, then update. The update names the dispensary check's new address, the two new buttons and the app's user's new right to delete a patient's prescriptions, dispensings and record, and asks one consent; every check you had switched on stays on. A check you had switched off stays off, and one whose consent you had withdrawn waits for a System Manager's consent (the dispensary's refuses every sale until then).

### 1.0.0

- First version in the kit: prescription, pharmacist and patient rules at Pay and at Desk submit, each fill reserved in the retailer's own records.
- Its manifest is now 0.1.3: the patient's data and consent, the patient's own record, and the prescription's date on the sale with a prescriptions register.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

<!-- CI skip proof: a sample change, to be closed unmerged -->
