# S39: Pharmacy counter

This sample is a check before payment and a set of document checks for a pharmacy. A pharmacy sells medicine under a license, and the app keeps these rules:

- A customer pays for a prescription line only against a valid prescription for that customer.
- Only a pharmacist whose license is in date sells a controlled or prescription-only line.
- A controlled sale needs the patient's identity.
- Quantity caps apply, and the pharmacy does not take back dispensed medicine.
- A medicine that needs a prescription, an identity or a cap per patient is sold to a named customer, never to a store's walk-in customer.

The same rules apply when someone makes a sale in Desk.

The app checks these rules at **Pay** on the till, when a cashier confirms a return, and when someone submits a sales order, delivery or sales invoice in Desk. Each rule is a record that the retailer fills in: their drug schedules, their pharmacists, the prescriptions that their pharmacists enter, and their patients' records. The app has no rules written in for any one country.

In some pharmacies, the pharmacist rings up the prescription and a counter assistant takes the money at the dispensary's cash till. There, the pharmacist presses Checkout, and the check reserves the fill: the quantity of the prescription that this sale dispenses. The pharmacist then sends the sale to the cash till, a POS Terminal with *Has Cash Drawer* ticked (the pharmacist's terminal does not have it ticked). Whoever rings the sale up at the cash till pays it with one press. The app judges the sale on the pharmacist who sent it, for no more than they sent, and the dispensing record names both people. If the cashier voids a sent sale at the cash till after pressing Checkout, its fill comes back at once. If the cashier voids it before pressing Checkout, or from Held sales, the fill stays reserved until the pharmacist's POS day closes or the pharmacist in charge releases it.

The app also does five things:

- The dispensary's till fills in the prescription's date at Pay.
- A medicine scanned for a customer takes its dose from that customer's prescription.
- A dispensing label prints from the sale's line.
- Medicines with the same active ingredients, strength and dosage form become each other's alternatives, so the till offers the ones this store has in stock. Where the drug schedule allows it, a pharmacist may sell one in place of the medicine prescribed.
- After the keeping period, the Records Officer lists the patients who are due and erases them on a *PP RXC Erasure*. The erasure record keeps who erased them, when, and under which period.

**Industries:** Pharmacy

## Start from it

```bash
ivn new acme_rx --from s39
```

## What to change

What a partner usually changes:

- **The market's schedules and their rules:** loaded as *PP RXC Drug Schedule* records, with no code.
- **A rule:** a pharmacist's exception with a reason, a fixed price on medicine, an e-prescription link (`decide` in `rxrules.py`).
- **The words the cashier reads:** `rxrules.py`, and each in another language in `words.py`.
- **Your service's address:** every `host.docker.internal` address in `manifest.json` is the sample's test address; write your service's address.
- **The service's prefix:** `RXC_PREFIX`, in sync with the app's name.

More: the [recipe](../../recipes/pharmacy_counter.md).

**Who needs a licence:** a Desk user for the pharmacist in charge and any pharmacist who works in Desk; at the till, no licence beyond the till. Patients: none.

**The customer sets:**

- their drug schedules, one for each class, each with its rules;
- who gets **Pharmacist** (`PP RXC Pharmacist`);
- the pharmacist in charge, who gets **Pharmacist in charge** (`PP RXC Pharmacist in Charge`). The pharmacist in charge adds each pharmacist with their license number and *valid until* date, and enters the premises license;
- each patient's identity and consent, on their *Pharmacy patient* (`PP RXC Patient`) record. Staff enter these in Desk, because the till cannot take them.

The app's role gets its read rights from the manifest (`role_rights`), so the administrator gives none.

**Sale details in the retailer's words:** the till shows a sale detail by its name (*PP RXC Rx Number*). On the dispensary's till theme, in POS Studio's **Fields** tab, give the six sale details on the *Sale details* screen these labels: *Prescription number*, *Prescriber*, *Prescriber's licence*, *Directions*, *Prescription date*, *Prescriber's address*. Hide *Prescriber*, *Prescriber's licence*, *Prescriber's address* and *Directions* where the pharmacists never type over what the prescription says, because the check reads them from the prescription. Keep *Prescription date* shown, because the check fills it in.

The dispensing label carries what Abu Dhabi, Dubai and Saudi Arabia ask for on a part pack: the lot, the expiry date and the storage. The label needs these:

