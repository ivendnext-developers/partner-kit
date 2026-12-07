# S40 — Expiry and recall (`pp_rcl`): recalls, disposal on the record, goods-in

For a pharmacy, a grocery or any retailer that sells lots with an expiry date. A Recall Officer enters the regulator's notice and presses **Block these batches**: each lot is switched off at every till and store at once, each store's stock of it is found, and so are the customers it reached. **Move to quarantine** then moves every store's stock of those lots into its quarantine store in one press, and **Prepare the disposal** opens a **Disposal Record** already filled with the quarantine store, the reason and each lot with its count. Once the regulator's visit is recorded on it, **Make stock entry** takes the destroyed packs off the stock. Where the customer chooses a witness rule, recalled or expired stock is disposed of only against a Disposal Record carrying the regulator's visit. An **Expiry Worklist** lists the lots near expiry per store, with each lot's own price where it is marked down, and a goods receipt is refused when a lot has too few days left, unless its line carries the days of a **Letter of Undertaking**.

**Industries:** Grocery, Pharmacy

## Start from it

```bash
ivn new acme_recall --from s40
```

## What to change

What a partner usually changes:

- **The clocks and depth:** each recall class's start and completion time and how far it traces customers, in the settings record. They ship blank, so a notice fills no deadline until the customer sets them, and a blank depth fills *Consumer*, so every class traces customers until the customer chooses. A Kenyan retailer fills the PPB table:

  | Class | Start within | Complete within | Depth |
  |---|---|---|---|
  | Class I | 24 hours | 14 days | Consumer |
  | Class II | 72 hours | 21 days | Retail |
  | Class III | 120 hours | 28 days | Wholesale |

- **The witness:** who needs the regulator's visit (`witness_rule`, `witness_schedules`, `schedule_field` on `PP RCL Settings` in `manifest.json`). It ships as *No disposal*; a chain with listed schedules chooses *Items with a listed schedule*.
- **Goods-in:** the minimum shelf life (`min_shelf_days`), the near-expiry window (`near_expiry_days`) and the rules in `recall.py`.
- **The records:** the five record types, the Desk buttons, the save rules and the prints in `manifest.json`; `RCL_PREFIX` names them for the service.
- **Your service's address:** `allowed_urls` in `manifest.json` names the sample's test address; write your own.

More: the [recipe](../../recipes/expiry_recall.md).

