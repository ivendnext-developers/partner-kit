# S14: Store price requests

This sample makes a price change wait for a yes. A store manager approves a small change, and head office approves anything bigger. Each store sees only its requests. A request names its store, the price now and the new price. The store's manager approves a change of up to 10% from the price now, and head office approves any change. **Approving sets the price**: iVendNext's task *Apply the approved price* writes the new price on the price list in the same step, and tells the approver. The sample is one workflow on a record type that the sample creates, with no service.

![The workflow in the Workflow Builder: Requested, then Approve by the store manager or head office, or Reject](screenshots/01_the_flow_in_the_builder.png)

**Industries:** Thrift and resale

**When to use it:** an approval whose approver depends on the store and on the size of the change. For one retailer with one approver, S11 is enough.

**Needs iVendNext release 27.1.0 or later to set the price.** The task is the iVendNext POS app's, and release 26.12.0 does not have it. On release 26.12.0, or on v15, the workflow installs without its task, with no message: approving shows no new price. Approving moves the request to *Approved* but sets no price, so a person who may change prices sets it on the price list.

## Start from it

```bash
ivn new acme_store_approvals --from s14
```

## What to change

What a partner usually changes:

- **The roles:** `allowed` on each step in `manifest.json` (*PP APS Requester*, *PP APS Store Manager*, *PP APS Head Office*; Desk shows them as *Store price requester*, *Store price approver* and *Head office price approver*). If the chain already has roles for this, use them.
- **The limit:** the `condition` on the store manager's *Approve* step: `doc.new_rate` within 10% of `doc.price_now`. Change the two numbers (and the step's `condition_words`, which says the limit in words on the install screen), or let the customer's administrator change them in the Workflow Builder. Your next version keeps the administrator's change ([what an update does](../../recipes/approvals.md#when-the-customers-administrator-changes-it)). *Price now* is the price that the requester typed when they raised the request. The store manager checks it, because it may be out of date by the time they approve.
- **The fields of a request:** `item`, `price_list`, `store`, `price_now`, `new_rate` in `manifest.json`. The task reads `item`, `price_list` and `new_rate` by those names.

More: the [recipe](../../recipes/approvals_stores.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:** who has each role, and the store of each store manager and requester (a User Permission on *POS Profile*). Head office has no User Permission, so it sees every store. A store manager or requester who has the role but no User Permission also sees and approves every store. A manager who also raises requests cannot approve a request they raised: it goes to head office.

## Run it

```bash
ivn check
ivn try
```

Then try it on a test site at release 27.1.0 or later. (A v16 sandbox at release 26.12.0 installs it with no task: there *Approve* sets no price, and the message below does not appear.) As a requester, raise a request with *Price now* 500 and *New price* 525. As that store's manager, open it, then press **Actions** → **Approve**. The request shows *Approved*, the message gives the item's new price, and the price list shows it. Raise a request at 750: the store manager's **Actions** menu offers only **Reject**, and head office approves it.

![The store manager approves; the new price is set and said](screenshots/02_approved_price_set.png)

## The App library's copies, and their price service (`applier/`)

The App library's *Price approvals* (`ivendnext_apr`) and *Store price requests* (`ivendnext_aps`) keep this sample's earlier shape: an *Approved* state (*Store Approved* or *Head Office Approved* in the store app), then *Price set*. From their version 1.1.0, `applier/` sets their prices. It is a function that runs once a minute, hosted once for each app. It follows each app's feed of requests, and it:

- works out each raised request's figures: the price now, the cost from a buying price list, the margin at the new price, the units sold in the last four weeks, the margin change at those units and the change in percent. That change is measured from the shelf price in force on the day the new price starts, never from an offer's (`shelf` and `Applier.moves`: a dated price that ends while an older one runs on is an offer), and so is the margin change. The request names the offer that the new price ends. Setting a price for a later day ends every price that runs then, so `shelf` also knows an offer whose shelf price was ended that way. The margin and its change are **without the tax in the price**, because the cost has none: where the retailer's prices include tax, the service takes it out first, and the request says how much (*The margin is without the 15% tax in the price.*). The retailer's tax settings are not the app's to read, so it reads the tax from what its own rights already show: the tax rows of the newest sale at a store taxed as the request's store is (the account, the rate and *included in the price*; never a customer), and iVendNext's own pick of the item's tax (`get_item_details`). A list whose prices have no tax in them reads as before. Where the tax cannot be read, such as before a store's first sale, the margin stays blank, the request says why, and in the store app an item group with a margin floor goes to head office. In the company app, where the stores of one list are taxed differently, the highest tax counts;
- counts a till order once in those units (`Applier.units`). The till books an order, each change of it, its cancel and its hand-over as POS Invoices of their own, and the hand-over makes a Sales Invoice too, so before 1.5.0 an order handed over counted two or three times. The company app counts what was invoiced: POS Invoices that are no *Order*, *Delivery* or *Quotation*, and the Sales Invoices no day close made. An order counts there when it is invoiced, at its hand-over or by the back office, so one delivered from Desk counts once it is billed. The store app counts the order itself, because a Sales Invoice names no till: as it stands now, on the day it was first placed, less what was canceled, at the store whose till holds it. A credit note made in Desk is not a store's;
- marks a margin, or a margin change, that it could not work out (`NOT_KNOWN`): iVendNext keeps 0 for an empty number, so the form shows each figure only while its mark is off. An item with no cost has no margin, and the request says so; a price that is the item's first has no change;
- writes an approved price on its price list from the request's *Takes effect on* date. It adds a new Item Price row, and the row in force before it ends the day before. So a price approved today for Monday is on every till before Monday. It then moves the request to *Price set*. A price by the pack (*Packing Unit*) is another price: it is never written over or ended (`packed`);
- keeps the price that was approved last (`Applier.replaced`). Each price row it writes says in its *Note* which request set it and when that request was approved. When the save of an approved price is lost, the next pass tries again, and by then a newer request for the same item, list and day may be set, or the price may have been changed in Desk. The older price is then not written: its request moves to *Price set* and says *A newer price took its place*, with the price that stands and where it came from. A price for a later day is another price, and both stand. A request that is saved again before the service has set it counts as approved at that save;
- asks the retailer's site for no price row marked for one customer or one lot, and for no customer's name. The filter is in each read (`GENERAL` in `applier.py`), so such a row never leaves the site. The cost may be a supplier's own price, so that read keeps suppliers' rows and asks for no supplier's name (`COSTS`). iVendNext's own pick of the item's tax answers with more than the tax, such as the item's default supplier and its stock; the service uses the tax rates alone and keeps none of the rest. Of the item's prices for everyone it also reads the *Note*, when each was last saved and by which login, to tell the rows it wrote from those changed in Desk; it keeps and logs none of the three. It asks for the fields it uses of an item and of a store, never the whole record: an item's record names the customers who have their own code for it, and a store's names its walk-in customer and its users;
- in the store app, sends a request to head office when the margin is below the item group's minimum (*Margin floor*; the value of the nearest group counts), or when another store also sells from the request's price list (an enabled POS Profile with another warehouse: the price would change there too), and after the store manager's yes when the manager's own approval rule leaves it to head office (`Applier.over_rule`): the rule names another store, the change is above the rule's `limit_pct`, or the rule allows no change at all. iVendNext keeps a number left blank as 0, so the rule asks what a limit of 0 means (`zero_limit`, from the store app's 1.6.0); a rule with no answer has no limit. The note names the manager as their user record does, from the rule's `user_name`. It says why on the request. A request waiting for head office keeps waiting whoever saves it, until head office approves or rejects it;
- writes no price for an item with variants, which iVendNext refuses one, and says so on the request before the yes and after it;
- in the store app, moves a store-approved request in two writes: the price and the request's figures with a hidden mark (`checked_move`, *Price set*), then the step, which clears the mark. Both of the store app's *Store Approved* to *Price set* steps need that mark and the request last saved by an installed app's own user (`SET_FROM_STORE` in `applier.py`; a step's condition is read on the record as it was before the save). So no person, the Administrator included, can mark a store-approved price set before the service has checked it, in the minute before its pass too; while the service is not connected, head office approves the request and the applier marks it from *Head Office Approved*. A site still on the store app's 1.3.0 has no mark: the service's second write meets 1.3.0's own condition. Deploy this service before a site takes the store app's 1.4.0, whose steps refuse the earlier service's one write;
- for each price set in the last 30 days, counts the tills that sell from its price list and have been in touch since (`Retail Device Trust.last_contact`: any contact, not the price itself). It names the other tills, the ones still to take the price, by store. A price list has no store, so the store app counts in the same way. A till that was replaced stays enrolled for good, so one not in touch for 30 days is left out, and the request says how many are, and at which stores. A device's label, such as *Mac (BYOD)*, can repeat at every store.

It runs on sites whose release has no *Apply the approved price* task (26.12.0, and v15). It also dates a price, which that task does not do. Settings: `IVN_LIBRARY_APP`, `APR_PREFIX` (`IVENDNEXT APR` or `IVENDNEXT APS`), `APR_STORES=1` for the store app, `PP_STATE`. Its tests are `tests/test_applier.py`.

## Versions

### 0.4.2

- **`applier/` 1.6.0, 29 December 2026:** a store manager's limit is measured from the shelf price on the day the new price starts. While an offer ran, it was measured from the offer's: for an item of 100.00 on offer at 80.00, a new price of 84.00 for the day after the offer passed a limit of 5%, and 96.00 waited for head office. Both apps' requests now give the change, and the margin change, from the shelf price, and say which offer the new price would end.
- **`applier/` 1.6.0, 29 December 2026:** the store on a manager's approval rule limits that manager to the store, all its tills included. With the store app's 1.6.0, a rule also says what a limit of 0 means. An older rule with a limit of 0 still has no limit, until it is saved again.
- **`applier/` 1.6.0, 29 December 2026:** a manager with a limit no longer passes any price for an item that has a price by the box alone. An item with variants gets words that say why no price is written. A request that waits gives the change as it stands when its price is changed.
- **`applier/` 1.5.2, 28 December 2026:** the price approved last stands. With two approved requests for one item on one day, when only the older one's save was lost, its next try wrote the older price over the newer one. It now leaves the newer price, or one changed in Desk since, and the request says so.
- **`applier/` 1.5.2, 28 December 2026:** a price no longer waits for tills that were replaced: one not in touch for 30 days is left out of the count.
- **`applier/` 1.5.1, 28 December 2026:** a retailer whose site is down holds up nobody else's prices. The hosted service took its retailers one after another, and waited 20 seconds or more for a site that did not answer. It now serves 16 side by side.
- **`applier/` 1.5.1, 28 December 2026:** a load of a hundred requests or more goes through on a site far away. The service marks its events done 20 at a time (100 before), so a pass that runs out of time keeps what it did, and a price approved behind the load is set.
- With this version `applier/`, the price service, was 1.5.0. The sample is called *Store price requests*, and the App library's two apps are *Price approvals* (`ivendnext_apr` 1.2.0) and *Store price requests* (`ivendnext_aps` 1.5.0). Ids, record types and addresses stay.
- **The price service counts a till order once** in the units sold and in the margin change. In `ivendnext_apr` an order handed over counted three times, in `ivendnext_aps` twice, and each change of it once more, so for an item sold by order an approver saw two or three times the margin at stake.
- **A price by the pack is left alone.** An item can have a price each and another that counts only for 10, 20 or 30 units (*Packing Unit* on its Item Price). The service took the newest of the two as the price now, or as the cost. It ended the pack's price without a word, and where both started on one day it wrote the new price over it, so one unit had no price. It now shows and writes the price of one, takes a cost by the pack only where the item has no other, and says on the request that packs sell at the new price from its day.
- A new price that starts on the day of a dated price (a week's offer, say) takes its place and has no end day. Before, it kept the offer's *Valid Upto*, and the item had no price after that day.
- A price is written as it was typed, in three decimals too (0.375 was written as 0.38).
- A margin that cannot be worked out stays blank on the form (0% before), and a request with such a figure is saved once, not three times.
- A request still open keeps the figures it shows until it is saved again: before you approve it, the requester adds a word to *Reason* and saves. A request already set keeps its old figures.

### 0.4.1

- The store manager's *Approve* step says its condition in words (`condition_words`): the install screen reads *PP APS Approve is offered only when the price now is set and the new price is within 10% of it* (release 27.1.0 or later; on release 26.12.0, or older, it installs as 0.4.0 did).

### 0.4.0

- **No service.** Approving runs iVendNext's task *Apply the approved price* (release 27.1.0 or later). The task sets the new price on the price list in the same step and tells the approver. This version removes `approvals_stores.py`, its *Apply* step (*Mark price set*) and the *Store price applier* role. iVendNext chooses the price row: the same row that prices a sale today.
- The store manager's limit is now the step's condition: a change of up to 10% from the request's *Price now* (a new field). Above the limit, or for a first price, Desk offers only head office's *Approve*.
- Three states, *Requested*, *Approved* and *Rejected*; nobody approves a request they raised (`allow_self_approval: 0` on both approve steps); iVendNext mails the approvers when a request waits (`send_email_alert`).
- The workflow opens already laid out in the Workflow Builder (`workflow_data`).
- The day's export was removed with the service. Head office exports the requests from the list's Report view, because the install gives it the report and export rights. Each request's timeline says who approved it.
- **Updating from 0.3:** a request still in *Store Approved* or *Head Office Approved* has no step out after the update; apply or reject it before updating.
- Nobody can edit an approved or rejected request, and *Price list* offers only selling price lists.

### Earlier versions

- 0.1.0 to 0.3.6 set the price with an outside service and a *Store price applier* who pressed *Mark price set*.
