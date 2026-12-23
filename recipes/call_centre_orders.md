# Call-centre orders

This recipe sends each phone order to the store that serves the customer's district. A retailer with a call center takes orders by phone and ships each one from that store. The agent should enter the order once, without having to know that store. The recipe uses the retailer's district tree and one button. The manager sets a **Serving store** on each district of the **Territory** tree. The agent presses **Send to store** on the draft order. Your service writes that store's warehouse on the order and on every line, and the store then sees the order in its list. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants to route orders by district without code inside the retailer's iVendNext.

**Reference implementation:** `samples/s35_call_centre_orders/`.

**When to use it.** Use it when the routing table belongs to iVendNext (district → store) and the routing is the same every time. iVendNext cannot do the routing alone. A manifest cannot fetch into the order's warehouse field, a save rule writes only numbers, and iVendNext never copies the header's warehouse down to the lines. So a service writes the warehouse, and a person asks for it with a Desk action. For a check that only refuses a wrong warehouse at submit, use a document check ([recipe](document_check.md)) instead; it never routes.

**The four rules, here.** No code runs inside the retailer's iVendNext. One address is called, your service, and only when someone presses the button. The service changes only the warehouses on a draft order, with the tax rows the new store needs: it sets no price and no tax amount, never touches a submitted order, and never writes over an edit someone saved after it read the order. iVendNext's save works out the order's prices and tax again at the new warehouse, and the service tells the agent.

**Who needs a licence** for *Call-centre orders*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the agent and the store see

1. The agent enters the order as today. Its **Territory** comes from the customer and can be changed for this order (a gift, a second address). If the lines have no warehouse yet, the agent picks any store in *Set Source Warehouse*: the order cannot be saved without one, and the press replaces it. The agent saves it.

   ![A draft order on a demo site, entered at New York (SoHo) with Send to store at the top; the red dots say New York has neither line](../samples/s35_call_centre_orders/screenshots/05_send_to_store.png)
2. The agent presses **Send to store**.
3. The service answers *Sent to store* with the sentence *This order and its 2 lines now ship from Maadi Store, the store for Maadi.* The form reloads with the store in *Set Source Warehouse* and on every line. For a district with no store set, the answer says which territory's store it took: *"…the store for Cairo, which Heliopolis is part of."*

   ![Sent to store on a demo site: This order and its 2 lines now ship from Jersey City, the nearest store with every line in stock (the store for Manhattan has not)](../samples/s35_call_centre_orders/screenshots/06_sent_to_store.png)
4. The agent submits the order. The store's staff find it in their Sales Order list, filtered on their *Set Source Warehouse*. Its delivery note ships from their warehouse.

Pressed again, the button says *Already with its store* and changes nothing.