**The customer sets:** the *Expiry and recall settings* (`PP RCL Settings`) record **Default** (the quarantine stores, each ticked *Is Rejected Warehouse* on its Warehouse, the ERP connector's own users, the minimum shelf life and the clocks) and the role *Recall officer* (`PP RCL Recall Officer`) for whoever runs recalls (and, in Desk's *Edit* on the *Stock* workspace, shortcuts to *Expiry worklist* and *Recall notice*: an app's own workspace is not in the menu): the role shows **Block these batches**, **Move to quarantine**, **Prepare the disposal** and **Make stock entry**, which the site's administrator also sees, so the first recall needs no grant. The customers supplied are health data, so give the role with care.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- First, in iVendNext Desk, make the *Expiry and recall settings* record `Default` with *Hours from UTC at your store* (-5 for New York), so the notice's *Blocked on* and *Traced on* read the store's time, not UTC's.
- Then, in Desk, enter a recall notice for one lot and press Block these batches.
- Sell that item at the till; the blocked lot is no longer offered.
- Close the till day when you are done.

## Versions

### 1.3.1

- The workflow opens laid out in the Workflow Builder: the manifest carries its picture (`workflow_data`) and each state's and step's box (`workflow_builder_id`). Nothing else changed. Manifest 0.4.1.

### 1.3.0

From the recall officer's and the stock officer's cold walks on a Kenyan pharmacy's demo site (manifest 0.4.0):

- **Prepare the disposal**, on a blocked recall notice, makes one disposal record per quarantine store holding the notice's lots: its store, *Reason* *Recalled*, and a line per lot with its item and the store's whole count from the stock ledger, and opens it. Its answer says to set each count to what was destroyed (0 for a lot not destroyed) before recording the visit: the counts lock at *Record the visit*. The recalled lot is filled in, never searched for: Desk's search hides a blocked lot, so the walk's record was saved without it. A store whose record (one naming the notice's lots) is still waiting for its stock entry gets no second one; where its counts differ from what the store now holds, the answer says both, and it says when the visit is recorded. After a part was taken off, a new press makes a record of what is left.
- **Make stock entry**, on a disposal record in *Visit recorded*, takes its lines off its store's stock with one submitted material issue naming the record (the disposal check then finds the visit), unblocking the lots only around that post and blocking them again whatever happens. It takes a lot's count off that store and lot only, and never more than the store holds of it (read from the stock ledger first: where the shop allows negative stock it would book). A line counted 0 is left out. A line with no lot, of an item tracked by lot, or more than the store holds, is refused before anything moves. A wrong line after the visit: your administrator deletes this record, then press Prepare the disposal again (the lock does not refuse a delete). Not answered in time, it says the stock may not have been taken off and to press again, which checks; pressed again after it booked, it names the stock entry. The record lists its stock entry under *Connections* (*Stock*).
- The notice's *Stock found per store* and the record's lines say to start a disposal with *Prepare the disposal*.
- *Move to quarantine*'s question points at *Stock found per store*; its answer names each store, its count and where it went (*Moved 9 from Westlands - WP, 10 from Nyali - WP into Quarantine - WP*, then *and 2 more stores*).
- *Signed form* says on the form that it is needed before *Record the visit*.
- The expiry worklist's *Refresh* shows each lot's own selling price valid today and its last day (*KES 680.00 until 23 Dec 2026*): the one on the shop's default selling list (Selling Settings), else the lowest in that list's currency. It sets *Action* to *Marked down* itself; a row set to *Marked down* by hand with no price goes back to *To check*. *Days left* leaves the grid to make room (the row still holds it); the store's column is narrower. The hint says what to do on a site without *Mark down*. The app's role reads Item Price, Price List and Selling Settings.
- Both new buttons are answered by one new service, `dispose` (`/press/dispose`): a partner adds its address to `allowed_urls`.

Not done, and why:

- Two services for the two buttons: two more secrets, addresses and consent lines; the record type sent says which button it is.
- *Make stock entry* on the workflow's *Record the visit*: a transition calls no service.
- Refilling a waiting record's lines: the app's role would need write on a record the officer edits; it creates records only, and reopens the waiting one.
- *Signed form* required once the officer is typed: one more refusal on a draft; its description says it instead.
- The price and its last day as two columns: the grid has no room for both.
- A preset *Reason* for a record made by hand: *Prepare the disposal* fills it; the options stay as they are.

### 1.2.0

From the stock officer's cold walk on a Kenyan pharmacy's demo site and the Handheld's (manifest 0.3.0):

- **Move to quarantine** on a blocked recall notice moves each selling store's stock of its lots into the store's quarantine store, one stock transfer per company: a blocked lot cannot be picked on a Desk transfer, so the recall stopped there. The app unblocks the lots only around its own transfers and blocks them again whatever happens; what a till sale whose day is still open has handed over is left for the day's close. Each store's progress record counts what was moved and reads *Done* when the store holds none; where a company has several quarantine stores, each store's stock goes to the one under the same parent warehouse, or to the one named on its progress record (*Quarantine store*).
- A goods receipt judges the lot's own expiry. *Pack expiry* is checked only when typed, so the Handheld, which has no such box, is no longer asked for it; the settings' *Pack expiry required* is hidden and no longer read (an update keeps a field's values, so it stays).
- The receipt's grid shows the lot, *Pack expiry* and *Letter of Undertaking (days)* beside the quantity (*Net Amount* and the line's *Accepted Warehouse* leave the grid to make room; the header keeps the warehouse). The days are the letter: the tick before them is hidden. *Serial Expiry Date* shows only for an item whose serial numbers carry an expiry.
- A check's refusal shows every reason that fits in the 140 characters Desk shows, not one and *(+1 more)*.
- An expiry worklist's rows show the product's name and its expiry, and only *Action* can be typed; its message reads *1 lot expires*.
- A disposal record finds its recall notice by the regulator's reference (*PPB/RC/2026/0415*), and the notice shows that reference wherever it is linked.

### 1.1.6

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get its own user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.1.5

- The goods-receipt check is titled *Goods receipt check*: a receipt refused only for the supplier's note number read *Shelf life at receipt*. The recall report and the disposal record print every word through `_()` (a site's own language) and in the reader's direction (`dir="auto"`). Manifest 0.2.4. The service is unchanged.

### 1.1.4

- *Try it at the till* starts with the *Expiry and recall settings* record `Default` and the store's hours from UTC: without it the notice's *Blocked on* and *Traced on* read UTC's time, a day late in an American evening. The service and the manifest are unchanged.

### 1.1.3

- Desk shows plain names (Recall notice, Disposal record, Expiry worklist, Visit recorded) through the manifest's `translations` block, so a search for *recall* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.3.

### 1.1.2

- Manifest 0.2.2. A goods receipt with a short-dated lot and no supplier's number shows the shelf-life reason, with the missing number counted after it (*+1 more*), so the check's title and its reason agree. **Block these batches** also shows for the site's administrator, as the role *PP RCL Recall Officer* is empty after the install.

### 1.1.1

- Words only, manifest 0.2.1: the manifest says store or site where it said shop. The service is unchanged.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.2

- Its manifest is now 0.1.2. A recalled lot moved to a store that is not a quarantine store is left to the till's own refusal, which says where it may go (*It can leave only by a Material Issue, a move into a quarantine store … or a return to the supplier*): the app adds no second sentence about the regulator's visit. An issue of a recalled lot, and an expired lot leaving quarantine, are still disposals.

### 1.0.1

- With no settings record every check allows and a recall still blocks its lots; the witness rule ships as *No disposal*; the two receipt ticks ship off and Kenya's clocks ship blank; when the service is down the checks go on and are flagged, unless the customer chooses to refuse.

### 1.0.0

- First version in the kit: a recall that blocks lots at every till and traces stores and customers; disposal only with the regulator's visit on record.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say the install makes the app's own user (POS 2.1.0.667 or later).
