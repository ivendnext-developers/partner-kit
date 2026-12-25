# S81: Supplier returns (`pp_srt`)

This app follows each return to a supplier, and each claim for a short, damaged or overcharged delivery, until the supplier's credit arrives.

**Returns.** A store returns goods to the supplier as it does today: on the handheld, against the goods receipt they came on, or in iVendNext Desk with **Create › Purchase Return** on the receipt. Either way the return is a Purchase Receipt marked as a return, and it posts the stock as before. When it is submitted, the app's automation flow makes one **Return follow-up** within two minutes, with its own number, which shows the return, the goods receipt it came from, the supplier, the store, the date, the value and the return's remarks. Nothing is hosted: the flow runs on the retailer's own site.

![A follow-up on a demo site (release 26.12.0): the return, the goods receipt it came from, the supplier, the store and the value, collected by the supplier's driver](screenshots/01_collected.png)

The follow-up moves by a workflow, and the retailer can change it ([the recipe](../../recipes/supplier_returns.md#when-the-retailer-changes-the-steps)):

| State | When | Who |
|---|---|---|
| **Raised** | the return is submitted | the app's flow |
| **Collected** | the supplier's driver took the goods: **Collected by** filled in | store staff or the buyer |
| **Disputed** | the supplier disputes the return: **Dispute** filled in | the buyer |
| **Credited** | the credit arrived: the supplier's **Credit note number**, or the **Debit note** your accounts made from the return | the buyer |
| **Closed** | no credit will come: **Why it closes without credit** filled in | the buyer |

Each step asks for its field first: type it and save, and **Actions** then offers the step. The report **Waiting for credit** lists the follow-ups that have not finished, oldest first, with their value. The buyer gets one bell in Desk on the 14th day after a return, if its follow-up is still open. A step the retailer adds, before *Credited* or after it, keeps the list, the count and the bell right: the workflow marks each follow-up that was credited or closed. A return's follow-up shows under the return's **Connections**, and under the supplier's.

**Claims.** Ten cases came and the note says twelve; two are crushed; the invoice asks more than was agreed. No stock moves back, so there is no return to follow. The person who finds it opens the submitted goods receipt, and under **Connections** presses **+** beside **Delivery claim**. The supplier, the store, the date and the currency are filled in. They pick what is wrong (*Short*, *Damaged* or *Overcharged*), type which goods and what came, save, and add a photo of the marked delivery note. No amount: with a driver waiting, nobody looks up prices. One delivery can have several claims, one for each kind of fault, with a line for each item. Damaged goods the driver takes back are a return, not a claim.

![A delivery claim on a demo site (release 26.12.0): the goods receipt, what is wrong, which goods and what came; the supplier, the store and the date filled in](screenshots/04_claim.png)

| State | When | Who |
|---|---|---|
| **Raised** | the claim is made | store staff, an accounts clerk or the buyer |
| **Disputed** | the supplier disputes it: **Dispute** filled in | the buyer |
| **Credited** | the credit arrived: the supplier's **Credit note number** (or your own debit note's) filled in | the buyer |
| **Closed** | no credit will come, or the goods came later: **Why it closes without credit** filled in | the buyer |

**Open again** takes a closed claim back to *Raised*: suppliers do credit late. The report **Claims waiting for credit** lists the open claims, oldest first, and the buyer gets one bell on the 14th day after a claim was made, if it is still open. **Rejected at receipt** lists the rejected quantities entered on goods receipts in Desk, by supplier, store and item. The workspace shows both lists and both counts.

**Industries:** Grocery, Hardware and DIY, Distribution and warehousing

**When to use it:** a retailer returns goods to its suppliers and loses track of which returns were collected, disputed or credited, because nothing records what happened after the goods left; or it pays for goods that never came, because the store's note about it stays on paper.

## Start from it

```bash
ivn new acme_supplier_returns --from s81
```

## What to change

What a partner usually changes:

- **The steps:** the two workflows in `manifest.json`: a partner adds an *Accepted* state, or a second buyer's approval before *Close without credit*.
- **The fields:** `PP SRT Return Follow Up` in `doctypes`: a partner adds the supplier's return authorisation date, or a reason code from the retailer's own list.
- **What can be wrong:** the options of `problem` on `PP SRT Delivery Claim`: a partner adds *Wrong item* or *Short-dated*.
- **The bell:** the notification `PP SRT Return still open` (once, 14 days after the return; the in-app bell to *Supplier returns buyer*).
- **The flow:** `automation_flows`: its `filters` narrow it, for example to one company.

More: the [recipe](../../recipes/supplier_returns.md).

**Who needs a licence:** a Desk user for each person who uses it. Store staff who only return goods on the handheld: none of their own. Suppliers: none.

**The customer sets, in this order:**

1. The role **PP SRT Buyer** (*Supplier returns buyer*) for head office's buyers, with no store permission, so they see every store's returns and claims.
2. The role **PP SRT Store** (*Supplier returns store*) for store staff who hand goods to suppliers, each with a user permission on their own store's warehouse, as for other stock work (and on the store for rejected goods, if their receipts name one: they cannot open those receipts otherwise), beside the Desk role they already use for stock (such as **Stock User**): they see only their store's returns and claims, record *Collected* in Desk, and make claims. Managers who receive goods get it too, and the accounts clerks who enter suppliers' invoices, beside **Accounts User**: a clerk who works for every store gets no store permission. That other role is needed: it lets them read the supplier the claim names.
3. Nothing to set for the workspace **Supplier returns**: it shows for everyone who reads the follow-ups, with both lists and the number of returns and claims waiting. Store staff also find a return's follow-up under the return's **Connections**. Desk does not add the workspace to its menu: search Desk for **Supplier returns** and choose **Open Supplier returns Workspace**.
4. To change the 14 days, open the notification (`PP SRT Return still open` for returns, `PP SRT Claim still open` for claims) and change **Days Before or After**.

What the app's own user may do, and no more: make a follow-up when a return is submitted. The install shows it: read and write on Purchase Receipt (the install gives a flow's user write on the record type that starts it; this flow reads the return and changes nothing on it) and create, read and write on the follow-up. It makes no key. *PP SRT Store* reads Purchase Receipt, so a store's person opens the return from its follow-up; *PP SRT Buyer* reads Purchase Receipt too, and picks a Supplier, a store or a debit note in a filter or a field (Select only). Both roles have **Report** on Purchase Receipt, for *Rejected at receipt*, and Select on Currency, which a retailer who changed Currency's rights may have taken from them.

The app books nothing, and a claim moves no stock and changes no invoice: *Amount claimed* and *Credit for this claim* are notes for the buyer. The return posts the stock as before, and your accounts book the supplier's credit as before (a debit note made from the return, in iVendNext Desk or in your accounting system); the follow-up's *Credit amount* is a note for the buyer. A supplier returns no money through it. It needs iVendNext on version 16: a version 15 site refuses the whole app. The customers' release 26.12.0 has no automation flows: there the install warns *'automation_flows' is not a kind this product installs* and installs the rest, so no follow-up is made by itself, and the buyer adds one for each return with **+ Add Return follow-up**; with no flow to run, it makes no app user either.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s81_supplier_returns/tests -p 'test_*.py'` and `python3 samples/s81_supplier_returns/tests/canaries.py` (the main checks, each broken one at a time).

## Try it

- Open a submitted goods receipt, press **Create › Purchase Return**, keep one line and submit. Within two minutes the return's **Connections** lists one **Return follow-up**; open it: *Raised*, with the supplier, store and value.
- As store staff, open it, type **Collected by**, save, and press **Actions › Collected**.
- As the buyer, type the supplier's **Credit note number**, save, and press **Actions › Credited**. It leaves **Waiting for credit**.

  ![The supplier's answer on a credited follow-up on a demo site: the supplier's reference, the dispute, and the credit note's number, date and amount](screenshots/02_credited.png)
- Open a submitted goods receipt, **Connections**, **+** beside **Delivery claim**. Pick *Short*, type *Cola 330 ml: 12 on their note, 10 came*, and save.
- As the buyer, type the **Amount claimed** and the supplier's **Credit note number**, save, and press **Actions › Credited**. It leaves **Claims waiting for credit**.
- To stop new follow-ups, search Desk for **Automation Flow**, open *PP SRT Follow a return to a supplier* and untick **Enabled**. A return made meanwhile gets its follow-up by hand: the buyer presses **+ Add Return follow-up** on the list and picks the return.

## What it does not do

- It books nothing and matches nothing: the debit note, and any difference between the return's value and the credit, are your accounts' work.
- It makes no claim by itself: nobody but the person at the door can tell a short delivery from one that comes in parts. A claim holds text and a photo, not a table of lines.
- **Rejected at receipt** shows what was typed in **Rejected Quantity** on a goods receipt in Desk. Nobody can export goods receipts until an administrator gives a role **Export** on Purchase Receipt. Then press **Add Group** before the export (by supplier or item, *Sum* of *Rejected Quantity*): that file is right. The file of the plain list can have a line with nothing rejected in place of a rejected one, because Desk's **Export** does not carry a filter on a line.
- A claim on a receipt that is cancelled and typed again keeps the first receipt: the buyer picks the new one on the claim.
- It never writes to the supplier. To tell the supplier when a return is made, add your own Notification on Purchase Receipt for returns, to the supplier's e-mail.
- A return made before the install has no follow-up until the buyer adds one by hand (**+ Add Return follow-up**, pick the return). One return has one follow-up: a second is refused. The bell comes once, on the 14th day, so a follow-up added later than that gets none.
- The store comes from the goods receipt's own store (*Accepted Warehouse*), which every handheld receipt sets. A receipt that names its store on its lines only leaves the follow-up's **Store** blank, and every store's person sees it until the buyer picks the store and saves; the store is then kept.
- A note typed on the handheld is a comment on the return, not its remarks: open the return to read it.
- A return cancelled after its follow-up was made keeps the follow-up: close it without credit, with why.
- A debit note does not move the follow-up by itself: the buyer picks it and takes *Credited*. Nothing leaves *Credited* or *Closed*: the retailer's administrator adds a way back to *Raised*, *Collected* or *Disputed* in the workflow if they want one, and the return then waits for its credit again.

## Make it your own

`tools/manifest/rename.py` makes your copy, with your prefix, in one step. The flow makes each follow-up when a return is submitted, so a copy moves no records; to carry the open follow-ups to your copy, use `tools/deploy/copy_records.py`.

## Versions

### 0.3.0

- **Claims for short, damaged and overcharged deliveries.** A record of its own, *Delivery claim*, beside the return follow-up, with a workflow, a report, a count and a bell of its own, and the report *Rejected at receipt*. The return follow-up, its workflow, its bell and its flow are as in 0.2.0, so an update leaves every follow-up, and every step the retailer added to it, as they are. New rights to agree to: *Report* on Purchase Receipt and *Select* on Currency, for the app's two roles.

### 0.2.0

- **The steps are the retailer's to change.** With a step of the retailer's own after *Credited* or *Closed* (*Filed*, for example), a finished return came back on *Waiting for credit* and in the count, and rang the buyer's bell on the 14th day. The workflow now writes a hidden mark, `finished_as`, at *Credited* and *Closed*, and clears it at the other three. The report, the count and the bell go by the state or the mark. A follow-up waiting at a step before *Credited* was right before, and is. An ordinary return takes the same presses. The count has a new record name, because an update refuses a number card whose filters changed. An update keeps every follow-up, but it changes the workflow: on release 26.12.0 it writes over steps the retailer added, and on any release a follow-up already past *Credited* or *Closed* comes back to it first; it also sets a changed bell back to 14 days ([how](../../recipes/supplier_returns.md#when-the-retailer-changes-the-steps)).
- **The words.** The *Return* field's help says when the buyer adds the follow-up, which is every time on release 26.12.0. The picker reads its filter out in words (it said *Docstatus equals 1*). On release 26.12.0 the app's heading in the side menu is *Supplier returns*, not the prefix.
- The app is now called *Supplier returns*. Its id, prefix and record types stay.

### 0.1.0

- First version in the kit: a follow-up for each return to a supplier, made by an automation flow, moved by a workflow to its credit, with a report of those still open and one bell after 14 days. No service.
