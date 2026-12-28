# Glasses and lenses

An optical store keeps each customer's eye prescription, sells lenses against it, and follows the glasses through the lab until the customer collects them. This recipe gives the retailer prescriptions and lab orders as records in Desk, with a workflow and a job sheet for the lab. It adds one check at the till: the cashier can take payment for a lens line only when the customer has a prescription of that kind in date. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants an optical store's back office and its one till rule without code inside the retailer's iVendNext.

**Reference implementation:** `samples/s42_optical_prescriptions/`.

**When to use it.** The store sells frames, spectacle lenses and contact lenses, and its optometrists test eyes in the store or the customer brings another practice's prescription. Many markets require a fitted prescription in date before a store sells contact lenses, and a store wants the same for prescription spectacle lenses. For a medicine's prescription with fills and a pharmacist, see S39 (*Pharmacy counter*); for an age check, S37.

**The four rules, here.** No code runs inside the retailer's iVendNext. One address is called, your service, and only when the cashier presses Checkout. The service reads two fields of a prescription (its kind and *Valid until*), never a lens value, and writes nothing. It never changes the money: it allows the sale or refuses it in the cashier's words.

**Who needs a licence** for *Glasses and lenses*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the optometrist, the staff and the cashier see

1. The optometrist opens **Prescription**, picks the customer, chooses *Spectacles* or *Contact lenses*, and fills the test date, **Valid until** and each eye's values.
2. The cashier rings frames and lenses for the customer and presses **Checkout**. The till refuses a lens line for a customer with no prescription of its kind in date: *"Line 2: Single vision lens needs a spectacle prescription for this customer. Attach the customer or enter it in Desk, then try again."* One that ran out names its last day: *"…: the customer's contact lens prescription ran out on 18 Sep 2026. Enter the new one in Desk, then try again."* The till never asks about a frame alone, solutions, or plano lenses in a group marked *Not needed*.
3. Staff open **Lab Order**, choose the prescription (its customer and lens values come with it, read only), and fill the lab, frame, lenses, coatings, fitting heights, the store to collect at, the sale and the due date. They print the **job sheet** for the lab.
4. The order moves by its buttons: **Send to lab**, **Back from lab** (*Ready to collect* is ticked), **Hand over** (*Closed*), or **Cancel**; **Send back to lab** for a remake. **Lab orders to chase** lists every open order, the oldest due first.

![Checkout refused on a demo site: a pair of spectacle lenses for a customer with no spectacle prescription](../samples/s42_optical_prescriptions/screenshots/05_till_refused.png)

