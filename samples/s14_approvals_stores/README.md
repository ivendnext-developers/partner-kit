# S14 — price-change approvals across stores

A chain wants a price change to need a yes: a store manager's yes for a small change, head office's yes for anything bigger, with each store seeing only its own requests. A request names its store, the price now and the new price. The store's manager approves a change of up to 10% from the price now; head office approves any change. **Approving sets the price**: iVendNext's own task *Apply the approved price* writes the new price on the price list in the same step, and tells the approver. One workflow on the sample's own record type, with no service.

![The workflow in the Workflow Builder: Requested, then Approve by the store manager or head office, or Reject](screenshots/01_the_flow_in_the_builder.png)

**Industries:** Thrift and resale

**When to use it:** an approval whose approver depends on the store, and on how big the change is. For one retailer with one approver, S11 is enough.

**Needs a v16 site to set the price.** On a v15 site the workflow installs without its task: approving moves the request to *Approved* and sets no price, so someone allowed to change prices sets it on the price list.

## Start from it

```bash
ivn new acme_store_approvals --from s14
```

## What to change

What a partner usually changes:

- **The roles:** `allowed` on each step in `manifest.json` (*PP APS Requester*, *PP APS Store Manager*, *PP APS Head Office*; Desk shows them as *Store price requester*, *Store price approver* and *Head office price approver*). Use the chain's own roles if it has them.
- **The limit:** the store manager's *Approve* step's `condition`, `doc.new_rate` within 10% of `doc.price_now`. Change the two numbers, or the customer's administrator changes them in the Workflow Builder; your next version keeps her change ([what an update does](../../recipes/approvals.md#when-the-customers-administrator-changes-it)). *Price now* is what the requester typed when raising the request, so the store manager checks it, and it may be out of date by the time she approves.
- **The fields of a request:** `item`, `price_list`, `store`, `price_now`, `new_rate` in `manifest.json`. The task reads `item`, `price_list` and `new_rate` by those names.

More: the [recipe](../../recipes/approvals_stores.md).

**The customer sets:** who holds each role, and each store manager's and requester's store (a User Permission on *POS Profile*). Head office has none, so it sees every store; a store manager or requester given the role without one sees and approves every store too. A manager who also raises requests cannot approve her own: they go to head office.

## Run it

```bash
ivn check
ivn try
```

Then, on your v16 sandbox: as a requester, raise a request with *Price now* 500 and *New price* 525; as that store's manager, open it, then **Actions** → **Approve**. It reads *Approved*, the message says the item's new price, and the price list shows it. Raise one at 750: the store manager's **Actions** hold only **Reject**, and head office approves it.

![The store manager approves; the new price is set and said](screenshots/02_approved_price_set.png)

## The App library's copies, and their price service (`applier/`)

The App library's *Price change approvals* (`ivendnext_apr`) and *Price change approvals across stores* (`ivendnext_aps`) keep this sample's earlier shape: an *Approved* state (*Store Approved* or *Head Office Approved* in the store app), then *Price set*. Since their 1.1.0, `applier/` sets their prices: a function with a pass a minute, hosted once for each app, that follows each app's feed on its requests and

- works out each raised request's figures: the price now, the cost from a buying price list, the margin at the new price, the units sold in the last four weeks and the margin change at those units;
- writes an approved price on its list **dated from the request's *Takes effect on*** (a new Item Price row; the row in force before ends the day before), so a price approved today for Monday is on every till before Monday, and moves the request to *Price set*;
- in the store app, holds a store manager's yes for head office when the margin is below the item group's floor (*Margin floor*, the nearest group's counting) or the change is beyond that manager's limit (the approval rule's `limit_pct`), and says why on the request;
- counts, for each price set in the last 30 days, the tills selling from its price list (a price list has no store, so in the store app too) that have been in touch since, and names the others by store (a device's own label, such as *Mac (BYOD)*, repeats at every store) (`Retail Device Trust.last_contact`: any contact, not the price itself) and names those still to take it.

It runs on sites where iVendNext's own *Apply the approved price* task does not (v15), and it dates a price, which that task does not. Settings: `IVN_LIBRARY_APP`, `APR_PREFIX` (`IVENDNEXT APR` or `IVENDNEXT APS`), `APR_STORES=1` for the store app, `PP_STATE`. Its tests are `tests/test_applier.py`.

## Versions

### 0.4.0

- **No service.** Approving runs iVendNext's own task *Apply the approved price* (v16), which sets the new price on the price list in the same step and tells the approver; `approvals_stores.py`, its *Apply* step (*Mark price set*) and the *Store price applier* role are gone. The price row is the one a sale is priced by today, chosen by iVendNext.
- **The store manager's limit is the step's condition:** a change of up to 10% from the request's *Price now* (a new field). Above it, or for a first price, only head office's *Approve* is offered.
- Three states, *Requested*, *Approved* and *Rejected*; nobody approves their own request (`allow_self_approval: 0` on both approve steps); the approvers are mailed when a request waits (`send_email_alert`).
- The workflow opens laid out in the Workflow Builder (`workflow_data`).
- The day's export went with the service: head office exports the requests from the list's Report view (the install gives it report and export), and each request's timeline says who approved it.
- **Updating from 0.3:** a request still in *Store Approved* or *Head Office Approved* has no step out after the update; apply or reject it before updating.
- An approved or rejected request is closed to editing, and *Price list* offers selling lists only.

### Earlier versions

- 0.1.0 to 0.3.6 set the price with an outside service and a *Store price applier* who pressed *Mark price set*.
