# S100: Extended warranties (`pp_exw`)

A customer brings a laptop back in its second year. The maker's warranty is over. Did they buy your extended warranty, for this laptop, and until when? With this app the answer is one search: each plan a till sells is kept against the unit it was sold with, by serial number, with its first and last day.

**Nobody types anything at the till.** iVendNext POS already writes, on the booked sale, which line an option or an offer was sold with. The service reads that every 5 minutes and keeps one record for each plan. Returns, exchanges and cancels change the record by themselves.

| What happens | What the record says |
|---|---|
| a laptop is sold with a 2-year plan | **Covered**, with the serial number, from the sale day |
| the plan counts from the end of the maker's warranty | **Covered**, from the day after it |
| the plan comes back, with its unit or alone | **Plan returned** |
| the unit is exchanged for the same item or another variant of it, and the customer keeps the plan | **Covered**, moved to the new unit, with the same last day |
| the unit comes back without its plan | **Unit returned**: a manager types the unit the customer has now |
| the plan was sold by itself | **Unit not known**: a manager types its unit |
| the sale is canceled | **Sale canceled** |
| the plan counts from the end of the maker's warranty, the product's **Warranty Period (in days)** holds words, such as *12 months*, and the unit's serial number has no warranty date of its own | **Last day not known**, with the reason; the dates come by themselves once the item is right |
| the last day goes by | **Expired** |

**It never guesses.** Where the sale does not say which unit a plan covers, the record says what is missing and what to do. *Plans that need a unit* lists those records. So when a search by serial number finds nothing, clear the box and look for the customer, or type the sale's number from the receipt in **Sale number**, before you say no. The app refunds nothing and works out no money: the plan's price, tax and refund are the till's, as for any item.

**Industries:** Electronics and phones, Hardware and DIY

**When to use it:** your customer sells plans as items beside the goods they cover, and somebody at a counter has to say whether a unit is covered.

## Start from it

```bash
ivn new acme_warranties --from s100
```

## What to change

What a partner usually changes:

- **What moves on an exchange:** `replacement` in `exw.py`. Here, the same item or another variant of it.
- **How the last day is worked out:** `dates` and `makers_end` in `exw.py`.
- **What a person may answer:** `Book.unit_of` in `service/app.py` and `chosen` in `exw.py`: any unit your customer's stores have sold and not taken back. One sold to somebody else is accepted, and the record says so: a laptop is often sold with nobody named, and its plan later to the owner.
- **The words:** they stand together at the top of `exw.py`; the fields and the certificate are in `manifest.json`.
- **What you do with a new plan:** registering it with an insurer or a maker is yours to add, in `Pass.keep`.

More: the [recipe](../../recipes/extended_warranties.md).

**Who needs a licence:** a Desk user for each person who uses it. Cashiers need nothing more.

**The customer sets:**

1. Each plan is a non-stock item, sold as an [item option or a cross-sell offer](../../needs/prices/extended-warranty-as-item.md) of the goods it covers. Tick it as returnable, or the till takes no plan back.
2. On that item, *Extended warranty: months*. It needs the role *Item Manager*.
3. *Extended warranty counts from*, where the plan starts when the maker's warranty ends. That is the product's own **Warranty Period (in days)**: digits only, such as 365.
4. The counter holds *Sales User*. Whoever clears *Plans that need a unit* holds *Sales Manager* or *Retail Manager*.
5. If staff should open a serial number and see its plans there, give their role *Read* on **Serial No** in Role Permissions Manager. Searching *Extended warranty* needs no such right.

What the app's role may do, and no more: read *POS Invoice*, *Item* and *Serial No* (`role_rights`), and read, make and write its own record. The service asks for no price and no payment. A site's answer to a write carries the customer's name, which the service does not keep.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s100_extended_warranties/tests -p 'test_*.py'` (against a stand-in site) and `python3 samples/s100_extended_warranties/tests/canaries.py` (each rule that can fail, taken out one at a time). One pass by hand: `python3 service/app.py --pass service/.env.local`.

## Try it on a sandbox

- Make a non-stock item *Care plan, 2 years*, returnable, with a price and 24 months. Add it to a serial-tracked product's **Cross Selling** table.
- Sell the product with the plan at `/pos`. Within 5 minutes, search Desk for *Extended warranty* and type the serial number in the box above the list.
- Exchange the product for another one and keep the plan. The record moves to the new serial number.
- Sell the plan by itself. It shows on *Plans that need a unit*: open it, type the product's serial number, and save.
- Print the record: it is the customer's certificate.

