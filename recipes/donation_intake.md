# Donation intake with a donor receipt: the recipe

A charity or thrift store takes donated goods in at its door, and the donor often wants a receipt. This recipe gives the retailer a **donation** record in iVendNext Desk. The record shows who gave, what came in and which store took it. It prints a **donor receipt** that cannot change once it is given. When the sorted goods go into stock, the stock entry names the donation. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants to move a store's donations from paper to iVendNext without code inside the retailer's iVendNext.

**Reference implementation:** `samples/s57_donation_intake/`.

**When to use it.** The store takes goods people give it (clothes, books, household goods), prices them and sells them. Today it keeps no record of who gave what, or it writes receipts manually. iVendNext already handles the stock: the sorted goods go into stock with a Stock Entry of type **Material Receipt**, at the valuation the store chooses.

**The four rules, here.** No code runs inside the retailer's iVendNext. No address is called: the app is a manifest of records, a workflow, a lock, a print format, a report and one field on Stock Entry. It reads and writes no money and no stock, and its receipt states no value. Its only message to a donor is the retailer's Notification, which sends through the retailer's mail server.

**Who needs a licence** for *Donation intake with a donor receipt*: the app itself needs none. Its people: a Desk user for each person who uses it. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the store sees

1. **At the donation door.** Store staff open the **Donations** page in Desk (sample version 0.2.0: the donations, *No receipt yet* and the report), open **Donations** and press **+ Add**. The **Donor** comes first: staff type the name, with the phone and e-mail if the donor gives them, or leave it blank for a donor who gives no name. When the donor is one of the retailer's customers, staff choose them as the **Customer** (the list then shows the customer's name). Staff fill **Donor's address** if the donor wants it on the receipt, then the **Door** (the store) and the **Day** (today), and **Receipt** (*Wanted*, or *Not wanted* when the donor takes none). Under **The goods**, staff add one row for each kind of goods, with these fields:

- **Kind of goods**
- **What it is**
- **How many**
- **Of** (*Items*, *Bags*, *Boxes*)
- **Condition**

The table is **What they dropped off**: **Give receipt** shows only once a row names its kind or what it is, so no receipt is given for nothing.