- The line detail **Dose** (an active Transaction Item Attribute): the install makes it when the site has none. A *Dose* the site already has is kept as it is, so switch it on if it is off, or the install stops.
- The install gives *PP RXC Pharmacist* and *PP RXC Pharmacist in Charge* the *Print* right on Retail Label Layout (`role_rights`), as the label contract asks. The retailer gives that right to any other role that prints the label.
- Each medicine needs its *Strength*, *Route* and *Storage*.

The dose service asks about every medicine with a *Strength* when someone scans or picks it. After the install, in iVendNext Desk, open the Retail Extension Subscription *Dose from the prescription*. List the dispensary's POS Profiles under *Only for these POS Profiles*, so that the tills at the front of the store never ask it. It answers only a pharmacist on the app's Pharmacist list (active); a scan by anyone else gets no answer.

For alternatives, fill *Active ingredients*, *Strength* and *Dosage form* on each medicine, by hand or with Desk's *Data Import*. On the drug schedules where the law lets a pharmacist change the brand, tick *Substitution allowed*. More: [The same medicine from another maker](#the-same-medicine-from-another-maker).

For the erasure, set *Keep a patient's records for (years)* in *PP RXC Settings* to the longest period that the pharmacy law sets for a prescription or a register. Also set who gets **PP RXC Records Officer**. After an erasure, a System Manager deletes the copies that Desk keeps in *Deleted Documents*.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Sell a prescription medicine with no prescription number; the till stops it at Pay.
- Add the prescription number in Sale details and tap **Checkout** again: the prescription's date, the prescriber, the prescriber's license and (where the prescription has one) the prescriber's address fill themselves.
- As a pharmacist, put the customer on the sale first, then scan the medicine once: the till shows *Directions from prescription ⟨number⟩ of ⟨date⟩, ⟨prescriber⟩* and the line's *Dose*. Check that number against the prescription in your hand, then press *Add with these details*. For more packs, press ＋ on that line: the till never merges a line that has a dose, so a second scan makes a second line. Press Print label on the line: the dispensing label prints the dose, in the line's unit. To give another dose, add the line and type over its *Dose*. A medicine on none of their prescriptions gets no dose: type it on the line. You can also ring the medicine first and put the customer on after. The till then lists *⟨medicine⟩ · Dose: ⟨directions⟩*, and *Add with these details* fills the dose on each rung line of that medicine that has no dose.
- As the pharmacist, press Checkout and send the sale to the cash till; sign in there as a cashier who is not a pharmacist, ring it up from Held sales and pay it.
- Close the till day when you are done.

## The same medicine from another maker

Every 15 minutes the service compares the medicines' own facts (`substitutes.py`) and keeps the site's *Item Alternative* records in step, one two-way record for each pair, marked *Matched by Pharmacy counter*.

- **What must be the same:** the active ingredients, the strength, the dosage form and the stock unit. A medicine with one of the three facts left blank matches nothing: that is also how you keep one out.
- **How the facts are read:** capitals, spaces, Arabic letter forms and digits do not matter. *1 g* is *1000 mg*. Two ingredients may stand in either order, each with its own strength: *Amoxicillin + Clavulanic acid*, *875 mg + 125 mg*. A figure that can be read two ways, such as *1,000 mg*, is compared as it is typed. For two ingredients, one strength such as *1 g* does not say whose it is, so it matches nothing. *Tablet* and *Tablets* are two forms: use the same words each time, and say how a medicine is released, such as *Prolonged-release tablet*: a medicine typed as *Tablet* alone matches every other *Tablet*. A variant takes from its template each fact it does not have.
- **What the till shows:** the alternatives in stock in this store, each with its price and, on a till that opens the list from a line (**↔ Alternatives** under *Last item*), its first expiry, the cheapest first. An earlier till opens the list when an item is out of stock. Expired and recalled lots are no stock.
- **On a prescription:** where every schedule that needs a prescription ticks *Substitution allowed*, on the medicine sold and on the one prescribed, a pharmacist may sell it in its place. It uses up that line of the prescription, a cap of one sale counts the two as one medicine, and the *Dispensing* and the *Prescriptions register* keep both item codes. Anyone else is refused, unless a pharmacist rang the sale and sent it to their till. The till offers the list whether or not the box is ticked: without it, **Checkout** says *is not the one prescribed, and its drug schedule allows no other maker's.*
- **Its dose:** the scan or the swap brings the dose of the patient's newest prescription for that medicine, whichever maker it names. The box now shows the prescription's own number, the one on the paper, where the record has it. Put the patient on the sale first: added after the medicines, they bring a dose for the medicines named on the prescription alone, and the pharmacist types the substitute's.
- **Give every maker's medicine the same schedules.** The match reads the facts, not the schedule: a medicine with no schedule is sold with no check, as before.
- **One pack stands for one pack.** The app does not know how many tablets a pack holds: where the packs differ, the pharmacist sets the quantity. Stock such medicines by the tablet, and the prescription's quantity counts tablets.
- **Records you make yourself** are never changed. A pair with one of yours, either way round, is left to it.
- **What the app writes:** its own *Item Alternative* records, and *Allow Alternative Item* on those items, without which iVendNext refuses the record. It has no list of ingredients and gives no medical advice.

