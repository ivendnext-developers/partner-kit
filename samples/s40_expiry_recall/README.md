# S40: Expiry and recall (`pp_rcl`)

This sample is for a pharmacy, a grocery or any retailer that sells lots with an expiry date. It covers recalls, disposal on the record, and goods-in.

- A Recall Officer enters the regulator's notice and presses **Block these batches**. The app switches off each lot at every till and store at once. It finds each store's stock of the lot, and the customers that the lot reached.
- **Move to quarantine** then moves every store's stock of those lots into that store's quarantine store, in one press.
- **Prepare the disposal** opens a **Disposal Record** already filled in with the quarantine store, the reason, and each lot with its count.
- Once someone records the regulator's visit on the Disposal Record, **Make stock entry** takes the destroyed packs off the stock.
- Where the customer chooses a witness rule, recalled or expired stock can leave only against a Disposal Record that has the regulator's visit.
- An **Expiry Worklist** lists the lots near expiry in each store, with each lot's marked-down price where it has one.
- The app refuses a goods receipt when a lot has too few days left, unless its line has the days of a **Letter of Undertaking**.

**Industries:** Grocery, Pharmacy

## Start from it

```bash
ivn new acme_recall --from s40
```

## What to change

What a partner usually changes:

- **The clocks and depth:** for each recall class, the start time, the completion time, and how far the app traces customers, in the settings record. They ship blank, so a notice fills in no deadline until the customer sets them. A blank depth fills in *Consumer*, so every class traces customers until the customer chooses otherwise. A Kenyan retailer fills in the table of the PPB (Kenya's Pharmacy and Poisons Board):

  | Class | Start within | Complete within | Depth |
  |---|---|---|---|
  | Class I | 24 hours | 14 days | Consumer |
  | Class II | 72 hours | 21 days | Retail |
  | Class III | 120 hours | 28 days | Wholesale |

- **The witness:** who needs the regulator's visit (`witness_rule`, `witness_schedules`, `schedule_field` on `PP RCL Settings` in `manifest.json`). It ships as *No disposal*; a chain with listed schedules chooses *Items with a listed schedule*.
- **Goods-in:** the minimum shelf life (`min_shelf_days`), the near-expiry window (`near_expiry_days`) and the rules in `recall.py`.
- **The records:** the five record types, the Desk buttons, the save rules and the prints in `manifest.json`; `RCL_PREFIX` names them for the service.
- **Your service's address:** `allowed_urls` in `manifest.json` names the sample's test address; write your service's address.

More: the [recipe](../../recipes/expiry_recall.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:**

- the *Expiry and recall settings* (`PP RCL Settings`) record **Default**: the quarantine stores (each with *Is Rejected Warehouse* ticked on its Warehouse), the users that the ERP connector signs in as, the minimum shelf life and the clocks;
- the role *Recall officer* (`PP RCL Recall Officer`), for whoever runs recalls. The role shows **Block these batches**, **Move to quarantine**, **Prepare the disposal** and **Make stock entry**. The site's administrator also sees these buttons, so the first recall needs no grant;
- shortcuts to *Expiry worklist* and *Recall notice*, added with *Edit* on Desk's *Stock* workspace, because on release 26.12.0 an app's workspace is not in the menu (from release 27.1.0 it is in the *Retail* menu, in the app's group).

The list of customers who received a recalled lot is health data, so give the role with care.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- First, in iVendNext Desk, make the *Expiry and recall settings* record `Default` with *Hours from UTC at your store* (-5 for New York), so the notice's *Blocked on* and *Customers last traced* read the store's time, not UTC's.
- Then, in Desk, enter a recall notice for one lot and press Block these batches.
- Sell that item at the till; the till no longer offers the blocked lot.
- Close the till day when you are done.

## Versions

### 1.4.0

With manifest 0.5.0.

- **The app speaks Arabic.** Its records, help texts, buttons and two printed sheets carry Arabic in the manifest (`translations`), and the service answers each check and button in the language Desk sends with the call (`lang`). A language with no words reads English, as before.
- What the app writes for people to read (*What the app did* on a lot, a worklist's *When* and *Lot's price*, the ERP connector's check fields) is in the language of whoever pressed. A status, a depth and an action are stored as before and shown in the reader's language. The notice about a recall due tomorrow stays in English: a site takes no translated text in a notice.
- The recall sheet is headed *Recall notice*, says *Blocked on* and *What the app did*, and both sheets print the app's own words where the site has another sense for one (*Recall*, *Received*, *Store*).
- The sentences and their Arabic are in `words.py`. To add a language, add its map there and its entry in the manifest; `tests/test_words.py` fails while a sentence is missing.
- No new right. Move the service first. In a copy, take `words.py` (new; name it in app.json's `package`), `recall.py`, `service/app.py`, `tests/`, and the manifest's `translations` and `print_formats`.

### 1.3.12

- **Controlled stock no longer leaves quarantine with no visit on record when its class stands on its medicine or its group.** Where the regulator's visit is needed for *Items with a listed schedule*, the service read the item's own schedules alone (since 1.0.0). Pharmacy counter also takes a class from the item's template and from its item group, so a strength of a controlled medicine, one with a limit of its own included, was written off, moved out of quarantine or counted away with no visit asked for. Now a listed schedule counts wherever it stands: on the item, on its template, on its item group or on a group above (`schedules` and `listed_groups` in `service/app.py`, `witnessed` in `recall.py`).
- ⚠ **Every one counts, so the visit is asked for more often than Pharmacy counter asks for a prescription.** A strength or a group that the retailer put in a lighter class is asked for it too, while the medicine or the group above has the listed schedule. The app's role has no right to read which class takes which place (Pharmacy counter's own records). To leave one out, put the listed schedule on each strength, or on each lower group, that needs the visit, and take it off the template or the group above; a strength added later then needs its own. First take *Drug schedules* out of **Item Variant Settings**, if it is there: otherwise each save of the medicine writes its rows over its strengths'. If the list is blank, any schedule counts, one that only sets a limit too: with *No more than 20* on a wide group, ordinary medicines are asked for the visit, so write the controlled ones in **Schedules that need the visit**. The refusal says so when the schedule is on the template or on a group.
- It reads one more thing of an item, its template's name, and asks the site which item groups have a listed schedule and which items stand under them. No new right: the site lists the groups' names to every Desk user, and lets the question name a field that the answer does not show.
- **Test connection** on both checks also asks whether the app may list the item groups. The reads for a disposal's record and those for its items now run side by side, so a site far from the service pays for one wait.
- **The role *Recall officer* can choose a lot and a store.** With that role alone, Desk's search refused both (*Insufficient Permission for Batch*), so the person named for recalls could not put a lot on a notice. The manifest gives the role *Read* on Batch and Warehouse; the update asks the retailer's administrator to agree once more. Manifest 0.4.11.
- A receipt's refusal says *1 day left*, not *1 days left*.
- In a copy of S40, take `recall.py`, `service/app.py` and `tests/` again, and the two new rows of the manifest's `role_rights`.

### 1.3.11

- **When the site refuses the app's key, the customer's own setting decides whether goods can be received, moved and counted.** With a key the site refuses, or a *Read* right taken away (other than on Item, below), the three checks refused every goods receipt, stock entry and stock count in the app's words (since 1.0.0), so *When the service is down* could not let them go on. Now they answer 403, as a service that is down does, and that setting decides. ⚠ The app comes with *Let it go on and flag it for review*. In that state it does not judge a short-dated receipt, a disposal with no visit, or a count that lowers such stock, where it refused them before. iVendNext itself still refuses to receive an expired or a blocked lot, or to move one to another store (measured on release 26.12.0; at receipt an expired lot follows the customer's **Stock Settings** from 27.1.0). Desk's *Sales to review* lists each document that went on. The person who submits reads only that the check did not answer; **Test connection** says why. A customer who wants them stopped sets each check to *Stop until the service answers*, which stops an ERP connector's documents too.
- **A receipt is no longer let through unseen when the app's role has lost *Read* on Item.** The site still lists the items' names to every app, so there was no error: each item looked like one with no expiry date, and a short-dated lot went in with no flag. That is now a right lost, like the others, and **Test connection** says so. **Block these batches**, **Make stock entry** and **Refresh** say that the app may not read what it needs: a blocked lot with no expiry date would have been saved, and iVendNext would have written a guessed date into it.
- The answer is not kept: once the key is right, the same document is judged at its next submit. The refusal was kept for 5 minutes.
- A read that the site answers with an error (such as a field of the app that was deleted) is now *down* too, where it was a refusal. Every other refusal stays as it was.
- The service alone: in a copy, take `service/` and `tests/` again. The manifest is unchanged.

### 1.3.10

- **Test connection says when the site refuses the app's key.** With no key, goods receipts, stock entries and stock counts go on flagged, or stop, as the retailer chose in *When the service is down*. With a key the site refuses, or a *Read* right taken away, the checks refuse them. Each button says that the app is not set up or may not read. The test still said *Passed*. It now reads the record types that a call there reads (`readable` in `service/app.py`), asked for a record that is not there, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a *Read* right. The test writes nothing, so a lost right to write does not show. One right does not show: a *Read* on Item taken away, since the site still lets every app list its items' names. Nothing else the service answers has changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.3.9

- **A lot's supplier no longer reaches the service, nor a notice's customers at *Move to quarantine*.** iVendNext answers a `PUT` with the whole record as saved. So each lot that the app blocked, or unblocked for its own stock entry and blocked again, came back whole, its supplier with it (since 1.0.0). *Block these batches* (since 1.0.0) and *Move to quarantine* (since 1.2.0) also read the notice whole and got it back at the save, with the customers already traced. Now every save goes through `bulk_update`, which answers only what the site refused (`save` in `service/app.py`), and the notice is read without its tables (`notice`).
- **An item's cost still reaches the service, with each stock entry that the app makes** (*Move to quarantine* makes one per company, *Make stock entry* one per disposal record). iVendNext answers with the whole entry, and release 26.12.0 has no call that makes a record and answers its name alone (from release 27.1.0 `insert_many` does; this sample does not use it yet). The service does not use the cost or keep it. Say so where you say what leaves the site.
- ***Prepare the disposal*, once every pack is destroyed or sold,** says that no stock is left, and names the stock entry that took it off. It said to press *Move to quarantine* first. A pack that a customer gave back on a till day still open is named, with what to press after the close.
- ***Move to quarantine* in a chain:** an answer holds 280 characters, and many stores' names cut off *Press again after the day's close*. What a person does next now comes before what was moved. Where the names do not fit, the stores that need someone's hands keep their first names and the other lists are totals (*Moved 270 from 30 stores into …*). *Recall store progress* has every store.
- *Refresh* no longer writes the worklist's store and counts to the service's log.
- In a copy of S40, take `recall.py`, `service/app.py` and `tests/` again. Of the manifest only the description changed (0.4.10).

### 1.3.8

- **A stock entry or count no longer reads an item's costs, suppliers or customers' codes.** Where the regulator's visit is needed for *Items with a listed schedule*, each stock entry and each stock count read the whole record of every item on it (since 1.0.0). The service used only the schedule field. Now it asks for that field alone (`schedules` in `service/app.py`). The field may be a table or a plain one, so it asks twice: iVendNext leaves a table out of a list read, and then the table's own two columns are asked for by name. Every entry and count is stopped or let through as before, but for one fault: with the schedule in a plain field, an item that had none was refused, as if the field were missing (a record read leaves an empty field out). It is now let through. A table that has no *schedule* column, or one that the app's role may not read, is refused in words, where it used to let every item through.
- **The worklist's *Lot's price* is what the till charges for one stock unit, on the shop's default selling list.** Two things changed. A lot priced by the box and by the tablet showed the lowest price, with no unit. It now shows the stock unit's, and a price in another unit names that unit (*KES 680.00 per Box*) when it is the only one. When a second price starts before the first has ended, the worklist showed the lower one. It now shows the one with the newest *Valid From*, as the till charges.
- **Where the regulator's visit is needed, a step the customer adds to the *Disposal* workflow holds the stock.** A disposal record that waits in a state of the customer's own is named with that state, in the refusal and in the answer of *Prepare the disposal*. Stock leaves only at *Visit recorded*, so add a step before it, or use one after it once the stock entry is made, and list that state on the save rule *Disposal locked once the visit is recorded* too, or its counts can change again.
- The five save rules and the app's menu in Desk have plain names. The report *Lots with no expiry date* shows for the *Item Manager* alone: iVendNext lets no other role report on lots, so for a stock manager its menu row opened the plain list of every lot. The worklist lists the same lots for them. Manifest 0.4.9.
- In a copy of S40, take `recall.py`, `service/app.py`, `tests/` and the manifest's `translations` and `reports` again.

### 1.3.7

- **A price made for one customer or one supplier never leaves the site.** Since 1.3.0, *Refresh* on the expiry worklist asked for every selling price of the store's near-expiry lots, those made for one customer or one supplier included. It did not ask whose price it was, and the service kept none. Now the read itself leaves them out (`GENERAL` in `recall.py`), and asks for no field that the worklist does not use. A whole price list that a retailer keeps for one customer is a selling list like the others, so its lots' prices are still read.
- **A lot with only a customer's or a supplier's price no longer reads *Marked down*.** The worklist took that price for the lot's own and showed it as the price for everyone. When the lot had the store's own price too, the customer's or supplier's could be shown in its place. Press *Refresh* on a worklist to correct its lines.
- In a copy of S40, take `recall.py`, `service/app.py` and `tests/` again. Of the manifest only the description changed (0.4.7).

### 1.3.6

- **Packs of a recalled lot stayed on the shelf** (*Move to quarantine* since 1.2.0; the lists since 1.0.0). Some till sales keep a lot record that moves no stock, beside the one that does, and the app took each for a sale on a till day still open, or for packs gone:
  - an order handed over: as many packs stayed as were handed over, for good. Of 10 packs with 5 handed over, the press moved none;
  - a pick list for an order: its packs were read as gone, and the store's progress read *Done*;
  - a sale with something to collect later: its packs were read as handed over, and the customers' list named a customer who did not have them.

  Now each pack that left counts once, in the stock found, the move, the disposal and the customers' list (`recall.py` `read_as`, `service/app.py` `ledger`).
- iVendNext itself refuses to move packs that a sale to be collected later reserves, and as many as such a sale took at once. *Move to quarantine* now moves the rest and says which store must carry how many to quarantine by hand. A refund of that sale before it is collected frees them for the next press.
- **Already ran a recall?** If *Move to quarantine* said *Sold on a till day still open, so left in place* and a press after the close moved nothing, this was why; packs on a pick list were not mentioned at all. On every recall since, a closed one too, press *Block these batches*, then *Move to quarantine* (it shows on a notice whose *Status* is *Blocked*).
- A pack a customer gives back on a till day still open is named in *Move to quarantine*'s answer, and that store does not read *Done* until it is moved after the close.
- *Start by*, *Complete by* and *Depth* follow a corrected class or received time at the next *Block these batches*, while each is still what the app wrote. One that a person typed stays (`recall.py` `follow_clock`; the notice's hidden field `worked_out` keeps what the app wrote).
- *Customers last traced* (it read *Last traced*) is the time of the customers' list alone: *Move to quarantine*, which traces nobody, no longer moves it.
- *Block these batches* shows only on a notice that has lots. *Issued by* and the disposal's authority name no industry.
- Every long list in a read is cut by its bytes: a customer's site refuses a request line over 4,094 bytes. The recall report prints the time of the customers' list only when there is one. Manifest 0.4.6.

### 1.3.5

- From the cold walk of 14 Dec (`KITAPPSOWED3`): *Refresh* answers in one line (*Refreshed: 6 lots near expiry in Thika Road, 1 past its date, 1 due today.*); each line's new **When** (*Past its date (11 Dec)*, *Today, 14 Dec*, *Tomorrow, 15 Dec*, *In 3 days, 17 Dec*) is in the grid in place of Qty and Expires, which stay on the line (Store stays: a worklist for every store lists a lot once a store), so nothing is cut at 1440 px; the lot's price drops the year. A field added to the app's own line: the services stay switched on.

### 1.3.4

- From the cold re-walks of 14 Dec: the worklist's help and its *Lot's price* column say to press **Refresh** after a *Mark down* to see the new price there (the worklist is what its last Refresh read). Help words only: the services stay switched on.

### 1.3.3

- From the cold re-walks of 14 Dec: The worklist's help says where the arrow is: press the row, then the → at the right of its *Lot* in the open row; the lot opens, with *Mark down* there. Manifest only.

### 1.3.2

- The expiry worklist: *Refresh* fills the list and says nothing more, so no box covers the rows (the rows are the answer). The table's words say to choose the store and save first (*Refresh* appears on a saved worklist), and to open a lot by pressing its row, then the arrow beside its *Lot* (the row's own pencil edits the row). *Lots with no expiry date* (it read *Medicine lots…*) shows only when it has rows, so a supermarket with none never meets it. Manifest 0.4.2; the service changed. From the supermarket walk of 10 Dec.

### 1.3.1

- The workflow opens already laid out in the Workflow Builder. The manifest carries the workflow's picture (`workflow_data`) and the box for each state and step (`workflow_builder_id`). Nothing else changed. Manifest 0.4.1.

### 1.3.0

From the recall officer's and the stock officer's first-time walk-throughs on a Kenyan pharmacy's demo site (manifest 0.4.0):

- **Prepare the disposal**, on a blocked recall notice, makes one disposal record for each quarantine store that has the notice's lots, and opens it. The record has its store, *Reason* *Recalled*, and a line for each lot with its item and the store's whole count from the stock ledger. The answer says to set each count to what was destroyed (0 for a lot not destroyed) before recording the visit, because the counts lock at *Record the visit*. The app fills in the recalled lot, so nobody has to search for it: Desk's search hides a blocked lot, so the walk's record was saved without it. A store whose record (one that names the notice's lots) is still waiting for its stock entry gets no second one. Where that record's counts differ from what the store now has, the answer gives both, and says when the visit was recorded. After part of the stock was taken off, a new press makes a record of what is left.
- **Make stock entry**, on a disposal record in *Visit recorded*, takes its lines off its store's stock with one submitted material issue that names the record. The disposal check then finds the visit. The app unblocks the lots only around that posting, and blocks them again whatever happens. It takes a lot's count off that store and lot only, and never more than the store has of it. It reads the stock ledger first, because where the retailer allows negative stock, the site would book it. The app leaves out a line counted 0. Before anything moves, it refuses a line with no lot for an item tracked by lot, or a line for more than the store has. If a line is wrong after the visit, your administrator deletes this record; then press Prepare the disposal again (the lock does not refuse a delete). If the button does not answer in time, it says that the stock may not have been taken off, and to press again, which checks. If you press it again after it booked, it names the stock entry. The record lists its stock entry under *Connections* (*Stock*).
- The notice's *Stock found per store* and the record's lines say to start a disposal with *Prepare the disposal*.
- *Move to quarantine*'s question points at *Stock found per store*; its answer names each store, its count and where it went (*Moved 9 from Westlands - WP, 10 from Nyali - WP into Quarantine - WP*, then *and 2 more stores*).
- *Signed form* says on the form that it is needed before *Record the visit*.
- The expiry worklist's *Refresh* shows each lot's selling price that is valid today, and its last day (*KES 680.00 until 23 Dec 2026*). It is the price on the retailer's default selling list (Selling Settings), or else the lowest price in that list's currency. *Refresh* sets *Action* to *Marked down* itself. A row that someone set to *Marked down* manually, with no price, goes back to *To check*. *Days left* leaves the grid to make room (the row still has it), and the store's column is narrower. The hint says what to do on a site without *Mark down*. The app's role reads Item Price, Price List and Selling Settings.
- One new service, `dispose` (`/press/dispose`), answers both new buttons. A partner adds its address to `allowed_urls`.

Not done, and why:

- Two services for the two buttons: they would need two more secrets, addresses and consent lines, and the record type sent already says which button was pressed.
- *Make stock entry* on the workflow's *Record the visit*: a transition calls no service.
- Refilling a waiting record's lines: the app's role would need write on a record the officer edits; it creates records only, and reopens the waiting one.
- *Signed form* required once the officer is typed in: that would add one more refusal on a draft, so its description says it instead.
- The price and its last day as two columns: the grid has no room for both.
- A preset *Reason* for a record made manually: *Prepare the disposal* fills it; the options stay as they are.

### 1.2.0

From the stock officer's first-time walk-through on a Kenyan pharmacy's demo site, and the Handheld's (manifest 0.3.0):

- **Move to quarantine** on a blocked recall notice moves each selling store's stock of its lots into the store's quarantine store, with one stock transfer for each company. Before, nobody could pick a blocked lot on a Desk transfer, so the recall stopped there. The app unblocks the lots only around its transfers, and blocks them again whatever happens. Stock that a till sale has handed over, on a day that is still open, waits for the day's close. Each store's progress record counts what was moved, and shows *Done* when the store has none left. where a company has several quarantine stores, each store's stock goes to the one under the same parent warehouse, or to the one named on its progress record (*Quarantine store*).
- The goods-receipt check judges the lot's expiry. It checks *Pack expiry* only when someone types it, so it no longer asks the Handheld for it, because the Handheld has no such box. The settings' *Pack expiry required* is hidden and no longer read. It stays because an update keeps a field's values.
- The receipt's grid shows the lot, *Pack expiry* and *Letter of Undertaking (days)* beside the quantity (*Net Amount* and the line's *Accepted Warehouse* leave the grid to make room; the header keeps the warehouse). The days are the letter: the tick before them is hidden. *Serial Expiry Date* shows only for an item whose serial numbers carry an expiry.
- A check's refusal shows every reason that fits in the 140 characters Desk shows, not one and *(+1 more)*.
- An expiry worklist's rows show the product's name and its expiry, and only *Action* can be typed; its message reads *1 lot expires*.
- A disposal record finds its recall notice by the regulator's reference (*PPB/RC/2026/0415*), and the notice shows that reference wherever it is linked.

### 1.1.6

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 1.1.5

- The goods-receipt check is titled *Goods receipt check*: a receipt refused only for the supplier's note number read *Shelf life at receipt*. The recall report and the disposal record print every word through `_()` (the site's language) and in the reader's direction (`dir="auto"`). Manifest 0.2.4. The service is unchanged.

### 1.1.4

- *Try it at the till* starts with the *Expiry and recall settings* record `Default` and the store's hours from UTC: without it the notice's *Blocked on* and *Traced on* read UTC's time, a day late in an American evening. The service and the manifest are unchanged.

### 1.1.3

- Desk shows plain names (Recall notice, Disposal record, Expiry worklist, Visit recorded) through the manifest's `translations` block, so a search for *recall* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.3.

### 1.1.2

- Manifest 0.2.2. A goods receipt with a short-dated lot and no supplier's number shows the shelf-life reason, with the missing number counted after it (*+1 more*), so the check's title and its reason match. **Block these batches** also shows for the site's administrator, as the role *PP RCL Recall Officer* is empty after the install.

### 1.1.1

- Words only, manifest 0.2.1: the manifest says store or site where it said shop. The service is unchanged.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.2

- Its manifest is now 0.1.2. The app leaves a recalled lot moved to a store that is not a quarantine store to the till's refusal, which says where the lot may go (*It can leave only by a Material Issue, a move into a quarantine store … or a return to the supplier*): the app adds no second sentence about the regulator's visit. An issue of a recalled lot, and an expired lot leaving quarantine, are still disposals.

### 1.0.1

- With no settings record, every check allows, and a recall still blocks its lots. The witness rule ships as *No disposal*. The two receipt ticks ship off, and Kenya's clocks ship blank. When the service is down, the checks let the document go on with a flag, unless the customer chooses to refuse.

### 1.0.0

- First version in the kit: a recall that blocks lots at every till and traces stores and customers; disposal only with the regulator's visit on record.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
