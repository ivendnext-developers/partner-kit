# S89: Trade-in (`pp_trd`)

A customer hands in an old phone or tool at the till against a new one. The cashier presses **Trade-in** on the sale, scans the device's IMEI or serial number, picks its condition and reads out the value from the retailer's trade-in price list. The device goes into the store's trade-in location at that value, by its serial number. The customer gets the value as one of the retailer's own gift cards, whose number goes on the sale. Above the store's limit, or above the price list, a store manager approves it first.

| Where | What happens |
|---|---|
| **Trade-in price** in Desk | the buying team keeps one row a model: a value for *Like new*, *Good* and *Worn*, and the item an unknown device enters stock as |
| the store's **Warehouse** | *Trade-in location* and *Trade-in limit without a manager* |
| the till → **Trade-in** | the page opens over the sale: scan, model, condition, value, **Take it in** |
| **Trade-in** in Desk | a store manager takes **Approve**, **Drop** or **Undo**; the back office finds the devices that came back |
| **Checkout** → **Gift Card** | the credit pays, in full or in part, at any store that takes gift cards |

![The page over a sale on a counter till, on a demo site (release 26.12.0): a drill's model, its three conditions with their values, and the value to the customer](screenshots/01_the_value.png)

![Credit ready: the value, a barcode and the gift card's number for the customer to photograph](screenshots/02_credit_ready.png)

![A trade-in above the store's limit in Desk, with Approve and Drop under Actions](screenshots/03_a_manager_approves.png)

**Industries:** Electronics and phones

**When to use it:** a retailer takes customers' old devices against new ones, or buys them for credit.

## Start from it

```bash
ivn new acme_trade_in --from s89
```

## One figure, made once

The **agreed value** on the trade-in is the stock receipt's rate, the gift card's total and the balance record's amount. Nothing is read again from the price list once the take-in has begun.

- **Only a cashier's page starts a take-in,** because the device is then in the cashier's hand. The once-a-minute pass never starts one, not even one a manager approved after the customer left. It finishes a take-in whose stock receipt is booked, and ends the others with nothing booked.
- **One winner.** A caller first writes its step's name on the record as it was read, then takes the workflow's own step. The site accepts one writer and gives the step once. Never write the state itself: a write that changes nothing passes, and two callers would both believe they had won.
- **The order:** the stock receipt, the card's number on the trade-in, the card with nothing on it, its balance. Each is looked for before it is made, so a run that stopped anywhere is taken up again. No card is made before the receipt is read as booked.
- **The receipt's difference goes to the gift card account,** a liability, so that spending the card brings that account back to where it was. A card is spent at any store, so every gift card payment method of the company must use one account; the app refuses to start otherwise.
- **An item valued at standard cost is refused** (release 27.1.0): it would enter stock at its standard rate, and book a gain nobody made.

`trd.py` holds the rules; `service/app.py` the take-in (`go_on`, `finish`), the pass and **Undo**; `service/page.js` the till's page.

## A device the retailer sold before

iVendNext knows its serial number, so it comes back under its own item, and the list shows *Came back*. **If a till sold it before, the till does not sell it again:** a unit sells once there. The back office sells it on a sales invoice out of the trade-in location, or sends it on. ⛔ **Never return such a device against its first sale.** While it is in stock the site refuses that return. After the back office has sold it on, the return books: it pays back the first price and takes the device into stock a second time. The list then ticks *Sale returned*, and the trade-in names the return.

A device bought elsewhere enters under the price row's *Enters stock as* item, and a till sells it once it is moved to the selling location.

## What to change

- **The conditions:** `GRADES` in `trd.py`, the three value fields on *Trade-in price* and the options of *Condition*.
- **When a manager decides:** `needs_manager` in `trd.py`. Who decides, and any step before or after, is the retailer's to change in the workflow.
- **Store credit in place of a gift card:** the engine keeps store credit for refunds, and a trade-in is not one.
- **The names:** `TRD_PREFIX` names the record types for the service.

More: the [recipe](../../recipes/trade_in.md).

**Who needs a licence:** a Desk user for the manager who approves, the buying team and the back office. Cashiers need none beyond their till's.

**The customer sets, in this order:**

1. A gift card item for trade-in credit only: **Allow Multiple Redemptions** ticked, **Expiry Days** 0, and **Recharge**, **Cashback** and **Use as Store Credit** not ticked. It is chosen in *Trade-in settings*. A later change of the item reaches every trade-in card that still holds credit.
2. The *Trade-in price* list.
3. For each store, a trade-in location, named on the store's Warehouse with the limit. With no limit, every trade-in needs a manager.
4. **The key.** **Trade-in** is on the tills from the install on release 27.1.0. On release 26.12.0, or when the app was installed there: in **POS Studio**, tick it under **Apps** on the till themes the stores use. A theme that came with the till cannot be changed: **Save as a new theme** first, then **Apply to…** for the POS Profiles.
5. **Check setup** on *Trade-in settings*: it writes what is missing, store by store.

A partner running the service for one retailer sets `IVN_PAGE_SECRET` and `IVN_SETUP_SECRET`, handed back at install as `pp_trd:sub:page` and `pp_trd:sub:setup`.

What the app's role may do, and no more: *Read* on Serial No, Item, Warehouse, POS Profile, Payment Template, Mode of Payment, Account, Company, Stock Settings and POS Invoice; *Read*, *Write*, *Create*, *Submit* and *Cancel* on Stock Entry, and all of them but *Read* on Serial and Batch Bundle, which the site makes with each serial number's receipt (the service never names one itself, and the site refuses the app's user when it submits or cancels one that belongs to another entry); *Read* and *Create* on Gift Card; *Read*, *Create* and *Submit* on Gift Card Balance. The app's user can therefore set the balance of any gift card and book stock entries: tell the retailer so. Every list read names its fields. No customer's record is read; the till sends the customer's id with the sale.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s89_trade_in/tests -p 'test_*.py'` (laptop tests, against a stand-in site; the page's under node) and `python3 samples/s89_trade_in/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it at the till

- Make a price row for an item you sell, and an item with serial numbers for *Enters stock as*. Name a trade-in location and a limit on the store, and press **Check setup**.
- On release 26.12.0, or when the app was installed there, switch **Trade-in** on in the till theme. Ring up something, press **Trade-in**, type any number as the device's, pick *Good* and press **Take it in**.
- Press **Done**, then **Apply**. Press **Checkout**, then **Gift Card**, and type the number: the value comes off.
- Type a value above the limit. Open the trade-in in Desk as a store manager and take **Approve**: the open page goes on by itself.
- Scan the same device again: the page shows its credit, and nothing is made twice.
- Take **Undo** on one whose credit is unspent. Within a minute the receipt is canceled and the card holds nothing.

## When something is down

- **The service, or the site, does not answer at the press:** the page says to try again in a minute, and the sale goes on without the trade-in. If no stock receipt was booked, nothing is taken in later. If one was, the pass finishes the credit, and the next scan of the device shows its number.
- **The till is offline:** the key and the credit both need the network.
- **The page's 15 minutes run out while a manager is awaited:** press **Trade-in** again and scan the same device.

## What was proven where

- **Laptop:** the tests above, and the barcode read back from a picture of the page by a computer's own reader.
- **Our test bench** (the product's code of 23 December 2026, release 27.1.0's): 47 trade-ins, one receipt, one card and one opening balance at the agreed value for each one taken in, and nothing for the others; three callers at the same moment, sixteen times; a stop in seven places; an undo of an unspent credit, a part-spent one, a device that had left and a cancel the site refused; credit spent at two stores, one on a Payment Template, with both days closed and the gift card account back where it was; the retailer's own steps.
- **A demo site on release 26.12.0:** the whole day at a real till, the manager's steps in Desk, the back office's invoice, a first sale's return refused and then booked, and the workflow changed in its own form.

## Versions

### 0.1.1

- **A trade-in price stays with its model when the item is renamed in Desk.** iVendNext moves the price's *Model* to the new name and leaves the price's own name. A record type named by a field (`"autoname": "field:item"`) writes its own name back into that field at each save, so the first save after a rename pointed the price at an item that no longer existed, with no word to anyone: a device of that model that iVendNext knows got no price, unless *Enters stock as* names the same item, and the page listed the model under its old code. A property setter in the manifest now names each new price by a number (`format:PRICE-{#####}`), and `title_field` heads it with its model. Prices that a site already has keep their names.
- **Put right a price that was lost:** its *Model* names an item that is gone. After the update, open it, pick the model and save.
- The manifest alone (manifest 0.1.1): the service is unchanged. In a copy, take the title and the property setter, and never read a price by its record name.

### 0.1.0

- First version in the kit: a device valued and taken into stock at the till, its value given as a gift card, and a manager's approval above a limit.

## Make it your own

`tools/manifest/rename.py` makes your copy with your prefix, and `TRD_PREFIX` tells the service. A partner usually adds a test checklist to the page (screen, battery, account lock), a slip for the customer to sign, or a price feed from a buy-back company in place of the price list. `tools/deploy/copy_records.py` moves the price list.
