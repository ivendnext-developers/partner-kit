---
id: recall-and-disposal
title: A recall by batch, traced to stores and customers, and disposal on the record
area: stock
topic: batches-and-expiry
asks: Block a recalled batch at every till and store at once, find its stock and the customers it reached, dispose of it with the regulator's visit recorded, and refuse short-dated deliveries
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/expiry_recall.md
sample: samples/s40_expiry_recall
request: -
verified: 2026-10-22 · bench; the blocked-lot limit re-read 2026-12-14 in the engine's stock check in the December release, not run · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line) · run on a test site 2026-12-19 on release 26.12.0, app 1.0.16: one press moved the lot's stock at three stores to quarantine and left it blocked
related: minimum-shelf-life-at-receipt, expiry-alert-before-date, expiry-markdown
---
## What you build
A recall notice with a **Block these batches** button: your service switches the lots off (the till's automatic lot read drops them at once), reads the stock ledger for each store's stock and the sales that reached customers, and writes both onto the notice with a progress record per store. **Move to quarantine** then moves every store's stock of those lots into its own quarantine store, in one press. A **Disposal Record**, one for each quarantine store, prepared from the notice with each lot and its count, carries the regulator's visit and locks once it is recorded, and its **Make stock entry** takes the destroyed packs off the stock; where you choose a witness rule, a document check on Stock Entry refuses a controlled disposal without it. Once your settings set a minimum, a document check on Purchase Receipt refuses short-dated lots unless the line carries a Letter of Undertaking with its days, and flags the ERP's own receipts instead. An **Expiry Worklist** with a **Refresh** button lists the lots near expiry per store, with each lot's own price where it is marked down.

## Limits
- *Move to quarantine* and *Make stock entry* need a quarantine store for each store in the app's settings, with *Is Rejected Warehouse* ticked on it.
- A blocked lot is refused on every stock document that moves it with a quantity, from Desk, an import or the API, and an expired lot on every one but an issue or a transfer (release 26.12.0's stock check); from 26.12.0 a sale sent through the API is refused too.
- An offline till keeps a blocked lot until it syncs; press again after the sync to trace its sales.
- A lot with no expiry date is never blocked by the app (saving it would write a guessed date): enter the pack's date first.
- Until a settings record exists, every check allows, and no disposal needs a visit until a witness rule is chosen.
- While the service is down, receipts, stock entries and stock counts go on and are flagged; a customer may choose to have them refused.
- A schedule set only on an item group is not read for the disposal rule.
- Up to 100 lots a notice.

## Tell the customer
When the regulator recalls a batch, one press stops it at every online till, tells each store how much it holds and, at consumer depth, lists the sales that reached customers (walk-in sales under the walk-in customer); where you choose a witness rule, controlled stock leaves for destruction only with the inspector's visit on record, and once your settings set a minimum, a short-dated delivery is refused at the Desk's goods-in (an ERP's is flagged).