When staff save it, the donation gets the number `DON-00001` and the state **Received**. (On release 26.12.0, right after typing in the goods table, the first click on **Save** can do nothing: a second click saves, and Ctrl+S saves at the first press. The **Donations** page is opened from Desk search: it is not added to the menu.)
2. **The receipt.** Add the goods first, then press **Give receipt**: the donation moves to **Receipt given**. **Print** opens the donor receipt (the donation's default print format): the receipt under the Letter Head chosen in the print window. From now on the donor, the store, the day and the goods cannot change.
3. **A mistake.** **Cancel**: by store staff while the donation is **Received**, by a store manager once its receipt was given. A canceled donation keeps its number and prints as no receipt. The store never deletes one.
4. **Into stock.** The Material Receipt that takes the sorted goods into the store names the donation in its **Donation** field.
5. **What came in.** The report **PP DON Donations** lists every donation that is not canceled, newest first. It and *No receipt yet* show the **Customer name** beside **Donor** (sample version 0.2.1), so a donor who is one of the retailer's customers is named there.

![The Donations page on release 26.12.0: today's count, the donations, No receipt yet and the report](../samples/s57_donation_intake/screenshots/05_donations_page.png)

![A new donation on a fresh install: the donor first, then the door, the day and Receipt](../samples/s57_donation_intake/screenshots/06_new_donation.png)

![The goods dropped off: one row, 1 Box of children's winter coats in good condition](../samples/s57_donation_intake/screenshots/07_goods.png)

![The Donation list: each donation's donor, step, customer's name, door and day](../samples/s57_donation_intake/screenshots/02_donation.png)

![The donor receipt: the door and the day, the donor, the goods, and no value stated](../samples/s57_donation_intake/screenshots/03_receipt.png)

![No receipt yet: the donations still Received whose Receipt is Wanted, oldest first](../samples/s57_donation_intake/screenshots/08_no_receipt_yet.png)

![A Material Receipt naming the donation](../samples/s57_donation_intake/screenshots/04_stock_entry.png)

## Donations

The record type `PP DON Donation`, numbered `format:DON-{#####}`, tracked (its history shows who changed it and when):

| Field | What |
|---|---|
| `customer` | the customer, when the donor is one; optional |
| `customer_name`, `customer_email` | read only, `fetch_from` the customer's `customer_name` and `custom_email` (the field the till's new-customer sheet and customer edit write) |
| `donor_name` | **Donor**, first on the form: typed, never fetched (a fill from the customer would change a given receipt's locked donor at its next save); never required |
| `donor_phone`, `donor_email` | typed; none required |
| `donor_address` | text, printed on the receipt |
| `store` | **Door**, a Warehouse; required |
| `store_name` | **Store name**, read only: the store's name, filled when the donation is saved; the receipt prints it |
| `received_on` | **Day**, today by default; required |
| `receipt` | **Receipt**: *Wanted* (the default) or *Not wanted*; a choice, never a tick box |
| `goods` | **What they dropped off**, optional (**Give receipt** needs a row with a kind or what it is), child table `PP DON Goods`: `category`, `description`, `quantity` (a whole number, 1 by default), `unit` (Items, Bags, Boxes), `condition` (blank, Good, Fair, For recycling) |
| `notes` | text, never printed |

**Sales User** and **Sales Manager** read, write, create and print donations; only **System Manager** deletes one; **Stock User** reads them, so the Stock Entry's **Donation** field can find one. The donation shows under the Customer it names (manifest `links`).

## The workflow and the lock

| State | Sets | Who edits |
|---|---|---|
| Received | nothing | Sales User |
| Receipt given | nothing | Sales User |
| Cancelled | nothing | System Manager |

The actions: **Give receipt** (Received to Receipt given, Sales User), **Cancel** (Received to Cancelled, Sales User; Receipt given to Cancelled, Sales Manager).

A **save rule** of kind `locked_in_state` (`save_rules`) locks the donation once it was saved as **Receipt given** or **Cancelled**. From then on it refuses any change to `customer`, `donor_name`, `donor_address`, `store`, `received_on` and the `goods` rows. (The save that moves the donation into that state may still change them.) The rule runs at every save, from Desk's form, an import and the record API alike, with the message *"The receipt was given: the donor, the store, the day and the goods stay as on it. Cancel it and take a new donation instead."* (A workflow's *who edits* and a read-only field are only the browser's rules; the lock is the save's. `customer_name` is not locked: it is fetched again at each save, so a lock on it would refuse every later save after the customer is renamed.)

## The receipt

The print format *PP DON Donor receipt* (Jinja, the template language of iVendNext print formats) reads only the donation's fields and its rows. It prints under the **Letter Head** chosen in the print window. (Set as the site's default, a Letter Head would appear on every document.) So the charity's name, registration number and address are the retailer's. A Jinja print places the letter head itself, with `{% if letter_head and not no_letterhead %}<div class="letter-head">{{ letter_head }}</div>{% endif %}` at its top. Only Desk's standard layout adds it automatically (measured on the bench). The print reads the donation's step (`workflow_state`), never a tick box. The API can set a read-only box, and Desk's Duplicate copies one, but neither changes the step (the workflow's field is `no_copy`). It prints *Donation receipt · DON-00001*, **Door** and the day, *From* the typed donor, else the customer's name, else *an anonymous donor*, the address, a row for each line of goods that has a kind or a description (a row with neither is skipped), its count and condition, and the sentence *"Thank you for your donation of the goods listed above. They are described here; no value is stated."* It says nothing about what the store gave back. A store that gives a voucher for a donation says so in its words, on its letter head or in its copy of the print. A donation not yet in *Receipt given* prints *Not yet a receipt: press Give receipt first.* at the top. A canceled one prints *Cancelled: this is not a receipt.* (the print tests the step's end, `state.endswith(" Receipt given")`, so a renamed prefix still matches). A property setter makes it the donation's default print format (`default_print_format`), so *Print* opens it without each door attendant choosing it.

## Steps

