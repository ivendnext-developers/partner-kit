# 10. Integrations

**For:** a builder who connects a large retailer's ERP, order system, warehouse system or analytics to iVendNext, or who sets up many stores the same way.
**Reference implementation:** [Keep a customer's system in sync](../recipes/system_sync.md) with [`../samples/s7_system_sync/`](../samples/s7_system_sync/) · [Set up fifty stores from one file](../recipes/estate_rollout.md) with [`../samples/s8_estate_rollout/`](../samples/s8_estate_rollout/) · [Feed a data warehouse](../recipes/bi_feed.md) with [`../samples/s9_bi_feed/`](../samples/s9_bi_feed/). All three are written in Python, with the standard library only. Any language can do the same.

This chapter covers the three integrations that a large retailer asks for first: the system sync, the estate roll-out and the BI feed. The estate is all of a retailer's stores, tills and users. Each integration is a program that you run on your server, beside iVendNext. It talks to iVendNext over the record API and the [event feed](../recipes/event_feed.md).

## When to use it

| The customer says | Use |
|---|---|
| "Our ERP must match iVendNext: items, prices and stock go out, sales and returns come in, nothing lost or doubled." | the **system sync** |
| "Set up fifty stores the same way, change them together, and check them afterwards." | the **estate roll-out** |
| "Our analysts need every sale, line and payment in our warehouse, and the day must match the retailer's report." | the **BI feed** |

Our connectors are App library apps sold by key, which you or we add to the site. Available today: SAP S/4HANA, Acumatica, Sage 300 and Sage X3 for the books, and WooCommerce for an online store. Coming soon, with no date: SAP Business One, NetSuite and Microsoft Dynamics 365 Business Central for the books, Amazon for marketplace orders, and Avalara AvaTax for sales tax. You cannot add any of these to a site until the help site's [*Which systems connect today*](https://docs.ivendnext.com/docs/integration-core/which-systems-connect-today) marks it *Available*. The same page says, for each accounts system, what goes across and what does not. Each connector has a need card in the *ERP*, *Online shops* and *Payments and fiscal* topics, with the limits to tell the customer. The kit does not test them. Any other system is an outside app, as in this chapter. No extension point places a connector that you build on our integration framework: the extension-point library lists none (chapters 9 and 16).

**What the three share.**
- None of them writes a price onto a sale or sets a stock quantity.
- You can run each one again safely.
- A check reports differences and **never fixes them**, because a difference in money is a person's decision.
- The sync and the BI feed pull from the event feed and put a key on each write, so a retry finds the work it already did. The sync also keeps a map between your ids and the retailer's.
- Those two use the feed grant of the engine transport ([the event feed recipe](../recipes/event_feed.md)), which you cannot scope to one application. We have not run these samples against the scoped event feed extension point. Use them where the integration is the only consumer of the retailer's feed.
- The roll-out uses the record API only.

## Steps: the system sync

1. **The retailer registers the sync** as an application that follows *POS Invoice*, and makes an integration user. Give that user these rights: the feed's log (read and write, to mark events done), POS Invoice read, Item and Item Price create and write, Stock Entry create, write and submit, Bin and Warehouse read.
2. **OUT: from your system to iVendNext.** Your system numbers every change, and the sync's cursor is the last number done. The sync handles each change, oldest first:
   - it creates, renames or **disables** an **item** (it never deletes one, because a booked sale points at it);
   - it puts a **price** into the named price list;
   - it books a **stock movement** as a Stock Entry in iVendNext (Material Receipt in, Material Issue out). **The sync never sets a quantity.**

   Each stock write carries a key in its remarks, `PP-SYNC <your system's own id> mv:<movement number>`. The sync looks up the key before every write. The cursor moves only after the sync has written the change in full, so after a crash the sync repeats that change and finds it by its key. ⚠ **The key must contain your system's id.** Without it, the key can match another system's entry, and the sync never writes the stock.
3. **IN: from iVendNext to your system.** Each booked sale arrives once. Run the feed client's loop ([the event feed recipe](../recipes/event_feed.md)). For `sale.booked` and `return.booked`, read the invoice over the API and record it in your system, **keyed on the retailer's invoice number**, so a second delivery writes nothing. A return links to its sale. Follow *POS Invoice* only, so that the day's merged back-office invoice never counts a sale twice.
4. **Reconcile every night.** The check only reads, on both sides. It names each difference: a sale on one side only, a total that differs (with both figures), an unlinked return, an item the sync never pushed, a price that differs, and the stock on hand on each side:

   ```bash
   SYNC_KEY=… SYNC_SECRET=… python3 samples/s7_system_sync/sync.py reconcile --base … --app … --erp … --state … --warehouse … --company … --since "2026-10-04 00:00:00"
   ```

5. **Run it:**

   ```bash
   SYNC_KEY=… SYNC_SECRET=… python3 samples/s7_system_sync/sync.py run --base https://shop.example --app "My Sync" --erp erp.sqlite --state sync.sqlite --warehouse "Store - X" --company "My Company" --watch 30
   ```

   One `run` pass pushes OUT, then collects IN. Run **one instance** for each system and retailer: the sync takes no lock.

## Steps: the estate roll-out

1. **Write `estate.json`:** the whole estate as data, kept in your repository. It has:
   - **regions** (each with a price list, prices, one promotion and a manager);
   - **stores** (each with a code, a region, a receipt format and a cashier);
   - the reference profile, which new till profiles are cloned from;
   - the warehouse defaults that every store carries;
   - switches and reason codes for the whole estate.
2. **Run its four verbs.**
   - `plan` shows every change, object by object, and writes nothing. It names each blocker, such as a missing receipt format or role, and `apply` refuses until the blocker is gone.
   - `apply` makes iVendNext match the file, and you can run it again with the same result. It **deletes** any user permission that an estate user has and the file does not name.
   - `verify` reads back the fields the file owns. It exits 1 and names every record that someone edited manually, and every record with the estate's prefix that is not in the file. Someone can edit a field the file does not own without a finding.
   - `remove` takes the estate out in reverse order.

   ```bash
   PP_BASE=https://shop.example PP_KEY=… PP_SECRET=… python3 samples/s8_estate_rollout/rollout.py plan|apply|verify|remove --estate estate.json
   ```

3. **Know three facts about iVendNext.**
   - A store's price list, cash customer, item tax template and currency are set **on its warehouse**, not on its till profile. iVendNext refuses a profile whose warehouse has no price list.
   - The roll-out **clones** a till profile from the reference profile.
   - The till rings at the outlet that **its user is bound to**. So to assign a cashier, you bind the user to the store.
4. **Enroll the till devices separately.** A user that the roll-out makes has no password and no enrolled device.

## Steps: the BI feed

1. **Register a read-only application.** Its key needs the feed's log (to mark events done), and read on POS Invoice and POS Closing Entry.
2. **Choose how it collects the data.**
   - `run` follows the event feed. It reads each invoice over the API and replaces the invoice's rows, in one transaction with the seen-set.
   - `backfill` reads again the invoices modified since a watermark for each record type, to fill a gap at the end of the file.
   - `rebuild` does a full refresh into a new file.
   - `export` writes CSV, with the same bytes for the same data.
3. **Check the day** against the retailer's report:

   ```bash
   BI_KEY=… BI_SECRET=… python3 samples/s9_bi_feed/bi_feed.py control --base … --warehouse state/bi.sqlite --since "2026-10-04 00:00:00"
   ```

   For each POS Closing Entry, the check adds up the booked invoices that the closing lists, and compares the sum with the closing's total. A canceled sale stays in the warehouse as canceled, and it is never revenue.

## Limits to know before you build

- **Small volume only so far.** We have run the samples with tens of sales, one at a time, never near a large retailer's day.
- Only local files so far. The other side has always been a local file, not a real ERP or warehouse.
- **The sync** handles one warehouse, one company and items in Nos only. If iVendNext refuses a Material Issue for negative stock, the run stops.
- **The BI feed** copies each row as it was when it read it. It does not follow a later change to a booked invoice, and a row deleted from the middle of the file needs a `rebuild`.
- **No till screens, and no offline till,** were part of any run.

## What is refused, and why

- **Typed stock, or a price on a sale.** You cannot type in a stock figure or write a price onto a sale. Stock is a movement that iVendNext books, and prices go to the price list.
- **Deleting what a sale points at.** You cannot delete an item or a store that a sale points at. iVendNext keeps its history, so the sync disables the item and the roll-out retires the store. A later run switches it back on.
- **The roll-out as a manifest.** A manifest has no kind for a retailer's stores, users or prices.
- **A report that fixes money.** Both reconciliations list differences and change nothing.

## When your service is down, and when the till is offline

- **Your service is down:** your cursor and the feed's queue keep your place. Restart, and the service catches up with nothing lost and nothing doubled (the crash tests in Technical notes).
- **Your system is down:** the kit does not cover this yet (the sample's system is a local file).
- **The till is offline:** its sales and events arrive when the till sends its queue, so the sync and the BI feed see them late. We have not tried this with an offline till.

## Technical notes

### What the kit has proven

- **Sync, on the test site:**
  - a full cycle ended with the same stock on hand on both sides;
  - after a crash on the way out, eight movements made eight Stock Entries, with no key used twice; after a crash on the way in, all four sales arrived exactly once;
  - a sale and its return arrived once, linked, with the units back in stock;
  - an item deleted in the ERP was disabled, not deleted;
  - the reconciliation named a deleted sale, a total one unit off and unpushed stock, and changed nothing;
  - with the money kit ringing sales in iVendNext, the sync ran as a service from the kit's start until we stopped it: **every transaction matched**, with 414 events in 27 passes, and the reconciliation was clean with 69 sales on each side.
- **Roll-out:**
  - `plan` on an empty estate listed all 51 stores, their price lists, prices, promotions, users and permissions, and wrote nothing;
  - the second `apply` changed nothing, and changing one region's price changed exactly two records;
  - `verify` turned red on a store edited manually and on a stray warehouse;
  - the same transaction came to 198.00, then 178.20 with the region's promotion on, and the booked sale was **the same as the till's preview**;
  - `remove` left nothing live, and the money kit matched every transaction with the estate applied.
- **BI feed:**
  - every header, line and payment was the same as the retailer's record;
  - a second load added only the new invoices, and a crash mid-load left each invoice once;
  - a canceled sale was not revenue;
  - all five closings matched, and a total one unit off or a deleted invoice turned the check red;
  - a rebuild produced the same file as the incremental load, and one `backfill` filled a missing tail.

### What it has not

- **The scoped feed** ([the event feed recipe](../recipes/event_feed.md)): every run used today's unscoped grant. **A real ERP:** the other side is a local file.
- **Volume:** the largest run was 69 sales and 414 events, one at a time. We have measured nothing near a large retailer's day.
- **Roll-out:** the site had **one real store**. The 51 were warehouses and profiles made for the test. Nobody rang a sale at a store of another region. We tested roles, user permissions and the `plan` blockers (a missing receipt format, item or role) on a laptop only.
- **Sync:** we tested a price change, an item rename, a second price list, the canceled-sale handler and a return whose sale is older than the sync on a laptop only. If iVendNext refuses a Material Issue for negative stock, the run stops. The sync handles one warehouse, one company and items in Nos only.
- **BI feed:** rows are as they were at extraction, and the feed does not follow a later change to a booked invoice. A row deleted from the middle of the file needs a `rebuild`. The feed reads one invoice for each event. We have not run `backfill` after a long outage, or `rebuild` at volume. Payments are the invoice's payment rows, with change given shown separately, not netted.
- **The till app's version:** we took the result for the promoted sale at the test site's pinned version. We have not checked later changes to cart, tender and discount again.
- **The till screens, and offline,** for all three.

### Notes on the steps

- **The sync's rights.** The grant in step 1 of the system sync is the one we measured on the test site.
- **Why the key carries your system's id.** A key with the movement number alone found an earlier system's entry and wrote no stock at all.
- **Offline.** We did not test offline itself.

## See also

[4. Configure first](04_configure_first.md) · [Outside apps and the event feed](../recipes/event_feed.md) · [16. Possible, not possible, limits](16_possible_not_possible.md)