## What it does not do

- It reads till sales. A plan sold on a back-office invoice is not kept.
- A plan on an order has a line of its own, so a manager types its unit once the goods are handed over.
- The till's exchange screen makes no cross-sell offer. A new plan sold there from the *Cross Selling* table is rung by itself, so a manager types its unit; one chosen as an item option keeps its unit.
- On release 26.12.0, an exchange priced at *Today's price* does not say which sale is its new one, so a manager types the new unit. From 27.1.0 the plan moves by itself.
- It keeps the plans sold from the day it is installed, on items that have their months by then.
- A plan for a product with no serial numbers is kept against its sale. Where a person has to say which unit it covers, they type the number of the sale the product is on, which works where that sale has one such product.
- A person who may see only some stores finds only those stores' plans, by any search.
- A unit the maker swapped outside the till is not one your customer sold, so its serial number is not accepted. The plan stays with the first one.
- A return without a receipt names no sale, so the plan stays as it was.
- It works out no refund by the time left on a plan.

## Make it your own

Copy it with `ivn new`, give it your prefix, change what the section *What to change* names, and host it: [Copy one of our apps and adapt it](../../recipes/make_it_your_own.md). `EXW_PREFIX` carries the prefix to the service. Between passes the service keeps only how far it has read, so a move to your copy moves the records and the two fields on *Item*.

## Versions

### 0.2.1

- **The certificate names the company on a new site.** On a site made new on release 26.12.0, the default letter head prints the record's company and its type's name. This record holds no company, so the head read *None* and *PP EXW Extended Warranty*. It now reads the company of the store, and no code. A letter head of the retailer's own prints as they made it, less that name. In a copy, take the first line of the print format: [A print under the letter head](../../recipes/manifest.md#a-print-under-the-letter-head).
- The print format alone: nothing new to agree to.

### 0.2.0

- **A maker's warranty typed in words holds up one plan, not all of them.** iVendNext takes any text in **Warranty Period (in days)**. One product with *12 months* there, sold with a plan that counts from the end of the maker's warranty, stopped the whole pass, so no later plan, return or exchange was followed, and nothing said why. A date typed in that box (20271231) did the same. Now that one plan waits as **Last day not known**, with the reason in *What happened, and what to do*, and the pass goes on. It reads the item again at each pass, so the dates come within 5 minutes of the correction. The words are never read as 0: the plan would keep the sale day as its start for good.
- **The counter finds a plan by the sale's number.** The box **Sale** above the list is a link, and Desk refuses it to a person who may not open till sales. On a site made new on release 26.12.0, Sales User and Sales Manager may not; a site moved there from an earlier release keeps that right. The new box **Sale number** is plain text: any part of the number will do, and it asks for no right. It takes the link's place above the list. The service fills it on the records made before, 500 at a pass.
- The list *Plans that need a unit* shows the plans that wait for a last day too.
- Manifest 0.2.0: one more status and one hidden field, no new right. The service serves a site on 0.1.0 as well: such a plan waits there as *Unit not known*, with the same reason. In a copy, take `exw.py`, `service/app.py` and the manifest again.

### 0.1.1

- **Plans sold while a right is gone get their records.** When the app's role loses *Read* on Item, iVendNext gives no error: it lists the plans without their months. The pass then kept no record of a plan sold meanwhile, moved on, and never came back to it. A field that does not come back is now a right that is missing: the pass stops there, its log says which field, and the first pass after the right is back keeps those plans. The same when the right to make or change a record is gone: the pass stops, where it counted one bad record and moved on.
- A first look that the site refuses keeps its place, so **Connect again** no longer moves the start past plans already sold.
- iVendNext tells nobody that the pass has stopped. If a plan sold more than a few minutes ago has no record, give the app's role its rights again (*Read* on POS Invoice, Item and Serial No): the plan appears at the next pass.
- The service alone: in a copy, take `service/`, `app.json`'s `package` and `tests/` again, with the kit's `tools/app_template`. The manifest is unchanged.

### 0.1.0

- First version in the kit: the two fields on *Item*, the pass that keeps the records, the report and the certificate.
