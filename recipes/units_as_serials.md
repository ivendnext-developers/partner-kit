# A code for every pack on every stock document

Supplements, phones and pharmacy packs often carry a printed code per pack, and the retailer must check that code when stock is received, moved, counted and sold, in the back office as well as at the till. This recipe is for an iVendNext Partner, or a retailer's administrator, setting that up.

**Reference implementation:** `samples/s30_units_as_serials/`: a setup script, a migration from a unit table you already keep, and a report that tells a counted-out unit from a sold one.

**The rules, here.** No code runs in the retailer's iVendNext. iVendNext already tracks a unit by its code when the code is a **serial number** of an item that has both batches and serial numbers. So iVendNext applies every rule itself: sold, in another store, returned, transferred, counted. The scripts run once, on the administrator's computer, through the retailer's record API with the administrator's key.

**When to use another way.** If only the till needs to read the codes, and they are in a table you keep, a scan source is lighter: [the unit codes recipe](unit_codes.md) (sample S19).

## What the store sees

| Who | Where | What |
|---|---|---|
| goods-in clerk | a Purchase Receipt or a Material Receipt in Desk | pastes the pack codes, or attaches a CSV, and picks each one's batch |
| cashier | the till | scans the item, then the pack's code; the till refuses a pack already sold, or in another store, in its words |
| stock keeper | a transfer, a count | the codes move with the stock; a count marks the packs it did not find |
| administrator | the units report | which packs a count did not find, told apart from the packs sold |

## Steps

1. **Make a default Company** (Setup > Global Defaults). Without one, a batch or serial sale at the till fails to book.
2. **Set the items up** with S30's `apply_config.py`, from its `config.json`:
   - each item with *Has Batch No* and *Has Serial No* on, **no Serial No Series** (a receipt must be given the printed codes, so none is made up) and no automatic batch;
   - Stock Settings with *Allow existing Serial No* on, and *Pick Serial / Batch Based On* set to Expiry;
   - a **Defective** store.

   Run it twice and nothing doubles.
3. **Receive with the codes.** On the receipt's row, *Add Serial Nos / Batch Nos*: paste the codes one per line and choose each one's batch, or import a CSV with the columns `Serial No`, `Batch No` and `Quantity`. Pasting makes the serial numbers before the receipt is saved: an abandoned receipt leaves them inactive for the next one.
4. **Moving a unit table you already keep?** You cannot switch an item that has stock to serial numbers, so the packs move to a **new** item. Run S30's `migrate.py` as a dry run first. It books nothing. It reads each lot's stock through a draft count that it deletes. It names each lot that it would **hold back**: its stock does not equal its coded packs, its batch has expired, or one of its codes already belongs to another item. Then run `migrate.py --apply`. It counts the old lot to 0 and receives the codes into the new item's batch, both at the old valuation rate on the stock adjustment account, so the value moves with them.
5. **Every day, nothing to learn.** The till books each pack with the batch that its serial number carries. A return puts the pack back, and a transfer moves it. The till refuses a pack in the Defective store as another store's.
6. **After each stock count,** run S30's `units_report.py`. A pack the count did not find reads *Delivered*, the same status as a sold one; the report tells them apart.
7. **To undo,** `apply_config.py --remove` puts Stock Settings back and retires only what it made. It cannot undo stock: received packs, their batches and receipts stay.

## Limits to tell the customer

- **A count marks missing packs *Delivered*.** A count marks the packs it did not find as *Delivered*, as a sale does: read the units report after a count.
- **Defective is a store, not a status.** The till refuses a pack there as another store's.
- **A return is the way back.** If a code sold at the till comes back on a receipt, not a return, the till still refuses it.
- **Till sales read *Active*** until the day's sales are posted to the back office.
- **A pack from an expired batch** is refused at payment on its line.
- **Offline,** the cashier scans the item, then the code as its serial; iVendNext checks it when the sale is sent (not walked).
