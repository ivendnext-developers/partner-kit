# Donation intake: the recipe

A charity or thrift store takes donated goods in at its door, and the donor often wants a receipt. This recipe gives the retailer a **donation** record in iVendNext Desk. The record shows who gave, what came in and which store took it. It prints a **donor receipt** that cannot change once it is given. When the sorted goods go into stock, the stock entry names the donation. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants to move a store's donations from paper to iVendNext without code inside the retailer's iVendNext.

**Reference implementation:** `samples/s57_donation_intake/`.

**When to use it.** The store takes goods people give it (clothes, books, household goods), prices them and sells them. Today it keeps no record of who gave what, or it writes receipts manually. iVendNext already handles the stock: the sorted goods go into stock with a Stock Entry of type **Material Receipt**, at the valuation the store chooses.

**The four rules, here.** No code runs inside the retailer's iVendNext. No address is called: the app is a manifest of records, a workflow, a lock, a print format, a report and one field on Stock Entry. It reads and writes no money and no stock, and its receipt states no value. Its only message to a donor is the retailer's Notification, which sends through the retailer's mail server.

**Who needs a licence** for *Donation intake*: the app itself needs none. Its people: a Desk user for each person who uses it. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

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

![No receipt yet: the donations with no receipt yet whose Receipt is Wanted, oldest first](../samples/s57_donation_intake/screenshots/08_no_receipt_yet.png)

![A Material Receipt naming the donation](../samples/s57_donation_intake/screenshots/04_stock_entry.png)

## Donations

The record type `PP DON Donation`, numbered `format:DON-{#####}`, tracked (its history shows who changed it and when):

| Field | What |
|---|---|
| `customer` | the customer, when the donor is one; optional |
| `customer_name` | read only, `fetch_from` the customer's `customer_name`, copied once (`fetch_if_empty`): choosing another customer on the form brings that one's name, and nothing else changes it. `no_copy`, so a duplicate takes the name of its own day |
| `customer_email` | read only, `fetch_from` the customer's `custom_email` (the field the till's new-customer sheet and customer edit write); it follows the customer |
| `donor_name` | **Donor**, first on the form: typed, never fetched (a fill from the customer would change a given receipt's locked donor at its next save); never required |
| `donor_phone`, `donor_email` | typed; none required |
| `donor_address` | text, printed on the receipt |
| `store` | **Door**, a Warehouse; required |
| `store_name` | **Store name**, read only: the store's name, filled when the donation is saved; the receipt prints it |
| `received_on` | **Day**, today by default; required |
| `receipt` | **Receipt**: *Wanted* (the default) or *Not wanted*; a choice, never a tick box |
| `goods` | **What they dropped off**, optional (**Give receipt** needs a row with a kind or what it is), child table `PP DON Goods`: `category`, `description`, `quantity` (a whole number, 1 by default), `unit` (Items, Bags, Boxes), `condition` (blank, Good, Fair, For recycling) |
| `notes` | text, never printed |
| `finished_as` | hidden, read only, `no_copy`: the mark that the workflow writes when a donation has finished |

**Sales User** and **Sales Manager** read, write, create and print donations; only **System Manager** deletes one; **Stock User** reads them, so the Stock Entry's **Donation** field can find one. The donation shows under the Customer it names (manifest `links`).

## The workflow and the lock

| State | Sets | Who edits |
|---|---|---|
| Received | `finished_as`, cleared | Sales User |
| Receipt given | `finished_as` *Receipt given* | Sales User |
| Cancelled | `finished_as` *Cancelled* | System Manager |

The actions: **Give receipt** (Received to Receipt given, Sales User), **Cancel** (Received to Cancelled, Sales User; Receipt given to Cancelled, Sales Manager).

The mark says that a donation has finished whatever step the retailer adds after ([below](#when-the-retailer-changes-the-steps)). On the form, each field that the lock names is read only once the mark is there (`"read_only_depends_on": "eval:doc.finished_as"`), so nobody types a change that the save refuses.

A **save rule** of kind `locked_in_state` (`save_rules`) locks the donation once it was saved as **Receipt given** or **Cancelled**. From then on it refuses any change to `customer`, `customer_name`, `donor_name`, `donor_address`, `store`, `received_on` and the `goods` rows. (The save that moves the donation into that state may still change them.) The rule runs at every save, from Desk's form, an import and the record API alike, with the message *"The receipt was given: the donor, the store, the day and the goods stay as on it. Cancel it and take a new donation instead."* (A workflow's *who edits* and a read-only field are only the browser's rules; the lock is the save's.)

**To lock a field that is copied from another record, copy it once.** A field with `fetch_from` is copied again at every save. Until sample version 0.4.0 the customer's name was: after the customer was renamed or erased, the next save of a given donation, a word in **Notes** included, changed the name that its receipt prints. A lock alone is worse: every later save is then refused, the manager's **Cancel** too (measured on our bench). With `fetch_if_empty` the name stays and nothing is refused.

## The receipt

The print format *PP DON Donor receipt* (Jinja, the template language of iVendNext print formats) reads only the donation's fields and its rows. It prints under the **Letter Head** chosen in the print window. (Set as the site's default, a Letter Head would appear on every document.) So the charity's name, registration number and address are the retailer's. A Jinja print places the letter head itself, with `{% if letter_head and not no_letterhead %}<div class="letter-head">{{ letter_head }}</div>{% endif %}` at its top. Only Desk's standard layout adds it automatically (measured on the bench). The print reads the donation's step (`workflow_state`) and the workflow's mark, never a tick box: Desk's Duplicate copies a box, but neither the step nor the mark (both are `no_copy`). It prints *Donation receipt · DON-00001*, **Door** and the day, *From* the typed donor, else the customer's name, else *an anonymous donor*, the address, a row for each line of goods that has a kind or a description (a row with neither is skipped), its count and condition, and the sentence *"Thank you for your donation of the goods listed above. They are described here; no value is stated."* It says nothing about what the store gave back. A store that gives a voucher for a donation says so in its words, on its letter head or in its copy of the print. A donation whose receipt was not given yet prints *Not yet a receipt: press Give receipt first.* at the top. A canceled one prints *Cancelled: this is not a receipt.* (the print tests the step's end, `state.endswith(" Receipt given")`, so a renamed prefix still matches, or the mark). A property setter makes it the donation's default print format (`default_print_format`), so *Print* opens it without each door attendant choosing it.

