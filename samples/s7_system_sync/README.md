# S7: System sync

This sample keeps a customer's back-office system, such as their ERP, order system or warehouse system, in sync with iVendNext. Items, prices and stock go out to iVendNext; booked sales and returns come back, once each. A nightly report names anything on which the two systems do not match, and never fixes it. The sample runs on the customer's server, outside iVendNext, over the record API and the event feed (the list of changes iVendNext publishes for an app to follow).

**Industries:** every industry

**When to use it:** another system is the master for items, prices or stock, and it must also learn of every sale.

## Start from it

**Copy by hand: not an app made here.** Copy `samples/s7_system_sync/` into your repository and change the names as this page says.

## What to change

What a partner usually changes:

- **The customer's system:** `erp.py` is a stand-in (a SQLite file). Replace it with a client of the customer's ERP that gives the same changes and takes the same orders and returns.
- **The company and the store:** `--company` and `--warehouse`; one of each per run.
- **The feed's name:** `--app`, the name of the Registered Application that follows POS Invoice.
- **The identity map and what goes out:** the out, in and reconcile steps in `sync.py`.
- **What a movement costs:** send the cost. A movement with no cost takes the item's rate from the ledger, and a new item with no ledger rate books at 0, and nothing says so.

More: the [recipe](../../recipes/system_sync.md).

**The customer sets:**

- one integration user for the sync ([integration user](../../recipes/integration_user.md)), with read and write on the event log, read on POS Invoice, Bin and Warehouse, create and write on Item and Item Price, and create, write and submit on Stock Entry;
- a Registered Application that follows POS Invoice;
- the one warehouse and company the sync serves;
- the server's time zone, set to the store's: the sync looks for the price that sells today.

## Run it

```bash
SYNC_KEY=… SYNC_SECRET=… python3 samples/s7_system_sync/sync.py run --base https://shop.example --app "My Sync" --company "My Company" --warehouse "Main Store"
python3 -m unittest discover -s samples/s7_system_sync/tests -p 'test_*.py'
```

## Versions

### 1.0.3

- **An order counts once in the ERP.** The sync recorded an order, each change of it, each payment on it and its hand-over as separate orders, so the ERP sold the goods again each time. It now records the order when it is placed; a change cancels the order it replaces; a hand-over and a payment are not recorded (`NOT_A_SALE` in `sync.py`). An order canceled at the till is a return of it, as before. If you copied S7, take `sync.py` again, and cancel in the ERP the records that it made before for hand-overs, payments and replaced orders: the nightly report names each as *in the ERP, not booked in the shop*.
- The ERP takes the goods of an order out of stock when it is placed. iVendNext does so at the hand-over, so the nightly report names that item's stock as different while an order waits.

### 1.0.2

- **The ERP's price goes on the price everyone pays.** The sync took the first price that the item had on the list (since 1.0.0). For an item that also has a price for one customer, that could be the customer's, so the new price was written over it and everyone else kept the old one. The sync now asks for the prices with no customer, supplier or lot, for the single unit in *Nos*, and takes the one on sale today. Beside an everyday price, an offer with an end date keeps its own, and the ERP's price sells when it ends. A customer's own price never leaves the site. If you copied S7, take `sync.py` again.

### 1.0.1

- iVendNext values a movement with no cost from the ledger, instead of booking it at 1.

### 1.0.0

- First version in the kit: a customer's order or warehouse system kept in sync with iVendNext.
- The set-up steps say the install makes a separate user for the app (POS 2.1.0.667 or later).