![The customer's spectacle prescription, entered in Desk on a demo site](../samples/s42_optical_prescriptions/screenshots/06_prescription.png)

![The lab order made from it, ready to collect, on a demo site](../samples/s42_optical_prescriptions/screenshots/08_lab_order.png)

![The lab order's job sheet](../samples/s42_optical_prescriptions/screenshots/09_job_sheet.png)

## Prescriptions

Add a record type for prescriptions, numbered (`format:OPT-RX-{#####}`). Its required fields are what the till's rule reads:

```json
{"fieldname": "customer", "fieldtype": "Link", "options": "Customer", "reqd": 1},
{"fieldname": "kind", "fieldtype": "Select", "options": "Spectacles\nContact lenses", "reqd": 1},
{"fieldname": "test_date", "fieldtype": "Date", "reqd": 1, "default": "Today"},
{"fieldname": "valid_until", "fieldtype": "Date", "reqd": 1},
{"fieldname": "customer_email", "fieldtype": "Data", "options": "Email", "fetch_from": "customer.email_id"},
{"fieldname": "remind", "fieldtype": "Check", "default": "1"}
```

then each eye's sphere, cylinder, axis, addition, prism, base and visual acuity, the distances between pupils, a contact lens's base curve and diameter, notes and a scan (an *Attach*: keep *Is Private* ticked). Permissions: your optometrist role writes; **Sales User** reads, reports and prints; your integration role reads. Add a Connections link from **Customer** (`links`, group *Optical*).

## Lab orders

A second record type, numbered (`format:OPT-LAB-{#####}`), linked to its prescription. Copy the customer, the e-mail and the lens values from it with `fetch_from: "prescription.<field>"` and `read_only: 1`: the order carries what it prints (the print readers do not serve the record types a package adds). Add two read-only ticks that the workflow sets, *Ready to collect* and *Closed*. You need them for two reasons. A manifest's notification goes by e-mail or the bell only, so an SMS or WhatsApp message to the customer is a Notification that the retailer sets up on the tick. And the install adds a report before the workflow's state field exists:

```json
"workflows": [{"name": "PP OPT Lab Order", "document_type": "PP OPT Lab Order",
  "states": [{"state": "PP OPT Ordered", "allow_edit": "Sales User"},
             {"state": "PP OPT Sent to lab", "allow_edit": "Sales User", "update_field": "ready_to_collect", "update_value": "0"},
             {"state": "PP OPT Ready to collect", "allow_edit": "Sales User", "update_field": "ready_to_collect", "update_value": "1"},
             {"state": "PP OPT Collected", "allow_edit": "System Manager", "update_field": "closed", "update_value": "1"},
             {"state": "PP OPT Cancelled", "allow_edit": "System Manager", "update_field": "closed", "update_value": "1"}],
  "transitions": [
    {"state": "PP OPT Ordered", "action": "PP OPT Send to lab", "next_state": "PP OPT Sent to lab", "allowed": "Sales User", "allow_self_approval": 1},
    {"state": "PP OPT Sent to lab", "action": "PP OPT Back from lab", "next_state": "PP OPT Ready to collect", "allowed": "Sales User", "allow_self_approval": 1},
    {"state": "PP OPT Ready to collect", "action": "PP OPT Hand over", "next_state": "PP OPT Collected", "allowed": "Sales User", "allow_self_approval": 1},
    {"state": "PP OPT Ready to collect", "action": "PP OPT Send back to lab", "next_state": "PP OPT Sent to lab", "allowed": "Sales User", "allow_self_approval": 1},
    {"state": "PP OPT Ordered", "action": "PP OPT Cancel", "next_state": "PP OPT Cancelled", "allowed": "Sales User", "allow_self_approval": 1},
    {"state": "PP OPT Sent to lab", "action": "PP OPT Cancel", "next_state": "PP OPT Cancelled", "allowed": "Sales User", "allow_self_approval": 1},
    {"state": "PP OPT Ready to collect", "action": "PP OPT Cancel", "next_state": "PP OPT Cancelled", "allowed": "Sales User", "allow_self_approval": 1}]}]
```

- *Sent to lab* unticks *Ready to collect*, so the customer hears again when a remake (*Send back to lab*) is back; *Cancel* closes an order at any step before *Collected*, one the customer never collects included.
- `allow_self_approval: 1` lets whoever made the order move it. A step that says nothing is `0` on today's POS, and takes Desk's setting, `1`, from its next update. So every step here names it.
- A report on `closed = 0` lists the open orders. ⚠ Never mark `closed` (or any field a report filters on) `in_standard_filter`: Desk moves a saved filter on a standard-filter field into that field, and an unticked tick filters nothing, so the report lists closed orders too (measured).
- Add your print formats: the job sheet, which is the lab order's default, and the prescription sheet, which is the prescription's default (a `default_print_format` property setter on each record type). Then *Print* never opens the plain layout. Print each power through a small macro, signed to two places (`-1.00`, `+2.00`, `0.00`), as the lab and the patient read it: a field's standard format (`doc.get_formatted`) prints a whole number without its decimals (`-1`). Name the eyes *Right eye* and *Left eye*. Put a contact lens's values inside `{% if doc.kind == "Contact lenses" %}`, so a spectacle prescription prints no base curve or diameter at 0.
- A state's *who may edit* is a screen rule: over the record API anyone with write can change an order in any state.
- The states and actions are site-wide records: your install makes them and your uninstall removes them.

## When the retailer changes the steps

The workflow is the retailer's to change in the Workflow Builder (the lab orders' list, **⋯**, **Settings**, **Workflow**, then the workflow's **⋯**, **Edit**), and nothing in this app stands in the way: the service reads no lab order, and *Lab orders to chase* asks for the app's own tick, *Closed*, never for a state's name. So:

- An order waiting in a state of the retailer's own stays on the list until **Hand over** or **Cancel** closes it, and one moved on after *Collected* stays off it.
- *Ready to collect* keeps its tick in a state added after it, and the customer hears once. Checked before the customer hears? Add the state before *Ready to collect*.
- Every arrow that would go past the new state starts from it instead, with its role. An order waiting in it has only the arrows that start there: give it **Send back to lab** and **Cancel** too, or staff cannot send a remake from it. Never rename or delete the app's own states and actions. From release 27.1.0 an update keeps the retailer's changes; on 26.12.0, one that changes the workflow writes over them.

Keep it so in your copy: a report, a Notification or a service that must know whether an order is open reads *Closed*. More: [approvals](approvals.md).

## Settings

Add a settings record type. Its record *Default* has the retailer's **hours from UTC**, because the retailer's day decides whether a prescription is still in date.

## Steps

1. **Add the records above**, and a mark on Item Group and Item:

   ```json
   {"dt": "Item Group", "fieldname": "pp_opt_needs", "fieldtype": "Select", "label": "Sold against a prescription",
    "options": "\nSpectacles\nContact lenses\nNot needed", "insert_after": "parent_item_group"}
   ```

   An item's mark is the one on the item, else its template's (a variant does not inherit a field its template gained later), else the nearest group above it with one; *Not needed* frees it.
2. **Add the check before payment** ([rule guard recipe](rule_guard.md)), and a feed registration for the app's user:

   ```json
   "extension_subscriptions": [{"key": "check", "point": "check", "label": "Prescription check",
     "endpoint_url": "https://your-service.example/opt/check", "timeout_seconds": 4, "down_answer": "allow_and_flag"}]
   ```

3. **Write the service** (`samples/s42_optical_prescriptions/optical.py` and `service/app.py`, standard library). For each check:
   - check the signature (the subscription's secret);
   - a refund that sells nothing is allowed at once;
   - give the whole answer one time, counted from the call's arrival, and at least a second under your `timeout_seconds`: the till's wait also holds the way there and back and a function's cold start. The sample takes 3 seconds of 4, and answers 503 at once when they are over;
   - read side by side, with the app's user: the settings *Default*, the item groups with their mark (`lft`, `rgt`), and the sold items with their own mark and their template's (one read: the field `variant_of.pp_opt_needs as template_needs`), kept for a minute;
   - if no sold line is marked, allow without reading a prescription;
   - otherwise read the sale customer's prescriptions with `fields=["kind","valid_until"]` and `filters=[["customer","=",…]]` in the request's body, each as JSON text (`json.dumps([...])`; iVendNext answers 500 to a list there), so no customer's name is in an address, and never keep them; a record without those two fields (a bare *select* right) is a 503, never a refusal, and so is an item or group answered without its mark;
   - refuse the first marked line whose kind has no prescription valid until the retailer's today or later (not the test date: Desk stamps it by the site's time zone, so a bound on it could refuse this morning's eye test), naming the last day one ran out if it did; sentences at most 140 characters.
4. **Check it before it reaches a retailer:** `python3 tools/check/check.py samples/s42_optical_prescriptions`.

## What the retailer does

1. **Install the app.** The install adds the records, the mark, the workflow, the job sheet, the report, the roles and the check, which runs at Checkout in every store.
2. **Give the optometrist role and Sales User** to whoever writes prescriptions (Sales User reads customers for the picker and has the lab order's buttons); store staff keep **Sales User**. Whoever chooses a lab order's **Lab** (a supplier) also needs a role that can see suppliers, such as **Stock User** or **Purchase User**. To link the till sale on a lab order (its **Sale**), give your optometrist role *Select* on **POS Invoice** in Role Permissions Manager: without it, *Sale* offers no sale and the order saves without one.
3. **Check the app's reads** in the manifest. The install made a separate user for the app, `pp_opt@integration.example` (or `pp_opt@integration.invalid` where an install before release 27.1.0 made it), with the role *PP OPT Integration* and, from `role_rights`, a plain **Read** on **Item Group** and **Item**; the retailer's administrator gives nothing (POS version `2.1.0.691` or later). The site connects a hosted service itself, after the install or an update (**Connect again** only if the site could not reach the app, or a key was lost or changed).
4. **Fill in the settings** (*Default*: hours from UTC) and **mark the lens item groups**.
5. **Tell customers** with Notifications that the retailer sets up. A manifest's notification goes by e-mail or the bell only, so SMS and WhatsApp are always the retailer's own. A Notification that the retailer sets up may carry a condition: *Lab Order*, **Value Change** on **Ready to collect**, condition `doc.ready_to_collect in (1, "1")` (the workflow writes the tick as text, `"0"` or `"1"`, so a bare `doc.ready_to_collect` also fires on the remake's untick), to **Customer's e-mail**; *Prescription*, **Days Before** **Valid until** (30 days), condition `doc.remind`, to **Customer's e-mail**. Desk fills the e-mail from the customer whenever it is empty, so untick a prescription's **E-mail reminders** to send it none; the SMS channel works the same way through iVendNext's SMS gateway.

## Limits

- **Answered at Checkout**, not when the line is entered. A sale booked on the Desk POS screen or through the API is refused while the check is on: *"This sale needs a partner's check before it is paid. Ring it up on a till."* A Sales Invoice made in Desk is not checked.
- **One check on a POS Profile**, 10 seconds together with the profile's others.
- **When the service is down, or iVendNext does not answer it within 3 seconds,** the sale is paid and flagged for review (`allow_and_flag`); offline, the same.
- **A lab order's copied values** are its prescription's at the order's last save.
- **A newer eye test** does not stop the older prescription's reminder: untick the older one's **E-mail reminders**.
- **An insurer's or optical plan's share** of the payment is a payer's split, not this recipe's.
- **One person to a customer record.** The check passes a line on any prescription of the sale's customer, so a family sharing one record shares its prescriptions. Never enter a prescription on your walk-in customer: every walk-in sale would pass.
- **One time zone per site:** *Hours from UTC* applies to every store of the site.

## Technical notes

### What the service is sent and reads

- **What the till sends.** Each Checkout, and each refund the till pays, sends the priced transaction: lines with their item groups, totals, store, till, the cashier's user, the customer and the sale's details. An app installed on release 27.1.0 or later is sent the cashier's user empty: this app does not ask for it. The consent the System Manager reads lists exactly these.
- **The service reads** the settings, the item groups' and the items' marks, and the customer's prescriptions' kind and *Valid until*; it writes nothing and keeps nothing about a prescription. The app's user has a read on the prescription record type, so its key could read a whole prescription: the service asks for two fields, and the card says so. That a customer has a spectacle or contact lens prescription, and until when, is health-related personal data: say so on the card, and host the service where the retailer's rules allow.