## A store's walk-in customer

The till rings a sale with no customer on it on the *Cash Customer* of the store's Warehouse. A POS Profile may name a customer too, often the same one, and often another at a new store. Both stand for nobody, and so does each name in *Walk-in customers, one per line* in the app's settings. The service asks for the customer alone in both lists and keeps them for two and a half minutes. Its sweep reads them each minute, ahead of the sales, so a check mostly finds them read already. A check reads them itself, both at once, when the copy of the service that answers it has none that recent.

When iVendNext cannot give the stores' list, the check still says what it knows: a walk-in customer a POS Profile names is refused, a line over its cap is refused, prescription medicine at the front still goes to the dispensary, and a sale that needs no name goes on. A line that needs a named customer is not judged (503), so the service's own down answer applies: the dispensary's and Desk's checks refuse it, the front's lets it through with a flag. HTTP 403 is one of these cases: the app's role has no right on Warehouse, or the site has not updated the app since manifest 0.4.0 gave it.

## Versions

### 1.7.0

With manifest 0.7.0.

- **The app speaks Arabic.** Its records, help texts, buttons and sale details carry Arabic in the manifest (`translations`), and the service answers each check, scan and button in the language the till or Desk sends with the call (`lang`). A language with no words reads English, as before.
- The sentences and their Arabic are in `words.py`. To add a language, add its map there and its entry in the manifest; `tests/test_words.py` fails while a sentence is missing.
- Two English sentences changed: *List patients due* names *Pharmacy counter settings* as the menu does, and a patient kept for a record with no date is told so plainly.
- What stays as it was typed or stored: a drug schedule's own name, the summary of a dispensing, and *Lot* and *Expires* on the dispensing label, whose layout is the retailer's: change the two words there. The two notices about a licence that ends stay in English: a site takes no translated text in a notice.
- No new right. Move the service first: it answers a site that has not updated too, in Arabic to a user who reads Arabic; for a user who reads English nothing changes. In a copy, take `words.py` (new; name it in app.json's `package`), `rxrules.py`, `service/`, `tests/`, `Dockerfile` and the manifest's `translations`. The `Dockerfile` now also copies `substitutes.py`, without which 1.6.0 did not start in a container.

### 1.6.0

With manifest 0.6.0.

- **The same medicine from another maker:** *Active ingredients* and *Dosage form* on the item, the matching, and *Substitution allowed* on the drug schedule: [how it works](#the-same-medicine-from-another-maker). Until someone fills the facts nothing changes, and until someone ticks the box a prescription is filled with the medicine it names, as before.
- **New rights, so the update asks for consent:** *Write* on Item, for one tick, and *Read*, *Create* and *Delete* on Item Alternative.
- **A second schedule,** `match`, every 15 minutes, beside the sweep (app.json), and a longer `timeout` for it. On a server of your own nothing changes: the service runs both.
- In a copy, take `service/`, `rxrules.py`, `substitutes.py` (new; name it in app.json's `package`) and `tests/` again, and the new fields and rights of `manifest.json`. Move the service first: it answers a site that has not updated as before.

### 1.5.1

- **A pharmacist stays on the list when the user is renamed in Desk.** iVendNext moves the record's *User* to the new sign-in and leaves the record's own name. A record type named by a field (`"autoname": "field:user"`) writes its own name back into that field at each save, so the first save after a rename, such as a new licence date, pointed the record at a user who no longer existed, and the till refused that pharmacist every pharmacist-only medicine. A property setter in the manifest now names each new record by a number (`format:PHARMACIST-{#####}`). Records that a site already has keep their names.
- ***Name* is filled from the user** where you leave it blank; a name you typed stays. It heads the record and stands in the prescriptions register.
- **Put right a record that was lost:** its *User* names a sign-in that is gone. After the update, the pharmacist in charge opens it, picks the user and saves.
- The manifest alone (manifest 0.5.1): the service is unchanged. In a copy, take the property setter and the two lines on *Name*, and never read a pharmacist by the record's name.

### 1.5.0

With manifest 0.5.0.

- **A schedule that only sets a limit no longer hides the medicine's class.** Give a prescription medicine a second schedule with *Most per sale (stock unit)* alone. Up to 1.4.6, that limit took the class's place in two cases, and any cashier sold the medicine with no prescription: where it had the class's own *Classification axis*, and where it was on an item group below the class's group. Now a schedule that does not say who may sell the medicine is added to the class, whatever its axis. The pharmacist has nothing to tick.
- **Each site gets this with the update of the app** (1.3.0 in the App library). The service asks whether the site has the new tick, and answers a site without it as 1.4.6 did. Until a site updates, leave the axis of a limit blank and put the limit on the item, never on an item group.
- **What says who may sell:** *Needs a prescription*, *Pharmacist only*, or the new tick *Any cashier may sell it*. A schedule with one of them is a class: one class counts on each axis, and of the item groups' classes the nearest. A schedule with nothing filled in is still general sale. Everything else that a schedule holds (its limits, *Sold at the dispensary only*, an ID, directions, a register's rule) is added.
- ⚠ **After the update, a class of general sale that has any rule of its own needs the new tick.** Such as a group *Supplements, no more than 20 in one sale* below a prescription group, a medicine moved to general sale with a limit, or the cure for a lighter strength below where its new schedule has a limit or asks for an ID. Until someone ticks *Any cashier may sell it*, the medicine asks for a prescription. The form shows the tick, and says why.
- ⚠ An item group has one schedule. A limit put on the class's own group, in the class's place, still removes the class: put the limit on the class itself, on the items, or on a group below.
- **A limit has no say in a return.** On a schedule that holds limits alone, *Can be taken back once dispensed* and *A return gives the quantity back to its prescription* no longer count beside the medicine's other schedules. Where a medicine has only limits, their boxes still decide. A schedule that also ticks something, such as an ID, keeps its say.
- **What a limit still gives way to:** a class or a limit nearer the item on the same axis, a row with a later date on the same axis, and the class of a nearer group. A limit on *All medicine* does not reach a group below that has a class of its own.
- ⚠ Beside *Drug register* (S41), keep the class on the item, leave the axis of a limit blank and set it on the item too. The till's register reads one schedule for its book, so a limit in its place keeps the sale out of the book.
- The help of eight fields says this. *Drug schedules* on the item no longer sends anyone to *Item Variant Settings*, where each save of a template replaces its variants' own rows.
- In a copy, take `service/`, `rxrules.py` and `tests/` again, and `manifest.json` for the tick. The service reads the drug schedules with every field (`["*"]`), so it can go live before the sites update, and must: publish the manifest only once the service runs, and never take the service back after.

### 1.4.6

- **A variant with a schedule of its own still follows its template.** Give the 500 mg strength of a prescription medicine a limit of its own, *no more than 20 in one sale*, and up to 1.4.5 any cashier sold that strength with no prescription: the service read a template only for a variant with no schedule. It now reads the template of every variant, so the prescription, the pharmacist and the limit all count. A pack unit that only the template converts counts too.
- ⚠ **A variant given a lighter class, a higher limit or no ID on purpose follows its template again,** so a sale that went through yesterday can ask for a prescription today, and its return can be refused. To free it:
  1. Make a new drug schedule for each of the template's schedules that must not count. Give it the *Classification axis* of the schedule it replaces, or that schedule's own name where the axis is blank.
  2. On each new schedule, tick what this variant must still ask, such as *Pharmacist only*. An empty one sells to anyone. From 1.5.0, if any cashier may sell it and it has a limit or another rule, tick *Any cashier may sell it* too. Tick *Can be taken back once dispensed* on every one if the variant may come back.
  3. Put them on that variant alone, in place of its old row. Take *Drug schedules* out of *Item Variant Settings* first, or the template's next save puts its own rows back.

  Never change the axis of a class, or of a schedule that frees a medicine: it acts on every medicine that names it. Beside *Drug register* (S41), a new schedule on the book's axis means that this variant writes no line in the book: only where the law leaves it out.
- **A limit has return boxes too.** Every schedule must allow a return, and a fill given back. So on a schedule that only adds a limit, tick *Can be taken back once dispensed* and *A return gives the quantity back to its prescription* as the class has them.
- ⚠ A variant with a row of its own can also sell where it was refused: when its template frees the medicine from its item group's class. If that variant must stay in the class, put the class on the variant itself.
- Still true: on one axis one schedule counts, the variant's own before its template's. So leave the axis of a limit blank, and put a limit on the item, not on an item group, where it hides the schedules of the groups above.
- A sale with such variants makes three more reads, side by side. Two such variants sold to a site 0.45 seconds away took 1.9 seconds, 1.7 before.
- The service alone: in a copy, take `service/` and `tests/` again. The manifest is unchanged.

### 1.4.5

- **A store's walk-in customer is known again, or the sale is not judged.** With *Read* on Warehouse lost, the service took the site for one that had not updated: it knew no store's *Cash Customer*, so a medicine that needs a named customer sold to nobody, with no flag. It now says that the stores cannot be read: a sale of such a medicine takes the down answer, and the rest is judged as before. ⚠ On a site still on a manifest before 0.4.0, whose role never had that right, those sales now take the down answer too, and the dispensary's is *Stop until the service answers*: update the app there first.
- **Test connection** now reads Warehouse, and one item with its stock unit: a lost *Read* on Item gives no error, so the test passed while every sale was down. With *Read* on Item Group lost it now fails too, where it said *Inconclusive*.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.4.4

- **A prescription sale is checked in time from far away.** Each read opened a new connection to the site: with a site on another continent (0.45 seconds a read) a prescription took 3.7 to 4.7 seconds of the 4 the service has, and past them the sale is refused. One call now keeps its connections open while it is answered (`keepopen.py`, in the app template): 1.7 to 2.2 seconds in the same test, on 5 connections where it opened 14 to 25.
- A reservation is never sent twice. When the connection closes before its answer, the service reads the patient's dispensings again and keeps the one it made.
- **Test connection says when the site refuses the app's key.** It passed with no key, a withdrawn one, or a right taken away, while no sale was judged. The test now reads the record types that every call at that point needs (`READS` in `service/app.py`), asked for a record that nobody has, with nothing kept from the last minute, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a right. What a sale is answered has not changed, but that a read whose connection closed is asked once more.
- One right does not show in the test: a *Read* on Item taken away. The site still lets every app list its items' names.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.4.3

- **The manifest asks for the cashier's sign-in name** (0.4.1: `send_cashier` on the two till checks and the two dose services). From release 27.1.0 a new install sends it only to a service whose manifest asks. Without it every pharmacist reads *Only a pharmacist may sell this*, and no dose is filled. Release 26.12.0 takes the key and sends the name as before.
- **In a copy, add the key to the same four entries before you publish for release 27.1.0.** The app never reads a customer's phone or email, so it does not ask for them.
- On release 26.12.0 the update clears *May ask for a manager's approval* on the two till checks, without a word. This app never asks for one. If you added a rule that does, tick it again after the update.
- The service did not change.

### 1.4.2

- **An order at the till counts for as long as it stands, on every release.** On release 26.12.0 the till books an order placed on its order screen, and a layaway plan, with no sale reference; from release 27.1.0 it books them with one, and the service reads both. Up to 1.4.1 the service read such an order as a sale nobody paid for and released it when its POS day closed: the next day a prescription for one fill was dispensed again, a patient at a cap bought again, and the order left the *Prescriptions register*. The service now finds each order by its quantities and its POS day (or, for a layaway whose cash deposit another till takes, another of the patient's days), and reads from its Sales Order what still stands. An order released by an earlier version counts again at the patient's next check.
- **An order canceled at the till, or closed on the Desk, stops counting at once,** and so does a part of it (before, a canceled order held the patient until the day closed). The register follows within a minute. To free an order's fill, cancel the order: its *Dispensing* set to *Released* by hand reads *Dispensed* again.
- **An order that waits says so.** Instead of *nothing left to dispense* or *has reached the limit*, the check names the order: *Prescription ⟨number⟩ is on order ⟨number⟩: hand that over, or cancel it.* Until its goods are handed over, its prescription may still be corrected.
- **On release 26.12.0 an order at the limit can be changed.** That till does not say that a check is about a change, nor of which order, so the check refused it. The service knows such a question by the key it is asked under, and takes the patient's waiting order that is closest to what the change leaves.
- **An order of a medicine that may not come back can be canceled:** its goods never left the store. Goods handed over are refused as before.
- **A medicine asked about at Checkout and then taken off** uses nothing up when the rest is paid. Nor does a sale that was asked about for one customer and paid by another.
- **A box bought before the cap's days** makes no room when it is brought back.
- **An opening invoice** (a line of words, with no item) is submitted on the Desk: this app has nothing to say of it.
- The service alone changed: in a copy, take `rxrules.py` and `service/app.py` again.

### 1.4.1

- **A fair exchange and a changed order are no longer refused at the limit, from release 27.1.0.** The till now says which sale an exchange gives back, and which order a change replaces (`exchange_of`, `changes_order`). Up to 1.4.0 the check read neither. A patient with two boxes of a cap of two could not swap one, a prescription's last fill could not be exchanged, and an order at the cap could not be changed, not even its date.
- **An exchange:** what its return is about to give back comes off the count first, under the rule a return follows: only where every schedule of the medicine ticks both *Can be taken back once dispensed* and *A return gives the quantity back to its prescription*. A prescription that may be dispensed once can be exchanged when the whole quantity comes back.
- **A changed order:** the order it replaces is left out of the count. Once the change is saved, the *Dispensing* of the earlier version reads *Released* and the new one *Dispensed*. The new one stays counted after the POS day closes, until the order is canceled or its goods come back. The prescriptions register shows it from the save, before the hand-over; if the order is then canceled, the row goes at the patient's next check.
- A site on release 26.12.0 is answered as before. The service alone changed: in a copy, take `rxrules.py` and `service/app.py` again.

### 1.4.0

- **A medicine that needs a named customer no longer goes to nobody.** Up to 1.3.2 the check knew the walk-in customer from the POS Profiles and the app's settings alone, but the till rings a sale with no customer on it on the *Cash Customer* of the store's Warehouse. Where the two differ, a medicine with a cap per patient was sold to nobody, and the next anonymous shopper was told that *the patient has reached the limit*. Both now read *needs a named customer, not a walk-in sale.* A medicine sold to nobody before is taken back as before.
- **The app's role reads Warehouse** (one field, asked for by name). That is a new right, so the retailer agrees to it once, at the update. Until then the check works as before (until 1.4.5: see there).
- The app has a new name: it was *Pharmacy counter rules*. Its id, its address and its record types stay, the left menu is headed *Pharmacy counter*, and the services keep their earlier names, so the update changes none of the retailer's checks.
- Its manifest is now 0.4.0. **Updating to 0.4.0:** every check you had switched on stays on. In a copy, take `rxrules.py` and `service/app.py` again and add the right to your manifest.

### 1.3.2

- **The stock unit beside the quantity.** A prescription's medicine row shows the item's *Stock unit* (read only, from the item) next to *Quantity per fill (stock unit)*. A pharmacist copying *21 capsules* off the paper, for a medicine sold by the pack, sees *Pack* there and types the number of packs. A row saved before this version shows its unit once its prescription is saved again.
- **The install makes the line detail *Dose*** (`records`: the Transaction Item Attribute *Dose*, active, sequence 9010, a number a site rarely holds already: two active line details may not share one) when the site has none, so the install no longer stops on a site without it. A *Dose* the site already has is kept as it is.
- Its manifest is now 0.3.2; the service is unchanged. **Updating to 0.3.2:** the update adds the field and, where it is missing, *Dose*, and asks your consent again for the default record.

### 1.3.1

- **The update to 0.3.0 now installs.** The new service's label is *Doses when the customer is added* (it was 45 characters; a site takes a label of 1 to 40), so the 0.3.0 update stopped on every site and the app stayed on its earlier version. Its manifest is now 0.3.1; nothing else changed.

### 1.3.0

- Doses when the patient is put on the sale after the medicines (POS build 2.1.0.749 and later). A new till service, *Doses when the customer is added*, works like this. A pharmacist on the app's list puts the customer on a sale whose medicines are already rung. The service then answers the dose of every medicine on the customer's active prescriptions, named by item. It reads the newest prescription that lists each medicine, for at most ten medicines, newest prescriptions first. A medicine past the first ten gets no dose, and neither does one whose directions do not fit a line's *Dose* (over 140 characters, or with `<` or `>`). Nothing says so: type the dose on the line. The till lists the doses that would go on a rung line. On *Add with these details*, it fills each rung line of that medicine whose *Dose* is still empty; a dose that the pharmacist typed stays. Where a customer-add service is on for the till, a customer that the cashier created there in the last ten minutes goes on without a call to this service. So that new patient's medicines take no dose this way: type the dose, or put the patient on first and then scan.
- Its manifest is now 0.3.0: one new subscription (`doses`, extension point `capture`, event `customer_select`, at `/rxc/doses`, down answer `allow_and_flag`), and the service's optional secret `IVN_SECRET_DOSES`.
- **Limit it to the dispensary's tills** (*Only for these POS Profiles* on the service, as for the scan service). A select service keeps Pay waiting until the till records its answer for the customer. A POS Profile takes one select service. So where a loyalty app's select service (S47, S48) already answers a profile, this one installs switched off, with a To-do, and the other way round.
- **The POS build it needs:** 2.1.0.749, which every iVendNext release from 26.12.0 carries. A till runs the new build once it reloads: by itself when it opens with no sale on screen, or when the cashier presses **Reload** on *A new version is ready*. To read the site's build in Desk, open the menu at the top of the sidebar, then **Help**, then **About**: *Installed Apps* reads *iVendNext POS app: V3.0.0.791* on release 26.12.0. A 3.0.0 build number does not compare with a 2.1.0 one (V3.0.0.791 has 2.1.0.749 but not 2.1.0.785): go by the release, which your release notes name. An older till refuses all the doses in the answer and applies the down answer: the customer goes on with no dose, and the till flags the sale.
- **Updating to 0.3.0:** move the service first (an old service answers the new address with 404, so the customer goes on with a flag), then update the app: the update names the new service and asks its consent.

### 1.2.5

- **The dose from the prescription.** A new till service, *Dose from the prescription*, is a scan capture. When the pharmacist scans or picks a medicine with a *Strength* on a sale that already has its customer, the service reads that customer's newest active prescription that lists the medicine. It puts the prescription's directions for that medicine on the line as *Dose*, so the dispensing label prints them and the pharmacist does not type them again. The till shows the directions first, with the prescription's number, the date it was written and the prescriber. The pharmacist then presses *Add with these details*, once for each medicine. The service answers only a pharmacist on the app's Pharmacist list (active). A counter assistant's scan shows no prescription, because a prescription belongs to the patient. Add everyone who dispenses at your counter to that list, a pharmaceutical technologist too, so that their scans fill the dose. A medicine listed twice on one prescription (a tapering dose) takes each direction, joined by "; ". A medicine on none of the customer's prescriptions, or whose newest prescription gives no directions, gets nothing. The service never cuts directions that are longer than a line detail can take: the till says to type them. The service fills only a new line, so it never replaces a dose that the pharmacist typed. When the service is down, the item goes on with no dose, with a flag on it.
- Why at the scan: when the medicine is rung, the till sends a kit app the sale's customer and the item, but never the sale details. So the prescription number typed later at Pay cannot choose the prescription. A till key could not see a typed dose, and would replace it.
- Its manifest is now 0.2.5: one new subscription (`dose`, extension point `capture`, event `scan`, filter `pp_rxc_strength`, at `/rxc/dose`).
- **Updating to 0.2.5:** move the service first (a service without the new address leaves every medicine with no dose, and flags it), then update the app: the update names the new service and what it is sent, and asks one consent. Then give the service the dispensary's POS Profiles (above). On your server for one retailer, set `IVN_SECRET_DOSE` to the secret that the install hands back.
- **The POS build it needs:** the service answers `notice` with the line's value, which the till accepts from POS build 2.0.0.654. An older build refuses `notice` and applies the service's down answer: the item goes on with no dose and a flag, as before this version.
- More than 2,000 medicines with a *Strength*: before POS build 2.1.0.749, a scan service's item field may name at most 2,000 enabled items. So the install or update stops with the till's message (*"pp_rxc_strength is set on ⟨n⟩ items; a scan capture's field may name at most 2000. Name item groups instead."*) and the version you had stays. From POS build 2.1.0.749, the save takes any number. Online, the till asks about every one. Offline, the till carries the first 2,000 by item code, and a medicine past those goes on offline without a question and without a flag. Before that build, nothing in Desk can change the filter before the service exists. Instead, the app's publisher ships your chain a copy whose `dose` service names your medicines' item groups (`"item_groups"` in its settings) instead of the field.

### 1.2.4

- **The prescriber's address.** A prescription has a *Prescriber's address* box, and at Pay the dispensary's check fills the sale detail *PP RXC Prescriber Address* from it, as it fills the prescriber and the license, so a register book that lists the address (Kenya's Prescription Book) prints the whole line, and the pharmacist does not type the address at the till. The check never fills over an address that the pharmacist typed. It does not fill it beside a prescriber that they typed, or when the sale's prescriptions give two addresses. Desk's sales order, delivery and sales invoice get a *Prescriber's address* field of the same name, which the register reads on a Desk sale.
- The dispensary's check has a new address (`/rxc/dispensary/fills-address`), listing the new detail to fill; a site still on 1.2.3 keeps calling the old address, and the service answers it as before. Its manifest is now 0.2.4.
- **Updating to 0.2.4:** move the service first (it answers 1.2.3's tills as before), then update the app: the dispensary's check calls the new address, and a service that does not have it yet refuses every dispensary sale at Pay. The update names the new address and the detail it fills, and asks one consent.

### 1.2.3

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 1.2.2

- Manifest 0.2.2: the install gives *PP RXC Pharmacist* and *PP RXC Pharmacist in Charge* print on Retail Label Layout (`role_rights`), so the dispensing label prints without a step in Role Permissions. The service is unchanged.

### 1.2.1

- Desk shows plain names (Pharmacy patient, Pharmacy prescription, Dispensing, Prescriptions register) through the manifest's `translations` block, so a search for *pharmacy* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.1.

### 1.2.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.1.2

- Its manifest is now 0.1.6. The dispensary's check also fills the prescriber and the prescriber's license from the prescription at Pay, as it fills the date, so an insurer's claims file names them. It fills neither when the pharmacist typed either one, or when the sale's prescriptions name two prescribers.
- Each minute, the service checks the reservations of the last three days. A sale booked since then shows *Dispensed* on the prescriptions register. A sale abandoned at Pay, whose day has closed, shows *Released*, without waiting for the patient's next visit. On CitiXsys hosting, the function's schedule runs this check (app.json `schedule`); on your server, the server's loop runs it. A till's check never runs it.
- **Updating to 0.1.6:** move the service first (it answers 0.1.5's tills as before). The update names the dispensary check's new address and the two details it fills, and asks one consent; every check you had switched on stays on.

### 1.1.1

- Its manifest is now 0.1.5. Whoever rings up a sale that the pharmacist sent to a cash till pays it there. The check judges it on the pharmacist who sent it, for no more than they sent, and takes over its reserved fill. The dispensing names both (*Sold by* the cashier, *Pharmacist* the one who sent it). If the cashier voids it there after pressing Checkout, its fill comes back at once.
- When the till refuses a cashier a pharmacist-only line, the cashier reads what to do (*Ask a pharmacist to ring it up; they can send it to this till.*). A fill that an unpaid sale has reserved says who frees it if someone voided that sale. The app records a walk-in sale paid this way under the walk-in customer, with no patient data.
- **Updating to 0.1.5:** move the service first (it answers a 0.1.4 site as before). The update adds one field to the dispensing and asks nothing new.

### 1.1.0

- Its manifest is now 0.1.4: the dispensary's check fills the prescription's date, the dispensing label, and the erasure after the keeping period.
- **Updating to 0.1.4:** move the service first (it still answers 0.1.3's tills as before). Make the line detail *Dose*, then update. The update names the dispensary check's new address, the two new buttons and the app's user's new right to delete a patient's prescriptions, dispensings and record, and asks one consent; every check you had switched on stays on. A check you had switched off stays off, and one whose consent you had withdrawn waits for a System Manager's consent (the dispensary's refuses every sale until then).

### 1.0.0

- First version in the kit: prescription, pharmacist and patient rules at Pay and at Desk submit, each fill reserved in the retailer's records.
- Its manifest is now 0.1.3: the patient's data and consent, a record for each patient, and the prescription's date on the sale with a prescriptions register.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
