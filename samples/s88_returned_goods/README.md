# S88: Returned goods check (`pp_rgc`)

When a customer brings goods back, iVendNext POS can hold them in a returns store instead of putting them straight back on sale. This app gives whoever checks them one list, with the return and the customer's reason beside each piece. The person says what they found and where each piece goes, and one press drafts the stock entries. A person submits them, and only then does stock move.

| Where | What happens |
|---|---|
| **Returned goods sheet** (*Open*), one for each returns store | the service makes it within 5 minutes and brings it up to date every night: the pieces the store holds, less what already waits on a stock entry |
| **Returned goods sheet** → **Refresh list** | the same, now |
| **Returned goods sheet** → **Send on** | the service checks every row with an outcome, takes the sheet to *Sent on*, drafts one stock entry for each store the goods go to and one write-off, and makes the store's next sheet. A row with no outcome is on it again |
| **Connections** on the sheet | its stock entries. Someone with *Stock User* opens each, checks it and submits it |
| **Returned goods waiting** and **Returned goods findings** | what is still on each store's list; every piece of the sheets sent on, with what the check found, where it went and its result. A piece nobody had decided has no *Outcome* there |
| **Moves to submit** | how many of the app's stock entries nobody has submitted yet |

![A returns store's sheet on our test bench: each piece with its serial number or lot, the reason the cashier picked, an outcome and a finding](screenshots/01_sheet.png)

![A sheet after Send on, on our test bench: two stock entries under Stock Entry, and the rows as they were sent](screenshots/02_sent_on.png)

**Industries:** Beauty and cosmetics, Electronics and phones, Grocery, Travel retail

**When to use it:** a store takes returns every day, and somebody looks at each piece before it goes back on the shelf, to repair, to the supplier, or to waste.

## Start from it

```bash
ivn new acme_returns --from s88
```

## How the list is kept true

- **The count is the stock's:** pieces on the sheet = what the store holds, less the lines of draft stock entries that name one of the app's sheets. Goods moved by hand leave the list; a draft that is deleted or canceled brings its pieces back.
- **The return is a best reading.** The service reads the till's returns of the last 180 days into that store, newest first, until the count is reached. Two like pieces with no serial number cannot be told apart. What no return explains reads *Came in another way*.
- **A return counts once its stock has posted:** at the sale, or at the close of day, as the company is set up.
- **A person's save always wins.** Every write carries the `modified` the service read; a sheet saved meanwhile is not written.
- **Nothing is drafted twice.** The sheet goes to *Sent on* before the first stock entry is made, and each entry is looked for before it is made. If an answer is lost, the 5-minute pass looks again ten minutes later.

`rgc.py` holds the rules with no network in them; `service/app.py` reads and writes.

## What to change

- **The outcomes and the findings:** the two lists in `manifest.json`, and `SHELF` to `WRITE_OFF` in `rgc.py`.
- **The steps:** the workflow in `manifest.json`. The retailer can add steps of their own before and after *Sent on*: the service never lists the open states, and knows a finished sheet by *Sent at*.
- **How far back a return is looked for, and how many rows are listed:** `BACK_DAYS` and `MOST_ROWS` in `rgc.py`.
- **The names:** the record types in `manifest.json`; `RGC_PREFIX` names them for the service.

More: the [recipe](../../recipes/returned_goods.md).

**Who needs a licence:** a Desk user for each person who checks returned goods or submits the stock entries. Cashiers and customers need none.

**The customer sets, in this order:**

1. If a cashier is limited to one store, allow them the returns store too (**User Permission**). Before release 27.1.0 they cannot sell at a till that names a returns store without it.
2. On each till's POS Profile, the store returned goods go to: one that holds only goods nobody has checked yet, and that no till sells from. Before release 27.1.0 the field is **Store for returned goods** and every return goes there. From 27.1.0 it is **Store for goods not for sale**, and a return goes there only if the cashier taps **Not for sale**, or if **Every return starts as Not for sale** is ticked.
3. A store for repairs and one for goods going back to suppliers, if they need them. For expired goods, **Is Rejected Warehouse** on the supplier one.
4. For the customer's reason: reasons in **Reason Code Master**, and the ticks **Sale Return** and **Item Return** under **Reason Code Required** on Retail Setting.
5. The roles **Returns checker** (`PP RGC Checker`) and **Stock User** for whoever checks the goods. **Stock Manager** reads the sheets and the reports.

What the app's role may do, and no more: read, write and make its sheets; read and make a Stock Entry, never change or submit one; read POS Profile, POS Invoice, Warehouse, Item, Bin, Serial No, Batch, Serial and Batch Bundle, Reason Code Master, Retail Setting, Stock Settings and System Settings; look up a company, a unit and a stock entry type. Every read of a retailer's record but the three settings pages names its fields: no customer, no price and no cost is asked for. One answer holds a cost: the stock entry the site sends back when one is made. The service uses its number and keeps nothing.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s88_returned_goods/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s88_returned_goods/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Name a returns store on a till's POS Profile, bring two sold items back at that till, and run `python3 service/app.py --pass service/.env.local`: the store has a *Returned goods sheet* with both.
- Pick *Back to shelf* for one and leave the other blank. Save, then press **Send on**: *1 stock entry drafted: 1 to …*, and the other piece is on the next sheet.
- Delete the draft and press **Refresh list**: the piece is back, with its return.
- Move a piece out of the store with a stock entry of your own, then press **Refresh list**: it is off the list.
- Pick *Write off* with no finding: *Row 1: say what you found.*

## What it does not do

- It submits nothing. Until someone submits the entry, the goods count in the returns store, and the till shows too little stock.
- A return to a supplier is still the buyer's: **Create › Purchase Return** on the receipt.
- A return made in Desk is listed only if it is booked into the returns store, with no return named.
- A recalled lot is listed and cannot be sent on from here.
- Desk's **Export** does not carry a filter on a piece: filter the two reports on the store or the date before you export, and pick outcomes in the spreadsheet.
- A deleted draft is not made again: its pieces come back to be decided again.

## Make it your own

The app's prefix is a setting (`RGC_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. A partner usually changes the outcomes and findings, adds a photo of the piece, or puts a manager's check before the entries are drafted.

## Versions

### 0.1.0

- First version in the kit: one sheet for each returns store, each piece with its return and reason, checked and sent on in one press, with the stock entries left for a person to submit.
- Manifest 0.1.1 (reports only): both reports show every piece of their sheets. They hid some with a filter on the piece, which Desk's **Export** does not carry: the file could have a hidden piece in place of one on the screen. If you copied 0.1.0, take `manifest.json`; the service and its package are unchanged.
