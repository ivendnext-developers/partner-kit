# Liquor excise returns: the recipe

An excise return is the report a liquor store files with the authority every month or quarter. It shows the stock the store had and what moved, in volume, by duty class, and often the volume of pure alcohol. This recipe gives the retailer a **duty class** record and a **return** record in iVendNext Desk, and three fields on each liquor item. The return is worked out from the store's stock ledger, worked out again at the press that files it, and **kept as filed**. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants to move a store's excise figures from a spreadsheet to iVendNext without code inside the retailer's iVendNext.

**Reference implementation:** `samples/s62_liquor_excise_returns/`.

**When to use it.** The store sells wine, spirits or beer and reports volumes to an excise or licensing authority. The sale, the receipt, the transfer and the count are ordinary: the app reads what iVendNext booked. The authority's form, codes and duty rates are yours to add for the market you serve.

**The four rules, here.** No code runs inside the retailer's iVendNext. One service, a function paid per call, answers two Desk buttons and reads and writes through the record API as the app's user. It reads the store's stock ledger, items and till closings and never counts stock itself. It reads no customer, no price and no money, and it moves none.

**Who needs a licence** for *Liquor excise returns*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the store sees

1. **Set-up.** Store staff open **PP EXR Duty Class**, **+ Add**: the class as the authority names it (*Spirits*, *Wine*, *Beer* …) and the authority's code if the form has one. Then, on each liquor item, under the item group: **Duty class**, **Millilitres per stock unit** (750 for a 750 ml bottle; 9000 for a case of twelve kept in cases) and **Alcohol by volume** (40 for a spirit at 40%).
2. **Every day.** Nothing new: the till sells, Desk receives, transfers, writes off and counts as before.
3. **A return.** The back office opens **PP EXR Return**, **+ Add**: the company, the store, **From**, **To** and **Volumes in** (Litres or US gallons), all set once. Saved, it is a draft numbered `EXR-R-00001`. **Work out the return**: twelve lines per duty class appear, each in units, volume and pure alcohol, and a summary.
4. **Filing.** Before anything goes to the authority, the Stock Manager checks the lines and presses **Check and file**, on the day after **To** or later: until then it files nothing and says that day. The same figures: the return is **Filed** at that press and its figures are locked. Other figures (a late receipt, a count, a till day closed late): it stays a draft with the new ones, and the message gives both. Then **Print**, format *PP EXR Excise return worksheet*: the figures for the authority's form. Once it is sent, the manager fills **Filed on** and the authority's **Filing reference**.
5. **A correction.** A new return for the period. A filed return never changes. A draft not wanted: *Actions*, *PP EXR Drop* (Stock User).

