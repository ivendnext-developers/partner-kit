<!-- Source: ivendnext/iVendNext_PWA docs/extending/transfer_to_receipt.md @ fdbdb604a7c8, copied unchanged except the links: its one home is there; a defect here is a defect there: report it through the feedback forms (feedback/README.md in this repository), and we take it to the product's board. -->
# Transfer to receipt — the entry that receives a shipment in transit

**Who this is for:** whoever builds an app that receives stock sent between two stores, such as one that receives a
shipment nobody received. It is a call, not an extension point.

## The call

`POST` `/api/method/ivendnext_mpos.api.v1.transfer_to_receipt`, from release 27.1.0:

```json
{"source_name": "MAT-STE-2027-00041"}
```

`source_name` is the Stock Entry that sent the shipment: submitted, *Material Transfer*, *Add to Transit* ticked. The
ones still to receive have `docstatus` 1, `add_to_transit` 1 and `per_transferred` under 100.

The answer (over HTTP, under `message`) is the Stock Entry that Desk's **End Transit** button builds, **not saved**
(shortened here):

```json
{"doctype": "Stock Entry", "docstatus": 0, "purpose": "Material Transfer", "outgoing_stock_entry": "MAT-STE-2027-00041",
 "items": [{"item_code": "PARKA-M", "qty": 5.0, "uom": "Nos",
            "s_warehouse": "Goods In Transit - CR", "t_warehouse": "Harbour Mall - CR",
            "against_stock_entry": "MAT-STE-2027-00041", "ste_detail": "k3v9q0d1ta"}]}
```

Each line is a sent line with the quantity not received yet, out of the transit warehouse and into the store its stock
request names. When everything was received, there are no lines. A receipt somebody saved and has not submitted does not
count: its goods are still in the answer.

**Nothing is received until you save that entry and submit it.** The call makes no stock entry and moves no stock. To do
both in one step, `POST` the answer to `/api/resource/Stock Entry` with `docstatus` 1.

## Before you save

- **Empty `additional_costs`.** The costs of the sent entry (its freight) come back on the answer. They are already in
  the value of the goods, and would be counted a second time.
- **Leave the shipment to a person when the store has counted since:** a submitted *Stock Reconciliation* made after the
  shipment was sent names that store and one of the items. The count may have added the goods already, and receiving
  them would add them twice.
- **Leave it to a person too** when a line is one of these:
  - its sent line (`ste_detail`) has a `serial_and_batch_bundle`, and the answer's line has no `batch_no`, no
    `serial_no` and no bundle. The site would then pick for itself from everything in the transit warehouse, and can
    receive another shipment's batch;
  - its item has serial numbers, and the line has a `batch_no` with no `serial_no` and no bundle: the site would pick
    the numbers;
  - it has more numbers in `serial_no` (one a line, or with commas) than its `transfer_qty`: some were received
    already, and the line lists every one sent;
  - it has no `t_warehouse`: it was sent without a stock request, and nothing says which store it is for.

## What a call leaves on the site

- **Where *Use Serial / Batch fields* (*Stock Settings*) is on: nothing.**
- **Where it is off: one draft *Serial and Batch Bundle* for each batch or serial line,** in the name of the user who
  called, tied to no document. The line names it in `serial_and_batch_bundle`, and the entry takes it when you save.
- **Asked twice, two.** The one you do not use stays a draft. It holds no stock.

So **an app that does not save the entry it asked for deletes the bundle it was handed**, and never asks in a loop.
Deleting it takes *Delete* on *Serial and Batch Bundle*: a user without that right is still handed the bundle, and
cannot remove it.

**Always `POST`.** A `GET` is answered too, but the site keeps nothing a `GET` makes: the bundle its answer names is
gone.

## Rights and refusals

- **To ask:** *Create* on *Stock Entry* and *Read* on the shipment. Without them the call is refused (403) and leaves
  nothing.
- **To receive:** *Submit* on *Stock Entry* as well, and for batch or serial goods *Create*, *Write* and *Submit* on
  *Serial and Batch Bundle*: the site makes the receipt's bundles in your user's name.
- **To look first,** as above: *Read* on *Item* and *Stock Reconciliation*.

417 means that this entry is not a shipment in transit (it
was cancelled, or *Add to Transit* is not ticked), or that the site is on an earlier release, which has no such call.

**Do not hold your app's own user to certain stores** (a *User Permission* on Warehouse). The shipment names the
sending store as well, so a user held to the receiving store and its transit warehouse alone is refused.

## Telling an AI assistant

> `POST` `ivendnext_mpos.api.v1.transfer_to_receipt` with `source_name` (the Stock Entry that sent the shipment).
> Before you save the answer, empty `additional_costs`. Leave the shipment to a person if a submitted Stock
> Reconciliation made after it was sent names the store and one of its items; if a line has no `t_warehouse`;
> if its sent line (`ste_detail`) has a `serial_and_batch_bundle` and the line has no `batch_no`, `serial_no` or bundle;
> if its item has serial numbers and the line has neither `serial_no` nor a bundle; or if `serial_no` lists more numbers
> than `transfer_qty`. Otherwise `POST` it to `/api/resource/Stock Entry` with `docstatus` 1. If you do not save it,
> delete each bundle its lines name in `serial_and_batch_bundle`. Ask once for each receipt; never ask in a loop.
