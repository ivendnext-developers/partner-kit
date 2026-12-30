# Call-centre orders

This recipe sends each phone order to the store that serves the customer's district. A retailer with a call center takes orders by phone and ships each one from that store. The agent should enter the order once, without having to know that store. The recipe uses the retailer's district tree and one button. The manager sets a **Serving store** on each district of the **Territory** tree. The agent presses **Send to store** on the draft order. Your service writes that store's warehouse on the order and on every line, and the store then sees the order in its list. The same press can put the district's delivery fee on the order. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants to route orders by district without code inside the retailer's iVendNext.

**Reference implementation:** `samples/s35_call_centre_orders/`.

**When to use it.** Use it when the routing table belongs to iVendNext (district → store) and the routing is the same every time. iVendNext cannot do the routing alone. A manifest cannot fetch into the order's warehouse field, a save rule writes only numbers, and iVendNext never copies the header's warehouse down to the lines. So a service writes the warehouse, and a person asks for it with a Desk action. For a check that only refuses a wrong warehouse at submit, use a document check ([recipe](document_check.md)) instead; it never routes.

**The four rules, here.** No code runs inside the retailer's iVendNext. One address is called, your service, and only when someone presses the button. The service changes only the warehouses on a draft order, with the tax rows the new store and the delivery fee need and the district's Shipping Rule for one save: it sets no price, no tax amount and no fee, never touches a submitted order, and never writes over an edit someone saved after it read the order. iVendNext's save works out the order's prices and tax again at the new warehouse, and the service tells the agent.

**Who needs a licence** for *Call-centre orders*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the agent and the store see

1. The agent enters the order as today. Its **Territory** comes from the customer and can be changed for this order (a gift, a second address). If the lines have no warehouse yet, the agent picks any store in *Set Source Warehouse*: the order cannot be saved without one, and the press replaces it. The agent saves it.

   ![A draft order on a demo site, entered at New York (SoHo) with Send to store at the top; the red dots say New York has neither line](../samples/s35_call_centre_orders/screenshots/05_send_to_store.png)
2. The agent presses **Send to store**.
3. The service answers *Sent to store* with the sentence *This order and its 2 lines now ship from Maadi Store, the store for Maadi.* The form reloads with the store in *Set Source Warehouse* and on every line. For a district with no store set, the answer says which territory's store it took: *"…the store for Cairo, which Heliopolis is part of."*

   ![Sent to store on a demo site: This order and its 2 lines now ship from Jersey City, the nearest store with every line in stock (the store for Manhattan has not)](../samples/s35_call_centre_orders/screenshots/06_sent_to_store.png)
4. The agent submits the order. The store's staff find it in their Sales Order list, filtered on their *Set Source Warehouse*. Its delivery note ships from their warehouse.

Pressed again, the button says *Already with its store* and changes nothing. With a delivery fee set for the district, it works the fee out again.

**With *Ship from: The nearest store with the stock*** (sample version 1.2.0), the press keeps the district's store when it holds every line. Otherwise the answer reads *"This order and its 2 lines now ship from Zamalek Store, the nearest store with every line in stock (the store for Maadi has not)."* When no store holds every line, the order goes to its own store with *"No store has every line in stock."* before the store's name, as a warning, and a press after it says so again. When the district's store cannot ship (a group, disabled or another company's), the answer says *"(the store for Maadi cannot ship it)"*.

**With a *Delivery fee rule*** (sample version 1.5.0), the answer starts with the fee and the new total, while the customer is still on the phone: *"Delivery fee 25.00 (Zone A). Its total is now 235.00 (was 220.00). This order and its 2 lines now ship from …"* With *Tax on the delivery fee* (1.6.0) it reads *"Delivery fee 25.00 plus 1.25 tax (Zone A)."* When the district changes, or a line does, the next press says *"Delivery fee is now 0.00 (was 25.00)."* When no fee could be added, the title is *Check the delivery fee* and the first sentence says what to do: *"The delivery fee was not added: the rule Zone A is disabled. Add the fee yourself, and tell your manager."*

![Sent to store on a demo site: Delivery fee 25.00 (Delivery, Zone A), its total is now 433.24 (was 411.64), and the order ships from Columbus](../samples/s35_call_centre_orders/screenshots/10_sent_with_the_fee.png)