**With *Ship from: The nearest store with the stock*** (sample version 1.2.0), the press keeps the district's store when it holds every line. Otherwise the answer reads *"This order and its 2 lines now ship from Zamalek Store, the nearest store with every line in stock (the store for Maadi has not)."* When no store holds every line, the order goes to its own store with *"No store has every line in stock."* first, as a warning, and a press after it says so again. When the district's store cannot ship (a group, disabled or another company's), the answer says *"(the store for Maadi cannot ship it)"*.

## Steps

1. **Add the Serving store to Territory** (a link to Warehouse, shown in the Territory list and as a filter):

   ```json
   "custom_fields": [
     {"dt": "Territory", "fieldname": "pp_cco_store", "fieldtype": "Link", "options": "Warehouse", "label": "Serving store",
      "insert_after": "parent_territory", "in_list_view": 1, "in_standard_filter": 1,
      "description": "The store whose warehouse ships call-centre orders for customers in this territory. Leave it empty to use the store of the territory above."}]
   ```

2. Add the button on a draft **Sales Order's form**, for the roles that take orders, sending only the order's name and territory (your service reads the rest itself), and the service that answers it ([Desk action recipe](desk_action.md)):

   ```json
   "extension_subscriptions": [
     {"key": "route", "point": "desk_action", "label": "Send to store service",
      "endpoint_url": "https://your-service.example/press/route", "timeout_seconds": 10}],
   "desk_actions": [
     {"record_type": "Sales Order", "label": "Send to store", "placement": "form", "service": "route",
      "roles": ["Sales User", "Sales Manager"], "on_draft": 1, "on_submitted": 0, "send_fields": "name, territory"}]
   ```

3. **Add a feed registration** for the app's user (it follows Sales Order). Name no user: from POS version 2.1.0.667 the install makes a separate user for the app and names it. The retailer's site hands that user's key to a hosted service that serves many retailers, after the install or an update (*Connect again* only if the site could not reach the app, or a key was lost or changed):

   ```json
   "registered_applications": [
     {"name": "PP CCO Routing feed", "description": "the routing service reads and writes sales orders as this feed's user",
      "events": ["Sales Order"]}]
   ```

4. **Write the service** (`samples/s35_call_centre_orders/route.py` and `service/app.py`, standard library). For each press:
   - check the signature (the subscription's secret);
   - read the order with the app's user: its fields by name first, then its three tables whole (see [Read and save an order without receiving its customer](#read-and-save-an-order-without-receiving-its-customer)); answer in words if it is submitted or has no territory;
   - walk the territory up the tree (`GET /api/resource/Territory/<name>`, `parent_territory`) to the first Serving store;
   - read that warehouse and refuse in words a group, a disabled one or another company's (iVendNext saves a draft with any of these and refuses it only at submit);
   - if the order already ships from that store, answer *Already with its store* and write nothing;
   - ask iVendNext for each item's tax at the new store (`POST /api/method/ivendnext_mpos.api.v1.get_item_details` with the store in `set_warehouse`: the answer's `item_tax_template` and `item_tax_rate`), and refuse in words when a taxed item has none there (see [An order's tax when its store changes](#an-orders-tax-when-its-store-changes));
   - otherwise write `{"set_warehouse": store, "items": [every line as read, its warehouse and tax template changed], "taxes": [every row as read, and one for each tax account with none], "modified": <as read>}` with `POST /api/method/ivendnext_mpos.api.v1.bulk_update` (every line, a supplier-delivered one too: iVendNext clears the header when the lines differ; and a bundle's parts, `packed_items`, whose warehouse iVendNext fills only when it is empty), read the totals, the lines' tax and the tax rows again by name, compare the totals with the totals as read, then answer `{"refresh": true, "message": …}`, saying the new total if it moved;
   - a stale write (`TimestampMismatchError` in the answer): read once more, answer *Already* if routed, else ask the agent to reload; never retry the write; any other refusal with words for a person: *iVendNext would not save this order*, never the retailer's text.

5. **Check it before it reaches a retailer:** `python3 tools/check/check.py samples/s35_call_centre_orders` (iVendNext's checker and its install's two extra refusals).

## What the retailer does

1. **Install the app.** The install adds the Serving store field and a separate user for the app, `pp_cco@integration.example` (`pp_cco@integration.invalid` where an install before release 27.1.0 made it; the install makes it from POS version 2.1.0.667), which has the role *PP CCO Integration*, made empty, and works through the API only.
2. **The role's rights come with the install.** The install gives *PP CCO Integration* read on Sales Order, the record type the feed follows, and the manifest's `role_rights` give the rest, so the retailer's administrator grants none. This needs **POS build `2.1.0.691`** or later. The rights, each for its reason:

   | Record type | Right | Why |
   |---|---|---|
   | Sales Order | Read, Write | the service reads the order and writes its warehouses |
   | Territory | Read | the walk up the district tree |
   | Customer | Read | the order's save reads its customer with a rights check |
   | Address | Read | the order's save reads its customer's billing and shipping addresses (the order's, or the customer's default ones) with a rights check |
   | Warehouse | Read | the service checks the store before the write |
   | Bin | Read | each store's stock, read only when **Ship from** asks for it (1.2.0) |
   | POS Invoice | Read | what each store's tills sold or hold for a customer, for the same reason |
   | Item | Read | whether a bundle's part is a stock item; and on a version 16 site the order's save reads its items with a rights check |

   The role reaches every sales order (read and write) and every customer, address, territory and warehouse (read; suppliers' and the company's addresses too, as a Sales User reads them): it belongs to the app's user alone.
3. **The feed** *PP CCO Routing feed* is on from the install. The site itself connects a hosted service after the install or an update, and hands it the user's key (**Connect again** on the app only if the site could not reach the app, or a key was lost or changed).
4. **Read what the service is sent** in **Retail Extension Subscription** (*Send to store service*). The service and the button (*Send to store*) are on from the install.
5. **Set a Serving store on the districts** (a Sales Master Manager): a store warehouse of the same company, never a group. A governorate's store serves its districts that have none.

   ![The Territory list on a demo site, with its Serving store column: Manhattan's store is New York (SoHo), Hudson County's is Jersey City, Travis County's is Austin](../samples/s35_call_centre_orders/screenshots/04_serving_store.png)
6. **To ship from the store with the stock** (1.2.0), set **Ship from** to *The nearest store with the stock* on each region directly under *All Territories* (the root reads *This is a root territory and cannot be edited*). A territory left empty takes the one above; a district that must keep its own orders says *Its own store*.

   ![The region Northeast on a demo site, with Ship from set to The nearest store with the stock](../samples/s35_call_centre_orders/screenshots/07_ship_from.png)
7. **Each store saves its list once**: the Sales Order list filtered on its *Set Source Warehouse*.

   ![The Sales Order list filtered on Jersey City's Set Source Warehouse, on a demo site: the two orders sent there](../samples/s35_call_centre_orders/screenshots/08_store_list.png)

   With a User Permission on its warehouse, a store's staff see the orders sent to their store and not those sent to another. Every store sees an order whose Set Source Warehouse is empty (none set, or lines on different warehouses).

## Limits

- **The territory is the customer's.** For an order to another district, change its territory before the press.
- **The stock is read at the press** (1.2.0): what is on the store's shelf less what submitted orders reserve, what its tills sold that the day's close has not yet booked, and what customers paid for and have not collected. The draft holds nothing until it is submitted, and an order is never split between stores. *Near* is the district tree, not the road distance: at each step out, a region's own store comes before a neighbouring district's, then by the territory's name.
- **A web or marketplace order** that a connector brings in is submitted with the warehouse the connector's settings name, so this button never sees it.
- **The order must be saved first:** iVendNext reads the saved order, never the form's copy.
- **Only drafts.** To send a submitted order elsewhere, cancel and amend it.
- **No notice to the store.** The store's filtered list is its inbox.
- **One order at a time:** the button is on the form only.
- **Removing the app** also removes the Serving stores with the field (the uninstall's export keeps a copy).

## Technical notes

### A store's free stock

If your app decides by what a store has to sell, copy `held_by_tills` from `service/app.py` (sample version 1.3.0). It is the engine's own rule for what a till may still sell, in the record API's list reads. Free stock is the store's Bin row, `actual_qty` less `reserved_qty` (what submitted orders hold), less what the function returns.

| At the till | Is it still on the shelf? | Counted by |
|---|---|---|
| A sale, not yet booked by the day's close | in the Bin, but gone | `held_by_tills` |
| A sale, booked | gone from the Bin | nothing more |
| A return, not yet booked | back, but not in the Bin | `held_by_tills`, as a minus |
| A return, booked | back in the Bin | nothing more. Its `consolidated_invoice` stays empty for good: the credit note's name is in `custom_consolidated_credit_note` |
| Goods paid for now and collected later | on the shelf, but the customer's | `held_by_tills`, until they are collected or brought back. The sale is booked at once and no order reserves them |
| An order waiting to be collected | on the shelf, but promised | the Bin's `reserved_qty`: the till makes a sales order for it |
| An order handed over | gone from the Bin | nothing more, though the order and its hand-over are both submitted till documents |
| A set | its parts, as the set's own line was sold | `held_by_tills`. A part's row does not say how its set was sold, so match `parent_detail_docname` to the line |

### Read and save an order without receiving its customer

An order opened by its name (`GET /api/resource/Sales Order/<name>`) brings the customer's name, tax ID, phone, e-mail and addresses, and iVendNext answers a `PUT` with all of it again. A service that only moves an order needs none of that. Do these four together (`order` and `write` in the sample; version 1.4.0):

1. **Read the header by named fields**, from the list: `GET /api/resource/Sales Order` with `fields`, `filters` on `name`. Read it first: `modified` then belongs to the state before the lines, and a save someone makes between the two reads refuses yours. An empty list means that the order is gone, or hidden from your app's user.
2. **Read each table whole, from its own record type:** *Sales Order Item*, *Packed Item* and *Sales Taxes and Charges*, with `parent` *Sales Order*, `fields` `["*"]`, `filters` on `parent`, `parenttype` and `parentfield`, `order_by` `idx asc` and `limit_page_length` 0. ⚠ A save replaces a table with the rows it is sent. A list read stops at 20 rows unless told, so an order of 21 lines would lose one; and a field left out of a row is saved empty. Leave out the fields that come back as `null`, as a record read does. A line's cost, margin, supplier and the sign-in name of whoever entered it arrive with its row: say so to the retailer.
3. **Save with `POST /api/method/ivendnext_mpos.api.v1.bulk_update`**, `docs` the JSON text of a list of one: your fields, `modified`, `doctype` and `docname`. The answer holds `failed_docs` alone. ⚠ It is 200 for a refusal too: `failed_docs` then holds the reason (`exc`, whose last line names it: `TimestampMismatchError`, `PermissionError`) and the rows you sent. `_server_messages` holds words for a person when the order itself is at fault; with none there, or for `QueryDeadlockError` and `QueryTimeoutError` (another save held the order), nothing is wrong with the order. ⚠ A refusal that comes after the order was written leaves the write in place, so read `modified` and the warehouses again before you say that nothing changed.
4. **Read again, by name, what your reply is worked out from:** the totals, `taxes_and_charges`, each line's `item_tax_template` and `item_tax_rate`, and the tax rows. Without this read, an order whose tax is not complete is answered *Sent to store*. If this read fails, the order is saved all the same: say so, and ask for the total and tax to be checked.

### An order's tax when its store changes

An order keeps its sales tax in two places. Each line has an Item Tax Template and that template's rates by tax account (`item_tax_rate`). The order has one row in `taxes` for each account. When the order is saved, iVendNext works out each row's amount from the lines, and moves the lines to the templates of the order's warehouse. **It never adds a row**, so an account with no row is not charged, and no error says so. Desk's form adds the row as a line is entered.

So an app that changes an order's warehouse, or its items, over the API does what the form does (`tax_at` and `tax_rows` in the sample):

1. Ask `get_item_details` for each item at the new warehouse. An answer with no `item_tax_template` means that iVendNext found no tax there, even when it gives rates: those are the old template's.
2. Write the new template on each line, and add one row for each account that has none: `charge_type` *On Net Total*, `rate` 0 and `set_by_item_tax_template` 1. Never read that mark back to recognise the form's rows: a saved row has it off. Look for a percentage row at rate 0. The rate stays 0: each line's own rate is used. Copy `included_in_print_rate` from the rows the form added. When there are none, leave it out, and the site's own default fills it.
3. Leave alone an order whose lines are taxed and that has no tax row at all: a person removed them, or the system that made the order owes no tax on it.
4. A rate typed on the old store's tax row would be charged at the new store too. Set it to 0, unless the row comes from the retailer's own tax template (`taxes_and_charges`).
5. Read the saved order. A line's account with a rate and no row is tax that nobody is charged.

### What the service sends and writes

- **Each press sends** the order's name and territory, the pressing user (an e-mail address) and the language. The consent the System Manager reads lists exactly these.
- **The service reads** the order by named fields (its district, warehouse, date, currency, price list and totals; never its customer, phone, e-mail or address), its lines, bundle parts and tax rows whole (a line's cost, margin, supplier and the sign-in name of whoever entered it with them), the territories up the tree and the store's warehouse, **and writes the order back**. With *Ship from: The nearest store with the stock* it also reads the whole district tree, the Serving stores' warehouses and their stock of the order's items (`/api/resource/Bin`, `actual_qty` less `reserved_qty`, less what the stores' tills hold: [A store's free stock](#a-stores-free-stock)), side by side, in parts so no address is too long; and, for a bundle, which parts are stock items (`Item`). A table is replaced whole on a write, so every line goes back as read with only its warehouse and its tax template changed. iVendNext never copies the header's warehouse down to the lines (it only clears the header when the lines differ), so the service writes both.
- **What moves besides the warehouses:** each line's stock figures, and its cost at the new warehouse (`valuation_rate`) and the profit worked out from it (`gross_profit`), as when someone changes the warehouse in Desk. On our bench's untaxed order the price, the amounts and every total stayed as they were; on a taxed order moved to a store with its own item tax and a price for that warehouse, the moved order matched, to the cent, an order made at that store (1.2.0). The service sets no price and no tax amount, but iVendNext's save works the order out again at the new warehouse: a store's item tax, or a price limited to a warehouse, can change the total, and the answer then says so (*Its total is now … (was …)*).
- **The service never overwrites** an edit saved meanwhile. The write carries the order's `modified` as read, and iVendNext refuses a stale one (`TimestampMismatchError`). The service reads the order once more without writing: *Already with its store* if a second press routed it meanwhile, otherwise it asks the agent to reload. It never retries the write, so a warehouse a person chose meanwhile stands.
- **The agent never sees** iVendNext's error text. The service branches on the error's type, never shows its message, and answers in its sentences.
- **A repeated press is harmless.** The routing is the same every time, so a second press, a retry or two copies of a hosted function find the order routed and write nothing. When two writes race on one order, the retailer's `modified` check settles them.

### What was proven where

- **Laptop:** `samples/s35_call_centre_orders/tests/` (126 tests: what arrives of an order and that it goes back whole, the store, the store above, a second press, no store, no territory, a submitted order, an edit in between, a group, disabled or other company's store, a bundle's parts, a changed total, a double press, an order iVendNext will not save, a refused key, a missing right, an order whose customer has an address, the new store's tax, what a till holds, many retailers, the function entry, the contract) and `tests/canaries.py` (98 mutations, each turns its test RED).
- **Our test bench** (2026-10-21, iVendNext POS app at beta's build): the manifest installed. The app's user had an iVendNext role with exactly the rights above. A Sales User's presses went through the button's call: the Maadi order went to Maadi's store, a Heliopolis order to Cairo's, and an order with a supplier-delivered line to Maadi's on every line (a second press: *Already with its store*). A product bundle's part moved to Maadi's warehouse with its line. A draft stored with a wrong total came back *Its total is now 250.46 (was 999.0)*: iVendNext's save works the order out again and the service says so. Every field of the order and its lines was compared before and after, and only the fields above moved; the totals were equal. A second press wrote nothing. A district with no store, and a group warehouse, were refused in words. A submitted order and a user without a Sales role were refused before the service was called. A stale write was refused by iVendNext, and the press after the edit kept it. Maadi's Stock User saw the Maadi order and not Cairo's, and saw an order whose Set Source Warehouse was empty too; the routed order's delivery note took Maadi's warehouse. The service answered an order that iVendNext would not save in its words. The feed recorded nothing. In a real browser, the agent pressed the button and the form reloaded with Cairo's store; the manager set a Serving store on Territory; the store user opened the filtered list. The uninstall left the site as found.
- **A demo site, from its App library** (2026-10-22, the hosted service at `call-centre-orders.ivendnext.app`): *Get a free key*, the install, the app's user with the rights above but Address (added in 1.1.1), *Connect again* (the service received the user's key), the button on, a Serving store set on a district in a browser. As a Sales User, *Send to store* sent a Sandton order to Sandton's store on both lines (1.5 s), a second press said *Already with its store*, and a Soweto order took the store of Gauteng, *"which Soweto is part of"*. The store's filtered list showed its order.
- **A version 16 demo site, from its App library** (2026-12-19, a fashion chain's demo box at release 26.12.0, the hosted service): the install with its one consent, the app's user made by the install, a Serving store on each district and **Ship from** on each region. As a Sales User, a Manhattan order whose store had neither line went to Jersey City, *"the nearest store with every line in stock (the store for Manhattan has not)"*, with the store on both lines; a second press said *Already with its store*; an order no store could fill stayed at New York with *"No store has every line in stock."* first; a Hudson County order went to its own store. Each pressed order equalled an order made at that store to the cent, its sales tax included ($268.00, tax $16.77, $284.77). The uninstall and the key's withdrawal left the site as found.
- **What arrives of an order** (1.4.0, 2026-12-23): on a pharmacy chain's demo box at release 26.12.0, a phone order for a customer with a tax ID, a phone, an e-mail and two addresses brought the service 146 to 159 filled fields when 1.3.1 opened it, and 161 or 162 in the answer to its save, those six among them. The same presses of 1.4.0 brought 13 fields of the order, its rows, and an answer to the save of 30 bytes. Twin orders pressed by each version came out equal in every field, an order of 23 lines among them. On our test bench, the same on 34 pairs of orders: a set, a line the supplier delivers, a discount, a delivery charge, 27 lines, two taxes, no tax.
- **Measured, not assumed:** with read on Sales Order and Territory alone iVendNext refused the write (*"does not have doctype access via role permission for document Customer"*); with read on Customer it passed. The pharmacy walk saw the same refusal for Address: iVendNext refused an order whose customer has an address (the order's address, or the customer's default one that the save fills in), so 1.1.1 gives the role read on Address. iVendNext saved a draft whose lines named a group warehouse, which is why the service checks the store first.