1. **Add the record types above** to your manifest (`doctypes`, the goods table with `"istable": 1`), with no money field: the receipt states no value. Never make the goods table `reqd`: an update cannot make an existing field required (the installer refuses it), and Desk drops a row whose list fields are all blank, so *none* is a donation with no rows. Sample version 0.2.0 puts a `condition` on the **Give receipt** step instead (`[g for g in doc.goods if g.category or g.description]`: a row Desk keeps for its default count and unit is not goods): no receipt for no goods. A row whose count and unit have defaults is kept even when the rest is blank, so the print skips a row with no kind and no description.
2. **Add the workflow** (`workflows`), its states and actions under your prefix, with no `update_field`: what reads the receipt reads the step.
3. **Add the lock** (`save_rules`, kind `locked_in_state`, mode `refuse`), naming the states and every field the receipt prints. A lock needs an active workflow on its record type, and is on from the install. It judges the state the record was saved in, so never lock a field the move out of a locked state writes (a *Cancelled* tick would refuse the manager's Cancel): read the step instead.
4. **E-mail the receipt** with the retailer's Notification. In Desk, open **Notification** and press **+ Add**, then set:
   - Document Type *PP DON Donation*;
   - Send Alert On **Value Change**, Value Changed **Workflow State**;
   - Condition `doc.workflow_state == "PP DON Receipt given" and (doc.donor_email or doc.customer_email)` (your prefix in the state's name);
   - the channel **Email**, to the document fields **Donor's e-mail** and **Customer's e-mail** (two recipient rows);
   - **Attach Print**, with the print format *PP DON Donor receipt*.
5. **Add the field on Stock Entry** (`custom_fields`): a Link to your donation, named with your reserved field prefix, `allow_on_submit` 1, `depends_on` the purpose *Material Receipt*, never `reqd`. A Material Receipt needs a **Stock Entry Type** of that purpose: a site set up without the setup wizard's records has none, and the retailer adds *Material Receipt* once. Then the report (`reports`, Report Builder, filtered `workflow_state != PP DON Cancelled`, ordered by `received_on desc`; a Check a report filters on is never `in_standard_filter`, or Desk drops the saved filter), the Connections (`links`, the donation under Customer) and a `documentation` property setter that points at your help.
6. **Check it** before it reaches a retailer: `python3 tools/check/check.py samples/s57_donation_intake`.

## What the retailer does

1. **Install the app.** It adds the donation, its workflow and lock, the receipt, the report, the Stock Entry field and the Connections. No setting, no role, no outside address.
2. **The lock is on from the install** (Desk › *Retail Save Rule* › *PP DON donation locked once its receipt is given*): a given receipt cannot be changed.
3. **Give Sales User** to the people at the donation door. A Sales Manager cancels a given receipt. Whoever makes the Material Receipt needs Stock User; add the Stock Entry Type *Material Receipt* if the site has none.
4. Put the charity's details on a **Letter Head** that the door attendant chooses in the print window.
5. **Find the Donations page** in Desk's search (the page is not added to the menu by itself).
6. **Add a Notification** if it e-mails receipts (step 4).

## Limits

- **The receipt states no value.** A valuation for a tax claim, or a scheme such as the UK's Gift Aid, is your version to build (and regulated).
- **Give receipt does not open the print by itself:** press **Print** after it (the donor receipt is the default).
- **The customer search is not narrowed to one company:** customers are shared across a site's companies.
- **The letter head is chosen in the print window**, as before: a donation does not yet carry its own company's letter head, nor a heading that follows it (on release 26.12.0 an update cannot add a field that reads a field the same update adds to Company or Letter Head; from release 27.1.0 it can, so this is a version you can build).
- **On release 26.12.0 an update keeps the form's old order:** it leaves an installed form's fields where they are and adds new ones at the end, so on a site updated there the donor is not first (a fresh install has it first). From release 27.1.0 an update lays the form in the manifest's order.
- **The donation is written in Desk**, at the donation door; a till key that takes it at the till is your version to build.
- **Some fields stay editable** after the receipt: the donor's phone, the e-mails and the notes. The receipt prints none of them. **A customer's name follows the customer:** a receipt reprinted after the customer is renamed prints the new name; the customer itself cannot change.
- **A duplicate copies the donation.** When you duplicate a Material Receipt, clear its Donation on the copy (a manifest's field cannot carry `no_copy`).
- **The link goes one way.** The stock entry names the donation, but the donation does not list its stock entries (a manifest's link may only list the app's records under a retailer's record). Filter the Stock Entry list by **Donation**.
- **Desk shows the prefix** on the states and buttons (*PP DON Give receipt*).
- **Before removing the app,** delete the retailer's Notifications on the donation.
- **The donor's details are personal data** the retailer keeps under its policy. Uninstalling removes the donations and the Stock Entry field; the install's export keeps a copy.
