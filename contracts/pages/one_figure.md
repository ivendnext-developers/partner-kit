<!-- Source: ivendnext/iVendNext_PWA docs/extending/one_figure.md @ b36471ac3a54, copied unchanged except the links: its one home is there; a defect here is a defect there: report it through the feedback forms (feedback/README.md in this repository), and we take it to the product's board. -->
# One figure at a time — an item's tax, a till's cash, one unit's price, a record's name, what was refused

**Who this is for:** whoever builds an app that needs one figure and should not be sent the rest: an item's
cost, a store's sales, a customer. Three reads and two saves. Each asks the rights of the user who calls, and
answers only the keys shown here. All from release 27.1.0, but `bulk_update`, which is older; on an earlier one they
answer 417, *Failed to get method for command*.

| You need | Call `/api/method/ivendnext_mpos.api.v1.…` | Your user needs |
|---|---|---|
| the tax on an item, or on many, at a store | [`item_tax`](#an-items-tax) | *Read* on *Item* |
| the cash in an open till, against its limits | [`till_cash`](#a-tills-cash) | *Read* on *POS Opening Entry* and *POS Closing Entry* |
| what a till rings for one unit now, promotion included | [`unit_price`](#one-units-price) | *Read* on *Item* |
| to make a record and get its name back | [`insert_many`](#a-record-made-its-name-back) | *Create* on that record type |
| to change or submit many, and hear only of what was refused | [`bulk_update`](#many-records-changed-or-submitted-and-nothing-sent-back) | *Write* on each, and *Submit* to submit one |

The three reads take `GET` or `POST`, write nothing, and keep a user who is held to some stores to those stores.
Send lists and objects as JSON. The answers below come under `message`. *Not permitted* (403) means that the right is
missing, or that the store or register named does not exist or is not one of your user's: check the name first. An
empty list, or one longer than the call takes, is 417.

A *store* is a *Warehouse* with a till, by its full name (`Harbour Mall - CR`); a *register* is a *POS Profile*, which
names its store in `warehouse`. To list either, your user needs *Read* on it.

## An item's tax

```json
{"store": "Harbour Mall - CR", "items": ["PARKA-M", "TEA-250"], "rates": {"PARKA-M": 104.35}}
```
```json
{"store": "Harbour Mall - CR",
 "items": [{"item_code": "PARKA-M", "item_tax_template": "Clothing 5% - CR", "item_tax_rate": "{\"VAT - CR\": 5.0}"},
           {"item_code": "TEA-250", "item_tax_template": null, "item_tax_rate": "{}"}]}
```

- **It is the item tax the store's till uses,** wherever it is set: on the item, on the style of a size, on the
  item's group or a group above it, for this store only, or as the store's own *Item Tax Template*.
- **`item_tax_rate` is JSON text:** each tax account and its percent, as `get_item_details` gives it, or `"N/A"` for a
  tax that the template marks *Not Applicable*.
- **`null` means no tax of its own.** The item is then taxed by the register's *Sales Taxes and Charges Template*
  alone, if it has one. It does not mean tax-free.
- **`rates`,** the net price of one unit by item code: send it for an item whose tax depends on its price. Without
  it such an item is judged at a price of 0.
- **`tax_category`,** where the sale has one (the POS Profile's, or the customer's). Left out, there is none.
- **Up to 500 items a call,** each answered once, in the order asked. An item your user may not read, or that does
  not exist, is left out: compare the codes.

`get_item_details` answers a tax too, with the item's cost and accounts, and leaves out the store's own template.
Use this call when the tax is all you need.

## A till's cash

```json
{"till_days": ["POS-OPE-2027-00031"]}
```
```json
{"till_days": [{"till_day": "POS-OPE-2027-00031", "currency": "USD", "cash": 1120.0,
                "warning_level": 1000.0, "lock_out_level": 1500.0, "warning": true, "lockout": false}]}
```

- **`cash`** is what the drawer holds by the till's count: the opening float, the cash sales less the change given
  back, and the cash moved in and out. Nothing of the sales is in the answer.
- **The two levels** are those of the *POS Shift Profile* of the day's team, else of the person who opened it. One that
  is 0 is not set. **`warning` and `lockout`** are the till's own word: use them, and don't compare the figures yourself.
- **`cash` is `null` where the till checks nothing:** the day is closed, it has no cash drawer, neither level is set
  (both levels are then 0), or the register's default payment method is not a cash one ticked *Affects Tipple Point*.
- **The open days** are the *POS Opening Entry* records with `status` *Open* and `docstatus` 1. Send up to 100 names a
  call. A day your user may not read is left out, and so is a day your user works, alone or in its team: a cashier
  counts the drawer before the till says what it should hold.

**An open day's cash is told to every user who may read both *POS Opening Entry* and *POS Closing Entry*,** also one
who may not read a sale. The *Retail Cashier* role comes with both. The retailer's administrator decides who has them:
say so where your app asks for them.

## One unit's price

```json
{"pos_profile": "Harbour Mall Till 1", "item_code": "PARKA-M"}
```
```json
{"rate": 84.0, "price_list_rate": 120.0, "uom": "Nos", "currency": "USD"}
```

- **`rate`** is what that till rings for one unit at this moment, with today's promotion on the item in it;
  **`price_list_rate`** is its price before any. The two are equal when no offer cuts a single unit: *buy 2, get
  1 free* does not. To name the offer beside the price, ask [`price_check`](price_check.md) with `with_offer`.
- **An offer on the whole sale is in neither figure:** *10% off the total* comes off the total, not the item. Nor is a
  tax the register adds on top of its prices.
- **A `price_list_rate` of 0 is *no price*,** never *free*.
- **Goods sold by weight are priced for one whole unit.** An offer falls on whole units: with 30% off a kilo of 10.00 the
  answer is 7.00, and 0.350 kg pays 10.00 a kilo. The till's own shelf label says 10.00.
- **`uom`** is the unit priced. Send one (`"uom": "Box"`) for a pack's own label; left out, it is the unit a tap on
  the item rings, as in `item_prices`.
- **For the store's walk-in customer only.** You can't name a customer, so no customer's own price is ever told.
- **An item kept by lot is priced for the lot the till picks for a new line,** by the site's *Stock Settings*. Where that
  lot has a price of its own, `rate` and `price_list_rate` are that lot's: `item_prices` answers the item's own price.
- **404:** no such item, or one your user may not read. **403:** no *Read* on *Item*, a register that does not exist
  or is switched off, or another store's. **417:** the till will not ring one unit of it (a style without its size,
  an item with a choice to make, a unit it is not sold in); the message says why. A price the site refuses as below
  cost is refused too, and the message says only that the till won't sell it.
- Ask for one label at a time. For a whole price list without promotions use `item_prices`, 500 items a call.

## A record made, its name back

The record API answers a new record with the whole record: a stock entry comes back with the cost of every item on it.
`insert_many` makes it and answers its name:

```json
{"docs": [{"doctype": "Stock Entry", "stock_entry_type": "Material Transfer", "company": "Coast Retail",
           "docstatus": 1,
           "items": [{"item_code": "PARKA-M", "qty": 1, "s_warehouse": "Harbour Mall - CR", "t_warehouse": "Returns - CR"}]}]}
```
```json
["MAT-STE-2027-00412"]
```

- **It is a list, also for one record:** 1 to 200, of any record types, by `POST` or `PUT`.
- **As your user:** each record is made in its name and with its rights, like one made through the record API. Without
  `docstatus` it is a draft. `"docstatus": 1` submits it as it is made, for a user who may submit.
- **All or none.** One record refused refuses the call, and nothing of it is kept.
- **Asked twice, it makes two.** After a call with no answer, look for your record by a reference of your own before
  you ask again.
- **Submit as you make it.** To submit a draft you made earlier, `PUT` `{"docstatus": 1}` to
  `/api/resource/Stock Entry/<name>`: refused, it stays a draft. That call answers with the whole record.

## Many records changed or submitted, and nothing sent back

`bulk_update` changes or submits records that exist, by `POST` or `PUT`, and answers only what was refused:

```json
{"docs": "[{\"doctype\": \"Stock Entry\", \"docname\": \"MAT-STE-2027-00412\", \"docstatus\": 1}]"}
```
```json
{"failed_docs": []}
```

- **A table you send replaces all its rows.** Send every row, each with its `name`. Send `modified` as you read it too:
  a record that somebody changed since is then refused, not written over.
- **It answers 200 to a refusal too.** Read `failed_docs`: each entry has the `doc` you sent and, in `exc`, why. A record
  that is not listed is saved.
- **Each record is saved on its own, in the order sent.** From release 27.1.0 nothing is kept of one that is listed: a
  submit refused for its stock is still a draft, and no stock has moved. **On an earlier release never submit with it:** a
  submit it lists may be kept, with a part of its stock moved, and a record it does not list may be lost. A till's
  close (*POS Closing Entry*) saves parts of itself as it goes: read its `status` when it is listed.
- **A call cut short keeps the records it had already saved.** When no answer comes, ask the site which they are (read
  `docstatus`, or the field you changed, by the names you sent), and send the others again.
- **Call it over HTTP, as a request of its own.** From inside another call or another job on the site it is refused.

## What to tell an AI assistant

*For an item's tax call `item_tax`, for a till's cash `till_cash`, for the price a till rings now `unit_price`, each
under `ivendnext_mpos.api.v1`. Make records with `insert_many`, submitted as they are made where they should be; change
or submit many with `bulk_update` and read its `failed_docs`. Never read a sale, a customer or a cost to work one of
these out.*