![A liquor item's duty class, millilitres and strength, on a demo site](../samples/s62_liquor_excise_returns/screenshots/02_item.png)

![A return worked out on a demo site](../samples/s62_liquor_excise_returns/screenshots/03_return.png)

![A filed return's worksheet](../samples/s62_liquor_excise_returns/screenshots/04_worksheet.png)

## Duty classes

The record type `PP EXR Duty Class`, named by its class (`field:class_name`), tracked:

| Field | What |
|---|---|
| `class_name` | **Duty class**, as the authority names it; required and unique |
| `return_code` | **Authority's code**: the code or line the return form gives the class; printed beside it |
| `notes` | which products belong, or the rule that sets the band |

Three fields on **Item**: `pp_exr_class` (a Link to the duty class, a standard filter of the Item list), `pp_exr_ml` (**Millilitres per stock unit**) and `pp_exr_abv` (**Alcohol by volume**, a percent). Millilitres keep a miniature exact (37.5 ml) at a site's usual three places. **Stock User** reads duty classes; **Stock Manager** and **Item Manager** keep them.

## Returns

The record type `PP EXR Return`, numbered `format:EXR-R-{#####}`, tracked: `company` and `store` (a Warehouse), `unit` (**Volumes in**: *Litres* or *US gallons*), `from_date` and `to_date` (both inclusive), all five `set_only_once`, so the lines the service writes always belong to the return's period. It also has the read-only `summary`, `lines`, `worked_out_by` and `worked_out_at` that the service writes, the hidden `checked_move` (the service's mark for the step to *Filed*) and `finished_as` (what a filed return finished as, written with that step), and `filed_on` and `filing_reference`. Its table `PP EXR Return Line`, all read only: `duty_class`, `return_code`, `movement`, `units`, `volume`, `pure_alcohol` (three places each).

**The lines**, twelve per duty class with stock or a movement, in this order: *Opening stock*, *Received from suppliers*, *Transferred in*, *Returned by customers*, *Other in*, *Sold*, *Transferred out*, *Returned to suppliers*, *Written off*, *Other out*, *Count difference*, *Closing stock*. Out lines are positive figures; *Count difference* carries its sign. Opening plus the in lines, less the out lines, plus the count difference, is the closing.

**Read from the store's stock ledger** (`Stock Ledger Entry`, the store's `warehouse`, `is_cancelled` 0): the opening and closing are each item's balance (`qty_after_transaction` of its last row before the period and up to its end, the last by `posting_datetime` then `creation`, as iVendNext orders them). The movements are the period's totals per item and voucher type (Sales Invoice, POS Invoice, Delivery Note out *Sold*, in *Returned by customers*; Purchase Receipt and Purchase Invoice in *Received from suppliers*, out *Returned to suppliers*), and the Stock Entries' net movement per entry by purpose (*Material Transfer* in or out *Transferred*, *Material Receipt* in *Received*, *Material Issue* out *Written off*; anything else *Other*). A stock count writes its row with a quantity of 0 and sets the balance, so *Count difference* is what is left. **Volume** is units times millilitres over 1,000 (US gallons divided by 3.785411784); **pure alcohol** is volume times strength; each line rounded once to 3 places, half away from zero.

**The workflow** `PP EXR Return`: *PP EXR Draft* to *PP EXR Filed* by **PP EXR File**, allowed to the app's own role alone, on a return that carries the service's mark and that the app's own user saved last, so no person is offered it; *Draft* to *PP EXR Dropped* by **PP EXR Drop**, allowed to the Stock User. A draft is the Stock User's to edit (a manager who also makes returns has Stock User too); a filed return is the Stock Manager's, for *Filed on* and the reference.

**The lock** `PP EXR return locked once filed` (`locked_in_state`, refuse, *Filed* and *Dropped*) keeps the company, store, unit, period, lines, summary and who worked it out. It judges the step the record was saved in, so *File* (from a draft) passes it, and the manager's filing date and reference afterwards are not locked.

## What is filed is what the ledger says