## Steps

1. **Add the record types above** to your manifest (`doctypes`, the goods table with `"istable": 1`), with no money field: the receipt states no value. Never make the goods table `reqd`: an update cannot make an existing field required (the installer refuses it), and Desk drops a row whose list fields are all blank, so *none* is a donation with no rows. Sample version 0.2.0 puts a `condition` on the **Give receipt** step instead (`[g for g in doc.goods if g.category or g.description]`: a row Desk keeps for its default count and unit is not goods): no receipt for no goods. A row whose count and unit have defaults is kept even when the rest is blank, so the print skips a row with no kind and no description.
2. **Add the workflow** (`workflows`), its states and actions under your prefix, with the mark: a hidden, read-only Data field with `no_copy`, named in `update_field` on every state, with an `update_value` that says which ending on *Receipt given* and *Cancelled*, and with none on *Received*, so a step back clears it ([why](approvals.md#your-app-must-still-work-after-the-change)).
3. **Add the lock** (`save_rules`, kind `locked_in_state`, mode `refuse`), naming the states and every field the receipt prints. A lock needs an active workflow on its record type, and is on from the install. It judges the state the record was saved in, so never lock a field the move out of a locked state writes (a *Cancelled* tick would refuse the manager's Cancel): read the step instead.
4. **E-mail the receipt** with the retailer's Notification. In Desk, open **Notification** and press **+ Add**, then set:
   - Document Type *PP DON Donation*;
   - Send Alert On **Value Change**, Value Changed **Workflow State**;
   - Condition `doc.workflow_state == "PP DON Receipt given" and (doc.donor_email or doc.customer_email)` (your prefix in the state's name);
   - the channel **Email**, to the document fields **Donor's e-mail** and **Customer's e-mail** (two recipient rows);
   - **Attach Print**, with the print format *PP DON Donor receipt*.
5. **Add the field on Stock Entry** (`custom_fields`): a Link to your donation, named with your reserved field prefix, `allow_on_submit` 1, `depends_on` the purpose *Material Receipt*, never `reqd`. A Material Receipt needs a **Stock Entry Type** of that purpose: a site set up without the setup wizard's records has none, and the retailer adds *Material Receipt* once. Then the reports: *No receipt yet* filters on what has not finished (`workflow_state` *not in* your two last states, `finished_as` *is* *not set*), never on *Received* alone; *Donations* leaves out the canceled ones by the state and by the mark (`reports`, Report Builder, ordered by `received_on desc`; a Check a report filters on is never `in_standard_filter`, or Desk drops the saved filter), the Connections (`links`, the donation under Customer) and a `documentation` property setter that points at your help.
6. **Check it** before it reaches a retailer: `python3 tools/check/check.py samples/s57_donation_intake`.

## What the retailer does

1. **Install the app.** It adds the donation, its workflow and lock, the receipt, the report, the Stock Entry field and the Connections. No setting, no role, no outside address.
2. **The lock is on from the install** (Desk › *Retail Save Rule* › *PP DON donation locked once its receipt is given*): a given receipt cannot be changed.
3. **Give Sales User** to the people at the donation door. A Sales Manager cancels a given receipt. Whoever makes the Material Receipt needs Stock User; add the Stock Entry Type *Material Receipt* if the site has none.
4. Put the charity's details on a **Letter Head** that the door attendant chooses in the print window.
5. **Find the Donations page** in Desk's search (from release 27.1.0 it is also in the *Retail* menu, in the app's group).
6. **Add a Notification** if it e-mails receipts (step 4).

## When the retailer changes the steps

The commonest change is a manager who checks each donation before its receipt. The administrator (a System Manager) makes it in the workflow's own form: search Desk for **Workflow** and open the one for donations.

1. **The role:** a role that is new to donations needs **Read** and **Write** on the donation, in **Role Permissions Manager**.
2. **Document States**, **Add row**: type *Area manager checked* as the **State** and choose **Create a new Workflow State**. **Only Allow Edit For** is the area manager's role, so that store staff cannot change the goods on the form after the check.
3. **Transitions**, **Add row** twice, both for that role: *Approve*, from *Received* to *Area manager checked*, with the **Condition** of the *Give receipt* row copied, so that a donation with no goods is not approved; and *Reject*, from *Area manager checked* back to *Received*.
4. Change the **State** of the *Give receipt* row from *Received* to *Area manager checked*. Leave its role and its condition as they are.
5. **Save.**

The area manager finds the donations in the **Donation** list. (The **Donations** page opens only for the roles the app gave rights at the install.) The donor stays on *No receipt yet* until **Give receipt**, and a donation printed before it says *Not yet a receipt*.

**A state after *Receipt given*,** for example *Filed*: the receipt stays a receipt, off *No receipt yet*, and its form stays closed.

1. **Document States**, **Add row**: the new state, with **Only Allow Edit For** *Sales User*, as on *Receipt given*. Set **Update Field** *finished_as* and **Update Value** *Receipt given*, so that a receipt given before this version (0.3.0) is marked as it moves on.
2. **Transitions**, **Add row**: from *Receipt given* to the new state, with an **Action** and the role that takes it. For a manager to cancel a receipt from there too, add a row for *Cancel* to *Cancelled*. **Save.**
3. Then add the state to the lock rule (**Retail Save Rule**, *From these workflow states on*, one state a line) and save it. The rule goes by the names of states. Without this line the form is closed, but a cell of the report, the list's **Edit**, an import or the API can still change the donation. An update that changes the rule, as 0.4.0 does, writes its states again: add yours once more after it.

Add no state after *Cancelled*: today's count goes by that state. (An update refuses a number card whose filters changed. To change a count, ship it under a new name and put that one on the page.) A donation at the check has no *Cancel*: reject it first. A step back from the check goes to *Received*, which clears the mark.

**An update from 0.2 or earlier changes the workflow.** A donation that is already past *Receipt given* has no mark, so after the update it would be on *No receipt yet* and print *Not yet a receipt*. So before the update, on any release:

1. Switch off the retailer's receipt Notification: a donation that comes back to *Receipt given* would send its receipt again. Bring each donation past *Receipt given* back to it (add a row for that step), and send each one that waits at an added step back to *Received*.
2. Update. Release 26.12.0 writes the workflow as the app ships it: add your steps again. Release 27.1.0 keeps your workflow: set **Update Field** *finished_as* on *Received* with no value, on *Receipt given* and on your state after it with the value *Receipt given*, and on *Cancelled* with the value *Cancelled*.
3. Move the donations on again, remove the added row, and switch the Notification on.

## Limits

- **The receipt states no value.** A valuation for a tax claim, or a scheme such as the UK's Gift Aid, is your version to build (and regulated).
- **Give receipt does not open the print by itself:** press **Print** after it (the donor receipt is the default).
- **The customer search is not narrowed to one company:** customers are shared across a site's companies.
- **The letter head is chosen in the print window**, as before: a donation does not yet carry its own company's letter head, nor a heading that follows it (on release 26.12.0 an update cannot add a field that reads a field the same update adds to Company or Letter Head; from release 27.1.0 it can, so this is a version you can build).
- **On release 26.12.0 an update keeps the form's old order:** it leaves an installed form's fields where they are and adds new ones at the end, so on a site updated there the donor is not first (a fresh install has it first). From release 27.1.0 an update lays the form in the manifest's order.
- **The donation is written in Desk**, at the donation door; a till key that takes it at the till is your version to build.
- **Some fields stay editable** after the receipt: the donor's phone, the e-mails and the notes. The receipt prints none of them. The customer's e-mail follows the customer, at the next save.
- **A duplicate copies the donation.** When you duplicate a Material Receipt, clear its Donation on the copy (a manifest's field cannot carry `no_copy`).
- **The link goes one way.** The stock entry names the donation, but the donation does not list its stock entries (a manifest's link may only list the app's records under a retailer's record). Filter the Stock Entry list by **Donation**.
- **Desk shows the prefix** on the states and buttons (*PP DON Give receipt*).
- **Before removing the app,** delete the retailer's Notifications on the donation.
- **A customer's name corrected before the receipt is given** does not reach the donation by itself: clear **Customer** on the form and choose it again. Change a customer on the form only: the list's **Edit**, an import and the API leave the first name standing. (Through the API, send `customer_name` empty with the new `customer`.)
- **A donation keeps the name of a customer who was erased since,** at every step. On a receipt that was given it is the charity's record. On a donation still at *Received*, clear **Customer** to take the name off: **Give receipt** would print it. When the retailer no longer needs a donation, a **System Manager** deletes it, once no stock entry names it (clear **Donation** there first).
- **The donor's details are personal data** the retailer keeps under its policy. Uninstalling removes the donations and the Stock Entry field; the install's export keeps a copy.