## Steps

1. **Add the Serving store to Territory** (a link to Warehouse, shown in the Territory list and as a filter):

   ```json
   "custom_fields": [
     {"dt": "Territory", "fieldname": "pp_cco_store", "fieldtype": "Link", "options": "Warehouse", "label": "Serving store",
      "insert_after": "parent_territory", "in_list_view": 1, "in_standard_filter": 1,
      "description": "The store whose warehouse ships call-centre orders for customers in this territory. Leave it empty to use the store of the territory above."}]
   ```

   For the delivery fee, add a second link the same way: `pp_cco_fee`, to *Shipping Rule*, labelled *Delivery fee rule*, and *read* on Shipping Rule in `role_rights`. For its sales tax, add a Select, `pp_cco_fee_tax`, labelled *Tax on the delivery fee*, with an empty choice, *The same as the goods* and *No tax*.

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
   - if the order already ships from that store, answer *Already with its store* and write nothing, unless its district has a delivery fee, which is worked out again;
   - ask iVendNext for each item's tax at the new store (`POST /api/method/ivendnext_mpos.api.v1.get_item_details` with the store in `set_warehouse`: the answer's `item_tax_template` and `item_tax_rate`), and refuse in words when a taxed item has none there (see [An order's tax when its store changes](#an-orders-tax-when-its-store-changes));
   - otherwise write `{"set_warehouse": store, "items": [every line as read, its warehouse and tax template changed], "taxes": [every row as read, and one for each tax account with none], "modified": <as read>}` with `POST /api/method/ivendnext_mpos.api.v1.bulk_update` (every line, a supplier-delivered one too: iVendNext clears the header when the lines differ; and a bundle's parts, `packed_items`, whose warehouse iVendNext fills only when it is empty), read the totals, the lines' tax and the tax rows again by name, compare the totals with the totals as read, then answer `{"refresh": true, "message": …}`, saying the new total if it moved;
   - a stale write (`TimestampMismatchError` in the answer): read once more, answer *Already* if routed, else ask the agent to reload; never retry the write; any other refusal with words for a person: *iVendNext would not save this order*, never the retailer's text;
   - for the delivery fee, put the district's Shipping Rule on that same write, then take it off with a second one (see [A delivery fee by district](#a-delivery-fee-by-district)).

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
   | Shipping Rule | Read | whether a rule may go on this order: not disabled, for selling, this company's (1.5.0) |

   The role reaches every sales order (read and write) and every customer, address, territory and warehouse (read; suppliers' and the company's addresses too, as a Sales User reads them): it belongs to the app's user alone.
3. **The feed** *PP CCO Routing feed* is on from the install. The site itself connects a hosted service after the install or an update, and hands it the user's key (**Connect again** on the app only if the site could not reach the app, or a key was lost or changed).
4. **Read what the service is sent** in **Retail Extension Subscription** (*Send to store service*). The service and the button (*Send to store*) are on from the install.
5. **Set a Serving store on the districts** (a Sales Master Manager): a store warehouse of the same company, never a group. A governorate's store serves its districts that have none.

   ![The Territory list on a demo site, with its Serving store column: Manhattan's store is New York (SoHo), Hudson County's is Jersey City, Travis County's is Austin](../samples/s35_call_centre_orders/screenshots/04_serving_store.png)
6. **To ship from the store with the stock** (1.2.0), set **Ship from** to *The nearest store with the stock* on each region directly under *All Territories* (the root reads *This is a root territory and cannot be edited*). A territory left empty takes the one above; a district that must keep its own orders says *Its own store*.

   ![The region Northeast on a demo site, with Ship from set to The nearest store with the stock](../samples/s35_call_centre_orders/screenshots/07_ship_from.png)
7. **To charge a delivery fee by district** (1.5.0), an Accounts Manager or a Sales Master Manager makes a **Shipping Rule** for each fee: *Shipping Rule Type* Selling, *Calculate Based On* Fixed, or Net Total with bands for free delivery from an amount. All of them name one *Shipping Account* that is used for nothing else, and one *Cost Center*. One more, *Fixed* at 0, is the no-fee rule: an agent chooses it on an order that the customer collects, or to waive the fee, and a district delivered free names it. Then choose a rule in **Delivery fee rule** on each district, or on a region for the districts under it.

   ![The region Ohio on a demo site, with Delivery, Zone A chosen as its Delivery fee rule](../samples/s35_call_centre_orders/screenshots/09_delivery_fee_rule.png)
8. **If delivery is taxed** (1.6.0), choose *The same as the goods* in **Tax on the delivery fee** on each region directly under *All Territories*. Choose *No tax* on a state or district where it is not. A territory left empty takes the one above it. The amount in a Shipping Rule is before tax, also where the goods' prices include it.
9. **Each store saves its list once**: the Sales Order list filtered on its *Set Source Warehouse*.

   ![The Sales Order list filtered on Jersey City's Set Source Warehouse, on a demo site: the two orders sent there](../samples/s35_call_centre_orders/screenshots/08_store_list.png)

   With a User Permission on its warehouse, a store's staff see the orders sent to their store and not those sent to another. Every store sees an order whose Set Source Warehouse is empty (none set, or lines on different warehouses).

## Limits

- **The territory is the customer's.** For an order to another district, change its territory before the press.
- **The stock is read at the press** (1.2.0): what is on the store's shelf less what submitted orders reserve, what its tills sold in the last 14 days that the day's close has not yet booked, and what customers paid for and have not collected. The draft holds nothing until it is submitted, and an order is never split between stores. *Near* is the district tree, not the road distance: at each step out, a region's own store comes before a neighbouring district's, then by the territory's name.
- **A web or marketplace order** that a connector brings in is submitted with the warehouse the connector's settings name, so this button never sees it.
- **The order must be saved first:** iVendNext reads the saved order, never the form's copy.
- **Only drafts.** To send a submitted order elsewhere, cancel and amend it.
- **No notice to the store.** The store's filtered list is its inbox.
- **One order at a time:** the button is on the form only.
- **Removing the app** also removes the Serving stores, the fee rules and the tax choices with their fields (the uninstall's export keeps a copy). The Shipping Rules are the retailer's and stay.
- **The fee is the district's** (1.5.0), whichever store ships the order. The fee's row does not move by itself when a line changes: press again. An order nobody pressed, a submitted order and an order made at the till never get a fee; at the till the delivery plan carries it.
- **A delivery note made over the API, as Handheld makes it,** carries the whole fee and its whole tax: iVendNext shares a fixed charge only on a save by Desk's form. An invoice made from it in Desk is shared.
- **Two delivery notes put on one invoice** (*Get Items From*) keep one note's share of the fee: iVendNext does that with any fixed charge. Invoice the order, or each note on its own.
- **A percentage off the whole order** on *Grand Total* comes off the fee too; on *Net Total* it does not. A credit note gives back its share of the fee, unless the fee's row is deleted from it, after the tax rows that point to it.

## Technical notes

### A store's free stock

If your app decides by what a store has to sell, copy `held_by_tills` from `service/app.py` (sample version 1.7.2 or later). It is the engine's own rule for what a till may still sell, in the record API's list reads, with one difference: the store of goods that are sent from another store (in the table). Your list read must take `or_filters`. The list of stores stands in the address twice: past some 600 bytes of store names, encoded, pass `None` and keep the stores you want from the answer, as S35 does (`near`). Free stock is the store's Bin row, `actual_qty` less `reserved_qty` (what submitted orders hold), less what the function returns. **At a chain with very many sales,** look for the sales not booked yet from a recent day only, as S35, S73 and S74 do (`till_rows` in their `service/app.py`: the last 14 days): among a million sales a best-seller's read could outlast a button's few seconds without it. A till counts such a sale however old, so a day left open for longer reads as free here.

| At the till | Is it still on the shelf? | Counted by |
|---|---|---|
| A sale, not yet booked by the day's close | in the Bin, but gone | `held_by_tills` |
| A sale, booked | gone from the Bin | nothing more |
| A return, not yet booked | back, but not in the Bin | `held_by_tills`, as a minus |
| A return, booked | back in the Bin | nothing more. Its `consolidated_invoice` stays empty for good: the credit note's name is in `custom_consolidated_credit_note` |
| Goods paid for now and collected later | on the shelf, but the customer's | `held_by_tills`, until they are collected or brought back. The sale is booked at once and no order reserves them |
| Goods paid for here and sent from another store | on the other store's shelf, but the customer's | `held_by_tills`, at the store they leave: `target_warehouse` on the line, and on a set's parts. Only that store's till can hand them over. The line's `warehouse` is the store that sold them, and the till's own figure takes them off there |
| An order waiting to be collected | on the shelf, but promised | the Bin's `reserved_qty`: the till makes a sales order for it, at the store that hands it over |
| An order handed over | gone from the Bin | nothing more, though the order and its hand-over are both submitted till documents |
| A set | its parts, as the set's own line was sold | `held_by_tills`. A part's row does not say how its set was sold, so match `parent_detail_docname` to the line |

### Read and save an order without receiving its customer

An order opened by its name (`GET /api/resource/Sales Order/<name>`) brings the customer's name, tax ID, phone, e-mail and addresses, and iVendNext answers a `PUT` with all of it again. A service that only moves an order needs none of that. Do these four together (`order` and `write` in the sample; version 1.4.0):

1. **Read the header by named fields**, from the list: `GET /api/resource/Sales Order` with `fields`, `filters` on `name`. Read it first: `modified` then belongs to the state before the lines, and a save someone makes between the two reads refuses yours. An empty list means that the order is gone, or hidden from your app's user.
2. **Read each table whole, from its own record type:** *Sales Order Item*, *Packed Item* and *Sales Taxes and Charges*, with `parent` *Sales Order*, `fields` `["*"]`, `filters` on `parent`, `parenttype` and `parentfield`, `order_by` `idx asc` and `limit_page_length` 0. ⚠ A save replaces a table with the rows it is sent. A list read stops at 20 rows unless told, so an order of 21 lines would lose one; and a field left out of a row is saved empty. Leave out the fields that come back as `null`, as a record read does. A line's cost, margin, supplier and the sign-in name of whoever entered it arrive with its row: say so to the retailer.
3. **Save with `POST /api/method/ivendnext_mpos.api.v1.bulk_update`**, `docs` the JSON text of a list of one: your fields, `modified`, `doctype` and `docname`. The answer holds `failed_docs` alone. ⚠ It is 200 for a refusal too: `failed_docs` then holds the reason (`exc`, whose last line names it: `TimestampMismatchError`, `PermissionError`) and the rows you sent. `_server_messages` holds words for a person when the order itself is at fault; with none there, or for `QueryDeadlockError` and `QueryTimeoutError` (another save held the order), nothing is wrong with the order. ⚠ On release 26.12.0 a refusal that comes after the order was written leaves the write in place (from release 27.1.0 nothing of it is kept), so read `modified` and the warehouses again before you say that nothing changed.
4. **Read again, by name, what your reply is worked out from:** the totals, `taxes_and_charges`, each line's `item_tax_template` and `item_tax_rate`, and the tax rows. Without this read, an order whose tax is not complete is answered *Sent to store*. If this read fails, the order is saved all the same: say so, and ask for the total and tax to be checked.

### An order's tax when its store changes

An order keeps its sales tax in two places. Each line has an Item Tax Template and that template's rates by tax account (`item_tax_rate`). The order has one row in `taxes` for each account. When the order is saved, iVendNext works out each row's amount from the lines, and moves the lines to the templates of the order's warehouse. **It never adds a row**, so an account with no row is not charged, and no error says so. Desk's form adds the row as a line is entered.

So an app that changes an order's warehouse, or its items, over the API does what the form does (`tax_at` and `tax_rows` in the sample):

1. Ask `get_item_details` for each item at the new warehouse. An answer with no `item_tax_template` means that iVendNext found no tax there, even when it gives rates: those are the old template's. That answer leaves out a template set on the store itself. From release 27.1.0 `item_tax` has it, for up to 500 items a call and with none of the item's costs ([one figure at a time](../contracts/pages/one_figure.md#an-items-tax)).
2. Write the new template on each line, and add one row for each account that has none: `charge_type` *On Net Total*, `rate` 0 and `set_by_item_tax_template` 1. Never read that mark back to recognise the form's rows: a saved row has it off. Look for a percentage row at rate 0. The rate stays 0: each line's own rate is used. Copy `included_in_print_rate` from the rows the form added. When there are none, leave it out, and the site's own default fills it.
3. Leave out a line whose `item_tax_template` is empty (`""`) and not `null`: a person took its tax off, and no save fills it again. Send it to the new store as it is, and name every such line to the agent (`freed` and `left_off`, version 1.7.3).
4. Leave alone an order whose lines are taxed and that has no tax row at all: a person removed them, or the system that made the order owes no tax on it.
5. A rate typed on the old store's tax row would be charged at the new store too. Set it to 0, unless the row comes from the retailer's own tax template (`taxes_and_charges`).
6. Read the saved order. A line's account with a rate and no row is tax that nobody is charged.

**When the tax is set after the order was entered** (`never_taxed` and `set_since`, version 1.7.0), the order stays without it, however often somebody saves it: a save gives a line its template, but not the tax row (unless the site has ticked *Automatically add taxes from Taxes and Charges Template* in **Accounts Settings**). Ask for each item's tax again and write both, under two conditions. Every line's `item_tax_template` must be `null`. A person who takes a template off leaves it empty (`""`), and that is their decision, not a gap. And the order must carry no such tax already, as a percentage row or as an amount typed on the same account. Otherwise change nothing, and tell the agent to delete the line and add it again. One save in Desk after the tax is set ends this: the lines then have their templates, and nobody can tell that order from one whose tax rows a person took off, so the agent adds its lines again.

### A delivery fee by district

iVendNext already works a delivery fee out: a save of an order that names a **Shipping Rule** adds the rule's charge row (`charge_type` *Actual*, on the rule's account and cost center), or corrects the amount of the last such row. So your service names the rule and never an amount (`fee_of`, `with_fee` and `save` in the sample; version 1.5.0):

1. **Look at the rule already on the order.** One with a fixed amount of 0 is the agent's own *no fee* (the customer collects, or the fee is waived): leave it, and add none. Any other rule that the agent chose keeps its fee at this press and comes off like yours; the next press sets the district's.
2. **Read the rule by named fields first,** and leave it out when it is disabled, not *Selling*, or another company's. ⚠ iVendNext checks none of these on the save: a disabled rule still charges, and another company's rule lands on the first save and then stops every later one.
3. **Put the rule on the write you make anyway** (`shipping_rule`), so the fee's bands see the order at its new store.
4. **Read the order again, whatever the first write was answered,** and, if it still names the rule you put on it, take that off with a second write of two fields, `shipping_rule` empty and the `modified` just read. The row and its amount stay. ⚠ A rule left on an order is copied to each delivery note and invoice made from it and charged there again in full. The row alone is shared between them, by the goods on each, when they are saved in Desk.
5. **When the site refuses the write with words** (HTTP 417: the rule is for another country, or goes by weight in mixed units), write once more without the rule and say that the fee was not added. A deadlock or a time-out is not a refusal.
6. **When the first write is not answered in time,** look at the order until the save is on it, then take the rule off. The site stops waiting before you finish, so give a hosted function more time than the button: 30 seconds.
7. **A rule fills only the row on its own account and cost center.** With rules on two accounts, an order whose district changes carries two fees.

### Sales tax on the fee

iVendNext works an item's sales tax out on the line, and the fee is not a line, so *On Net Total* adds no tax on it. A tax row *On Previous Row Amount* does, when *Reference Row #* names the fee's row. iVendNext shares a fixed charge between the lines by their net amounts, and such a row takes each line's own rate on its share. So where the district says *The same as the goods* (**Tax on the delivery fee**, 1.6.0), your service gives each *On Net Total* row of the goods a second row on the fee (`dressed` in the sample), and the retailer makes no tax template:

1. **Write the fee's row yourself, at 0,** when the order has none: *Actual*, on the rule's account and cost center. The save that brings the rule fills it. The tax rows need its number, so they can then go in the same write.
2. **Copy each *On Net Total* row that charges a line:** the same account, *On Previous Row Amount*, `row_id` the fee's row, `included_in_print_rate` 0. Its rate is the lines' rate if they all have the same one, else the goods' row's own (0 where Desk's form added it, for the lines' own rates). The rate moves no tax there, but iVendNext spreads a percentage off the *Grand Total* by it: with 0 and prices that include tax, 10% off came to 203.76 where 203.62 is right.
3. **Know your own rows by their name** (the sample names each after the fee's row and the goods' row: *Zone A: Sales Tax*), so that the next press corrects them, and takes them off when the district is corrected to one that is not taxed. When the order moves to another store, set the old store's rate to 0 on the fee's row too, also when you do nothing else about the fee.
4. **Leave a row that the retailer's own template put on the fee.** With a rate of its own it is the fee's tax: add none.
5. **A row that names another by its number follows it** when you take one out. Put the fee's row before any other fixed charge: when a person deletes a row, Desk renumbers the rest, leaves *Reference Row #* as it was, and refuses the save if a row then names itself.
6. **Tax only a fee you know.** With two fixed charges on the fee's account, or a fee typed by hand where no rule can be used, add no tax and tell the agent what to do.

| Goods | The tax on a fee of 25.00 |
|---|---|
| 400.00 at 5% | 1.25 |
| 100.00 at 5% and 300.00 at 12% | 2.56: 5% of 6.25 and 12% of 18.75 |
| 200.00 at 5% and 200.00 zero-rated | 0.63 |
| all zero-rated, or a customer who pays no tax | none |

Those figures are with prices before tax. Two limits are iVendNext's own, both only where prices include tax and the goods have more than one rate. A percentage off the *Grand Total* comes out slightly high (385.06 for 384.79 on our test bench); one off the *Net Total* is right to the cent. And part invoices share the fee by what the customer pays for each line, while the order taxes it by the net amounts: 1,000.00 at 0% and 1,000.00 at 20%, invoiced apart, carry 2.50 of tax on a fee of 25.00 where the order shows 2.27. Each invoice's tax is right for the share that it carries.

**A fee taxed at one rate of its own, whatever the goods are,** still needs the retailer's tax template, and **Tax on the delivery fee** then stays empty. The retailer taxes the fee in their **Sales Taxes and Charges Template**, the one marked *Default* for the company (one for each company: copy the rows of an earlier default into it). Every new quotation, order and invoice made in Desk starts with its rows. iVendNext keeps that record out of Desk's search and off the order's form. An existing one opens at `/desk/Form/Sales Taxes and Charges Template/⟨its name⟩`; a new one is made over the API (`POST /api/resource/Sales Taxes and Charges Template`, as an Accounts Manager), so expect to make it for your customer. ⚠ A till whose POS Profile names a template with these rows cannot sell offline: make a template of its own for phone orders. After the stores' tax rows, it holds a row for the fee (*Actual*, amount 0, on the Shipping Rules' own account and cost center), which the rule then fills, and a tax row after that: *On Previous Row Amount*, *Reference Row #* the fee's row. Untick *Is this Tax included in Basic Rate?* on both. That tax row names a tax account that no goods use, with the rate: at 8%, a fee of 25.00 carries 2.00 whatever the goods are, measured on our test bench on the order, on the invoices of its two parts and on a return.

A template made for an earlier version, with a row at rate 0 on the fee for each store's own tax account, goes on working. With *The same as the goods*, the app adds only the row of a store that the template lacks.

### What the service sends and writes

- **Each press sends** the order's name and territory, the pressing user (an e-mail address) and the language. The consent the System Manager reads lists exactly these.
- **The service reads** the order by named fields (its district, warehouse, date, currency, price list, Shipping Rule and totals; never its customer, phone, e-mail or address), its lines, bundle parts and tax rows whole (a line's cost, margin, supplier and the sign-in name of whoever entered it with them), the territories up the tree, the store's warehouse and, where a Delivery fee rule is set, that Shipping Rule and the order's own by named fields, **and writes the order back**. With *Ship from: The nearest store with the stock* it also reads the whole district tree, the Serving stores' warehouses and their stock of the order's items (`/api/resource/Bin`, `actual_qty` less `reserved_qty`, less what the stores' tills hold: [A store's free stock](#a-stores-free-stock)), side by side, in parts so no address is too long; and, for a bundle, which parts are stock items (`Item`). A table is replaced whole on a write, so every line goes back as read with only its warehouse and its tax template changed. iVendNext never copies the header's warehouse down to the lines (it only clears the header when the lines differ), so the service writes both.
- **What moves besides the warehouses:** each line's stock figures, and its cost at the new warehouse (`valuation_rate`) and the profit worked out from it (`gross_profit`), as when someone changes the warehouse in Desk. On our bench's untaxed order the price, the amounts and every total stayed as they were; on a taxed order moved to a store with its own item tax and a price for that warehouse, the moved order matched, to the cent, an order made at that store (1.2.0). The service sets no price and no tax amount, but iVendNext's save works the order out again at the new warehouse: a store's item tax, or a price limited to a warehouse, can change the total, and the answer then says so (*Its total is now … (was …)*).
- **The service never overwrites** an edit saved meanwhile. The write carries the order's `modified` as read, and iVendNext refuses a stale one (`TimestampMismatchError`). The service reads the order once more without writing: *Already with its store* if a second press routed it meanwhile, otherwise it asks the agent to reload. It never retries the write, so a warehouse a person chose meanwhile stands.
- **The agent never sees** iVendNext's error text. The service branches on the error's type, never shows its message, and answers in its sentences.
- **A repeated press is harmless.** The routing is the same every time, so a second press, a retry or two copies of a hosted function find the order routed and write nothing but the same fee. When two writes race on one order, the retailer's `modified` check settles them.

### What was proven where

- **Laptop:** `samples/s35_call_centre_orders/tests/` (194 tests: a tax set since the order was entered, the delivery fee and its tax, what arrives of an order and that it goes back whole, the store, the store above, a second press, no store, no territory, a submitted order, an edit in between, a group, disabled or other company's store, a bundle's parts, a changed total, a double press, an order iVendNext will not save, a refused key, a missing right, an order whose customer has an address, the new store's tax, what a till holds, many retailers, the function entry, the contract) and `tests/canaries.py` (182 mutations, each turns its test RED).
- **Our test bench** (2026-10-21, iVendNext POS app at beta's build): the manifest installed. The app's user had an iVendNext role with exactly the rights above. A Sales User's presses went through the button's call: the Maadi order went to Maadi's store, a Heliopolis order to Cairo's, and an order with a supplier-delivered line to Maadi's on every line (a second press: *Already with its store*). A product bundle's part moved to Maadi's warehouse with its line. A draft stored with a wrong total came back *Its total is now 250.46 (was 999.0)*: iVendNext's save works the order out again and the service says so. Every field of the order and its lines was compared before and after, and only the fields above moved; the totals were equal. A second press wrote nothing. A district with no store, and a group warehouse, were refused in words. A submitted order and a user without a Sales role were refused before the service was called. A stale write was refused by iVendNext, and the press after the edit kept it. Maadi's Stock User saw the Maadi order and not Cairo's, and saw an order whose Set Source Warehouse was empty too; the routed order's delivery note took Maadi's warehouse. The service answered an order that iVendNext would not save in its words. The feed recorded nothing. In a real browser, the agent pressed the button and the form reloaded with Cairo's store; the manager set a Serving store on Territory; the store user opened the filtered list. The uninstall left the site as found.
- **A demo site, from its App library** (2026-10-22, the hosted service at `call-centre-orders.ivendnext.app`): *Get a free key*, the install, the app's user with the rights above but Address (added in 1.1.1), *Connect again* (the service received the user's key), the button on, a Serving store set on a district in a browser. As a Sales User, *Send to store* sent a Sandton order to Sandton's store on both lines (1.5 s), a second press said *Already with its store*, and a Soweto order took the store of Gauteng, *"which Soweto is part of"*. The store's filtered list showed its order.
- **A version 16 demo site, from its App library** (2026-12-19, a fashion chain's demo box at release 26.12.0, the hosted service): the install with its one consent, the app's user made by the install, a Serving store on each district and **Ship from** on each region. As a Sales User, a Manhattan order whose store had neither line went to Jersey City, *"the nearest store with every line in stock (the store for Manhattan has not)"*, with the store on both lines; a second press said *Already with its store*; an order no store could fill stayed at New York with *"No store has every line in stock."* first; a Hudson County order went to its own store. Each pressed order equalled an order made at that store to the cent, its sales tax included ($268.00, tax $16.77, $284.77). The uninstall and the key's withdrawal left the site as found.
- **What arrives of an order** (1.4.0, 2026-12-23): on a pharmacy chain's demo box at release 26.12.0, a phone order for a customer with a tax ID, a phone, an e-mail and two addresses brought the service 146 to 159 filled fields when 1.3.1 opened it, and 161 or 162 in the answer to its save, those six among them. The same presses of 1.4.0 brought 13 fields of the order, its rows, and an answer to the save of 30 bytes. Twin orders pressed by each version came out equal in every field, an order of 23 lines among them. On our test bench, the same on 34 pairs of orders: a set, a line the supplier delivers, a discount, a delivery charge, 27 lines, two taxes, no tax.
- **The delivery fee** (1.5.0, 2026-12-24, on our test bench): every case above pressed by 1.4.0 and by 1.5.0 on a site not yet updated came out equal, 34 orders and 15,366 values. Then, updated, with the agent's own button: a fixed fee, a band either side of its limit, a press made twice, a line and a district changed, a fee typed by hand, the no-fee rule, a disabled, a deleted and a refused rule, a district with none, both shapes of tax, and an order delivered and invoiced in two parts from Desk (25.00 in the ledger). A press of 20 lines four levels down the tree took 0.6 seconds. With the order held by another save for 6.5 seconds, past the button's own wait, the fee was on it once and the rule was off.
- **The tax on the delivery fee** (1.6.0, 2026-12-24, on our test bench): every case above pressed by 1.5.0 and by 1.6.0 on a site not yet updated came out equal, 34 orders and 15,360 values, every sentence too. Then, updated, with the agent's own button: the tax on top of the price and in it, two rates on one account and on two, a zero-rated line, a customer who pays no tax, a percentage off, a district and a store corrected, a retailer's own tax template of either shape, a rule that the site refuses. In Desk: the invoices of two parts and their returns, *Update Items*, and an order amended and pressed again. The ledger held 25.00 for the fee each time. A till's own answer on whether it can sell offline was the same before and after, and *no* with a template that taxes a fee on its POS Profile.
- **A tax set since the order was entered** (1.7.0, 2026-12-29, on our test bench): every case above pressed by 1.6.0 and by 1.7.0 came out equal, every sentence too. Then an order of 233.33 entered while no tax was set, and the tax set after it, on the item group and on the item, one rate and two, with prices before tax and with tax in them, a line discount, a set and a delivery fee: 1.6.0 left each at no tax, and 1.7.0 made each equal to an order entered after the tax, to the cent (245.00, or 222.22 and 11.11 of tax in 233.33). An order with a tax on one line, one saved by hand since, one whose templates a person took off and an exempt customer's stayed as they were.
- **A tax template that a person took off** (1.7.3, 2026-12-30, on our test bench): 21 orders and 5 with a delivery fee, each figure worked out by hand first, moved from a store at 10% to one at 5% by 1.7.2 and by 1.7.3. An order of 233.33 with every template taken off came out at 245.00 from 1.7.2 and at 233.33 from 1.7.3; with the first of two lines taken off, 245.00 and 235.00. Ordinary orders, orders with no template ever set, and orders whose tax rows were deleted came out equal from both. ⚠ **Desk's own invoice fills an empty template again.** Made from an order with its templates taken off and its tax row left at 0, it charged the tax: 256.66 for an order of 233.33 that no app had touched (the same on a site at release 26.12.0), and 245.00 for one of 235.00 with one line of two taken off. With the tax rows deleted it was 233.33. So where every line is free, tell the user to delete the tax rows too; where one line is, its template is emptied again on the draft invoice, and it came to 235.00.
- **The delivery fee on a version 16 demo site, from its App library** (2026-12-24, a hardware chain's demo box at release 26.12.0, the hosted service): updated from the listed version with one consent. A phone order of 378.00 sent from Atlanta to Columbus took Columbus's tax and its district's fee, 433.24, and 435.24 with the fee taxed; each press took 2.9 to 4.0 seconds. An order of 843.48 delivered and invoiced in two parts in Desk came to 210.87 and 632.61. The same order with the rule left on it billed the fee twice.
- **Measured, not assumed:** with read on Sales Order and Territory alone iVendNext refused the write (*"does not have doctype access via role permission for document Customer"*); with read on Customer it passed. The pharmacy walk saw the same refusal for Address: iVendNext refused an order whose customer has an address (the order's address, or the customer's default one that the save fills in), so 1.1.1 gives the role read on Address. iVendNext saved a draft whose lines named a group warehouse, which is why the service checks the store first.