A workflow step that a person takes passes on a figure worked out earlier, and a condition in a kit app reads only the record itself, never what was booked since. So the check is a button, in the shape of the [supplier's claim](supplier_funding.md) and the [consignment payout](consignment_payouts.md):

1. **Check and file** (`desk_actions`, the Stock Manager, until the return has finished) calls its own service, `file`, which works the return out as `work` does.
2. `exr.differences` compares every line's units, volume and pure alcohol at three places with what the return holds.
3. **The same:** the service writes the figures with `checked_move` = *File*, then takes the step to *Filed*. Both writes carry `modified`, so a press never writes over another save.
4. **Not the same, or never worked out:** it writes the new figures without a mark; the return stays a draft, and the answer gives both figures of the first line that changed, of a second when it fits, and says how many more did.
5. **A closing that has not posted holds it.** The service reads the store's till closings dated in the period that are *Draft*, *Queued* or *Failed* (`POS Closing Entry`, its store by `POS Profile`): `work` marks the figures as not final, `file` waits and writes nothing. A store with none waiting sees nothing of this.
6. **A period still running is not filed.** While **To** is today or later at the site, `file` writes nothing and names the first day on which it files. The site's clock decides, since it dates every sale of every store. The service has no right to the site's settings and needs none: it lists the return with the filter `["to_date", "Timespan", "next 7 days"]`, which starts with the site's own today. `exr.ended` says when even that is not worth a read.
7. **Every write of `work` clears the mark**, so one that a cut-off press left behind files nothing later. A second press at the same moment is told that another press came first.

## When the retailer changes the steps

The commonest change is a check before a return is filed, for example by an area manager. The administrator (a System Manager) makes it in the workflow's own form: search Desk for **Workflow** and open the one for excise returns. Desk shows each state and action there without the app's prefix.

1. **The role:** a role that is new to returns needs **Read** and **Write** on the return, in **Role Permissions Manager**. Stock User and Stock Manager have them.
2. **Document States**, **Add row**: type *Area manager checked* as the **State** and choose **Create a new Workflow State**. **Only Allow Edit For** is the area manager's role: nobody types anything on a return that waits there.
3. **Transitions**, **Add row** twice, both for that role: *Approve*, from *Draft* to *Area manager checked*, with the **Condition** `doc.worked_out_at`, so a return with no figures is never offered for checking; and *Reject*, from *Area manager checked* back to *Draft*. Do not copy the *File* row's condition onto *Approve*: it reads the service's own mark, so nobody would be offered the step.
4. Change the **State** of the *File* row from *Draft* to *Area manager checked*. Leave its role (the app's own) and its condition as they are: no person takes this step. With two checks, one after the other, it starts at the last. If the row stays at *Draft*, **Check and file** still files a draft that nobody checked: the service has no right to read the workflow, so it cannot tell.
5. **Save.**

Then **Check and file** on a draft brings the figures up to date and says that another step comes first. On a checked return it files, as before. If the figures changed while the return waited, it writes nothing and gives both figures: the area manager takes *Reject*, the back office works the return out again, and it is checked again.

What the service does for it, to copy into your own app:

- **It asks whether the return has finished, never whether it is a draft** (`exr.finished`). A state that the app does not know is a return still to be filed.
- **Figures are worked out in the first state only.** In any other, **Work out the return** names the state and says to send the return back, and **Check and file** compares and never changes a figure. So nobody files figures that the checker did not see.
- **It writes its own finished mark** (`finished_as`), in the same save as its step to *Filed*. The site writes a state's **Update Field** only when a person takes the step under **Actions**, never when a service writes the state. So an app that takes its last step itself writes the mark itself.
- **The two buttons stay until the return has finished:** their conditions are *not Filed*, *not Dropped* and *no mark*. A button shown on *Draft* alone disappears at the retailer's step, with nobody told why.
- **The workflow did not change with this version,** so an update from the version before it leaves the retailer's steps, and a return that waits at one, as they are. An update from an earlier one (this sample's 1.1.2 or before, the library app's 1.0.5 or before) does change it: on release 26.12.0 it writes the workflow as the app ships it. Send each waiting return back to *Draft* before it, and add your steps again after. From release 27.1.0 an update keeps a workflow that the retailer changed.

**A state after *Filed*,** for example *Accepted by the authority*: the return stays filed there, and the worksheet says so.

1. **Document States**, **Add row**: the new state, with **Only Allow Edit For** *Stock Manager*, who may still have *Filed on* and the reference to fill. Set **Update Field** *finished_as* and **Update Value** *Filed*, so that a return filed before this version is marked as it moves on.
2. **Transitions**, **Add row**: from *Filed* to the new state, an **Action** and the role that takes it.
3. Add the state to the lock rule (**Retail Save Rule**, *From these workflow states on*).

 On a state after *Dropped* the **Update Value** is *Dropped*: without it the return counts as one still to be filed. Every step back goes to *Draft*, and none leads back from *Filed*: a correction is a new return. A retailer who adds one anyway also sets **Update Field** *finished_as*, with an empty **Update Value**, on *Draft*, or the buttons stay away.

## Steps

1. **Add the record types above** to your manifest (`doctypes`, the lines table with `"istable": 1`, every line field `read_only`), and the three Item fields (`custom_fields`).
2. **Add the workflow** (`workflows`) and **the lock** (`save_rules`) over the figures and their source. It is on from the install.
3. **Add the button** (`desk_actions`, `send_fields` `name`, `conditions` that hide it once the record has finished) and its service (`extension_subscriptions`, point `desk_action`). The service reads the return, the duty classes, the items with a class, and the store's ledger with the sums that the list API works out (`fields` `["item_code","voucher_type","sum(actual_qty) as qty"]` and `group_by`), never a row per sale; then writes the lines, carrying the return's `modified` as read. Add the second button and its service, `file`, as above.
4. **Add the worksheet** (`print_formats`, Jinja, placing the letter head itself, grouping the lines with `groupby("duty_class")`) and a `documentation` property setter per record type.
5. **Check it** before it reaches a retailer: `python3 tools/check/check.py samples/s62_liquor_excise_returns`.
6. **Plain names in Desk:** the manifest's `translations` block, language `en`, gives each record type, workflow state and action, and report a plain name (*Excise return*), so Desk never shows the app's code. Your prefix stays the record types' real names.

## What the retailer does

1. **Install the app.** It adds the duty class, the return, the three Item fields, the workflow, the lock, the worksheet and the two buttons, and makes the role `PP EXR Integration` and a separate user for the app, with that role alone.
2. **The lock is on from the install** (Desk › *Retail Save Rule* › *PP EXR return locked once filed*). Both presses refuse if someone switches it off (it reads the rule's `enabled` and `mode`).
3. **The role's reads are in the manifest** (`role_rights`): Stock Ledger Entry, Stock Entry, Item, POS Closing Entry, POS Profile and Retail Save Rule. The administrator gives none (POS build `2.1.0.691` or later).
4. **Read what the service sends** (Retail Extension Subscription); the two services and their buttons are on from the install.
5. **Make the duty classes,** and fill the three fields on each liquor item. Write on Item decides what a return counts: give it to whom you trust with the return.

## Limits

- **The books at the time of filing:** a return is filed on the books as they stand at the press. A back-dated entry booked after that changes the earlier books, not a filed return. The next return's opening then differs from this return's closing by that entry.
- **Not stopped:** two returns for one store and period (a correction is a new return); an item moved to another class (its stock moves with no line). One return a warehouse.
- **The date of a till's sales** follows the company's till posting setting. When sales post at the day's close, they take the closing's date. So close each till's last day of the period before midnight, or that day's sales count in the next period. When each sale posts as it is made, the sale keeps its date. A closing with 50 sales or more posts in the background: until it reads *Submitted*, no return of its period is filed. A till day with no closing yet is not seen: its sales count on the day it is closed. Goods handed over later count on the day of the hand-over. The period's days run by the site's clock, not the store's.
- **By document type:** an internal (inter-company) delivery or receipt counts as *Sold* or *Received*; a *Material Receipt* as *Received from suppliers*; *Write-off (damaged)* as *Written off*. An item variant needs the three fields filled on the variant. Units add each item's stock unit; for US proof gallons, double the pure alcohol in US gallons (10 gallons of pure alcohol are 20 proof gallons). The count difference also carries the rounding (a few thousandths).
- **An item with no millilitres or strength** is counted in units only for what it lacks; the summary says how many there are and names the first three.
- **A count and a movement in one second:** the service cannot tell them apart, and the sum stands.
- **One store and one period a press**, at most 366 days. A store with very many liquor items can run out of the press's time (about 50 balance times a read, four reads at a time); a shorter period does not shorten it.
- **The app's user has no User Permission:** one would silently narrow what it reads.
- **Duty, rates and the authority's form** are your version to build: add them on top of these figures.
- **A return with nothing in it can be filed**, once it has been worked out: some authorities ask for one in a period with no liquor.
- **A System Manager** can switch the lock off or delete a return; no other role may. The return's history shows it.
- **Uninstalling** removes the duty classes and returns; the install's export keeps a copy.
