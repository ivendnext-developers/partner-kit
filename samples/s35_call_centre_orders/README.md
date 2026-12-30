# S35: Call-centre orders (`pp_cco`)

This sample is a Desk button that sends a phone order to the right store. A customer phones the call center, and the agent enters the order once, in Desk, and presses **Send to store**. The order then ships from the store that serves the customer's district, and appears on that store's list. The button's service changes the same record: it sets the warehouse of the draft Sales Order and of every line on it. Since 1.2.0 it can send the order to the nearest store that holds every line in stock instead. Since 1.5.0 the same press puts the district's delivery fee on the order, by one of Desk's own Shipping Rules, and since 1.6.0 the sales tax on that fee.

![The app's card in the App library: what it adds, where it sends, who uses it, and Install](screenshots/01_app_library_card.png)

**Industries:** Hospitality, Pharmacy

**When to use it:** you want a press in Desk to decide something about the record from data that iVendNext already has, and write the answer back onto it.

## Start from it

```bash
ivn new acme_district_orders --from s35
```

## What to change

What a partner usually changes:

- **The routing:** `route.py`, which walks the territory up the tree to the first **Serving store** and writes it on the order and every line; with **Ship from** set to *The nearest store with the stock*, `need_of`, `by_distance` and `choose` pick the store that holds every line.
- **The button:** `desk_actions` in `manifest.json` (its label and the roles that see it), on a draft Sales Order's form.
- **The delivery fee:** `fee_of`, `with_fee` and `fee_words` in `route.py`, and `save` in `service/app.py`, which puts a Shipping Rule on the order for one save and takes it off again.
- **The tax on the fee:** `dressed` in `route.py`, which gives each tax row of the goods a second one on the fee.
- **The fields:** **Serving store**, **Ship from**, **Delivery fee rule** and **Tax on the delivery fee** on Territory, in `custom_fields` in `manifest.json`.
- **The service's address:** every `host.docker.internal` in `manifest.json` is a test address; put your service's address there, and give the button 10 seconds (`timeout_seconds`): a press that sets a fee makes two saves.
- **The answers the agent reads:** the sentences in `route.py`.

More: the [recipe](../../recipes/call_centre_orders.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:** a **Serving store** (a warehouse of the orders' company, never a group) on each district of their Territory tree. A district left empty takes the store above it. To send an order to a store with the stock, they set **Ship from** to *The nearest store with the stock* once on each region directly under *All Territories*, which itself cannot be edited (a district can say *Its own store* to keep its orders at home). For a delivery fee, they make a Selling **Shipping Rule** for each fee, all on one **Shipping Account** that is used for nothing else and one **Cost Center**, and choose one in **Delivery fee rule** on each district or region; a district left empty takes the rule above it. One more rule, *Fixed* with a **Shipping Amount** of 0, is the no-fee rule that an agent chooses on an order the customer collects. If the fee is taxed, they choose *The same as the goods* in **Tax on the delivery fee** on each region directly under *All Territories*, and *No tax* on a state or district where a fee is not taxed; the amount in a rule is always before tax. Only a fee taxed at a rate of its own, whatever the goods are, needs a tax template ([the recipe](../../recipes/call_centre_orders.md#sales-tax-on-the-fee)). The customer also sets the serving store's **sales tax on the order**. An order made in iVendNext Desk does not take a store's tax rate by itself; the till takes each store's rate from its warehouse. So set the tax where both read it: in the **Taxes** table of the item groups (or of an item), one row for each store, with that store in **Warehouse** and its Item Tax Template. If all stores have one rate, one row with no warehouse is enough. The stores' templates may name different tax accounts. **Send to store** does not send a taxed order to a store with no row, and says so. A Tax Rule is not the way: it follows the customer's address, never the store.

**What reaches your service:** the order's own fields that the service uses, by name (`HEADER` in `service/app.py`), and its lines, its bundle parts and its tax rows whole, because a save replaces a table with the rows it is sent. So a line's cost, its margin and, where one is named, its supplier arrive once at a press, and iVendNext's answer about an item's tax names the item's cost, default supplier and stock there too. Each row carries the sign-in name of whoever entered it and last saved it. Of the district's Shipping Rule and the order's own, nine named fields arrive (`RULE` in `route.py`). The territories up the tree and the store's Warehouse arrive as whole records (a store's own phone, address and tax number, a territory's manager and targets). The customer's name, tax ID, phone, e-mail and addresses stay on the retailer's site; iVendNext's own words when it refuses a save may name the customer, and the service reads only the refusal's type. The service keeps none of it.

**The app's role needs:** nothing from the retailer's administrator. The install makes the role *PP CCO Integration* and a user for the app, and gives the role **read on Sales Order**, the record type the feed follows. The manifest's `role_rights` give the rest: write on Sales Order, and read on Territory, Customer (a sales order names its customer), Address (the order's save reads its customer's billing and shipping addresses again, so the app's user reads them too), Warehouse, Item (the order's save reads its items on a version 16 site, and **Ship from** checks whether a bundle's part is a stock item), Bin and POS Invoice (each store's stock and what its tills sold or hold for a customer, read only when **Ship from** asks for it) and Shipping Rule (a rule that is disabled, not for selling or another company's is never put on an order). Give the role to no one else: it reaches every sales order, customer and address (suppliers' and the company's too, as a Sales User reads them). **Needs POS build `2.1.0.691` or later:** on an earlier site, the install warns that `role_rights` is unknown and skips it. Then **Send to store** says that the app's role is missing a read right. Install the build, then press the button again ([What goes where](../../guide/07_manifests.md#what-goes-where)).

## Run it

```bash
ivn check
ivn try
```

## Versions

### 1.7.3

- **A line whose tax a person took off keeps none when the order moves.** An agent frees a customer who pays no tax by emptying **Item Tax Template** on the order's lines. Since 1.3.0 the press that moved the order to its store put the store's tax back on those lines; where prices hold the tax, the total stayed the same and the answer said only *Sent to store*. Now such a line goes to its store without tax, and the agent reads *There is no sales tax on ⟨item⟩, though it is set now*, as on an order already at its store since 1.7.0.
- **The answer names every such line.** It looked at the first line without tax alone, so an item that never carries tax hid the ones behind it. Where no line of the order has a tax, it also says to delete the tax rows: Desk's own invoice fills an empty template again and charges the tax while such a row is there.
- With one line of two taken off, the other takes the new store's tax. Where every template that the order had was taken off, a line that never had one stays untaxed too. A line never set takes the new store's tax otherwise, as before.
- The service alone: the manifest is unchanged. In a copy, take `route.py` and `service/app.py` again.

### 1.7.2

- **Goods sold at one store and sent from another are taken off the store they leave.** A till can sell goods here and send them from another store (a delivery plan that names the store). They stand on that store's shelf until its till hands them over. The app took them off the store that sold them, so **Send to store** could send an order to a store whose last unit was already another customer's, and pass over the one that still had it. On our test bench, 12 kinds of sale at two stores now read as counted by hand at both, before and after the hand-over. Orders placed at a till for another store were right already: their sales order holds the goods there.
- The till's own stock figure still takes them off the store that sold them, so the two differ until the goods are handed over.
- The service alone: the manifest is unchanged. In a copy, take `service/app.py` again.

### 1.7.1

- **An order with a best-seller in it is answered at a chain with a long history.** With *The nearest store with the stock*, a press looks for units that the tills sold and that are not booked yet. It looked through every sale ever rung, and among a million of them a best-seller's read could outlast the three seconds it has: the agent read that the service answered with an error, and the order stayed where it was. A sale not booked yet is now looked for in the last 14 days alone. Goods paid for and not collected count however old.
- A sale that is still not booked after 14 days, because its day was never closed or the close failed, no longer comes off the store's free stock, though the till still counts it. Close that day and the stock record is right again.
- The service alone: the manifest is unchanged. In a copy, take `service/app.py` again.

### 1.7.0

- **A tax set after the order was entered goes on at the next press.** Before, an order that was already at its store stayed without tax, and the button said again that the tax was not set. Now a press asks iVendNext for the items' tax once more and writes each line's template and the tax rows in one save, as Desk's form would for a line entered now, on the delivery fee too. The answer's title is *Sales tax added*; the new total comes first (none is given where the price includes the tax and the total did not move), then what to do for a customer who owes no tax. On our test bench every such order came out equal to one entered after the tax was set, to the cent, with prices before tax and with tax in them.
- **Only on an order whose lines never had a tax template.** iVendNext keeps a template that was never set apart from one that a person took off, and a save does not change that. Where one line has a tax, or a person took one off, nothing is written on an order already at its store: the agent reads *There is no sales tax on ⟨item⟩, though it is set now. If the customer owes tax, delete that line and add it again.* An order that somebody saved in Desk after the tax was set has templates and no tax row, so the agent reads *This order carries no sales tax* and adds its lines again. An order that charges a percentage of its own, or an amount typed on the tax's own account, is left as it is too; a charge typed on another account is named, since it may be that tax.
- If the items' tax cannot be read, the press ends and nothing is written: the button says that the service did not answer.
- The service alone: the manifest is unchanged. In a copy, take `route.py` and `service/app.py` again.

### 1.6.0

- **The delivery fee is taxed with no tax template.** A new field on Territory, **Tax on the delivery fee**, says *The same as the goods* or *No tax*; a district left empty takes the word of the territory above it, and with none the app adds no tax, as before. With *The same as the goods*, **Send to store** gives each tax row of the goods a second one, on the same account and worked out on the fee's row, in the write it already makes. iVendNext shares the fee between the lines by their value and takes each line's own rate, so an order of two rates taxes the fee at both. On our test bench 400.00 of goods at 5% with a fee of 25.00 came to 446.25, 1.25 of it the fee's tax. The invoices of two parts, made in Desk, came to 111.56 and 334.69, and a return gave its bill back.
- **A till sells offline as before.** The app makes, reads and changes no Sales Taxes and Charges Template. Until now that template was the only way to tax the fee: Desk hides it from the retailer, and a till whose POS Profile names one that taxes a fee cannot sell offline.
- **Never taxed twice.** Where the retailer's own template already taxes the fee, the app adds only a row for a store's account that has none; and none at all when the template's row has a rate of its own. *No tax* takes the tax rows worked out on the fee off it.
- The agent reads the tax beside the fee: *Delivery fee 25.00 plus 1.25 tax (Zone A).* A fee typed by hand gets no tax from the app, so where the district taxes the fee and has no rule that can be used, the agent is asked to choose a Shipping Rule on the order and press again. With two charges on the fee's account neither is taxed until one is deleted.
- **Not covered:** a fee taxed at one rate of its own whatever the goods are, and a tax on another tax (a row *On Previous Row Amount* of the goods). Both still need the template in the recipe.
- Manifest 0.7.0: one new field, no new right. In a copy, take `route.py`, `service/app.py` and the manifest again.

### 1.5.0

- **The district's delivery fee goes on the order with the press.** A new field on Territory, **Delivery fee rule**, names one of Desk's own Shipping Rules; a district left empty takes the rule above it. **Send to store** puts that rule on the order for one save, iVendNext works the fee out and adds it as a row under *Sales Taxes and Charges*, and a second save takes the rule off and leaves the row. **Why it comes off:** a rule left on an order is copied to each delivery note and invoice and charged there again in full. On our test bench an order delivered in two parts was billed 50.00 for a fee of 25.00 with the rule left on, and 25.00 with it taken off.
- **Pressed again, the fee is worked out again,** so a line added since, or another district, is right after the next press. A press that sets a fee now saves the order twice.
- **Never put on an order:** a rule that is disabled, not for selling, another company's, deleted, or refused by the site for that order. The order is sent without the fee, and the agent reads why. A no-fee rule that the agent chose stays, and no press adds a fee; any other rule the agent chose keeps its fee for one press.
- The app adds no tax to the fee: the retailer's own tax template does, and both of its shapes are in the recipe.
- Manifest 0.6.0: one new field and **one new right, read on Shipping Rule**, so an update asks the retailer's administrator to agree again. A retailer with no Delivery fee rule on any territory gets every order and every answer as before: 34 pairs of orders came out equal in 15,366 values. In a copy, take `route.py`, `service/app.py` and the manifest again, and give the function 30 seconds (`timeout` in `app.json`): it finishes the second save after the site has stopped waiting.

### 1.4.0

- **The customer's name, tax ID, phone, e-mail and addresses stay on the retailer's site.** Since 1.0.0 the service received the whole order twice at each press: when it opened the order, and in the answer to its save. It kept none of it. It now asks for the order's fields by name, reads the lines, the bundle parts and the tax rows from their own record types, saves with `bulk_update`, whose answer holds no record, and reads by name what its reply needs. A line's cost, margin and supplier still arrive, once: a save replaces a table with the rows it is sent, so the service must have every row whole.
- No order, tax or total changes: each order comes out equal, field by field, from both versions. Two answers differ. If the order was saved and its new total cannot be read, the agent is told to check it. If a rule of the retailer's own refuses an order after it was saved, the save now stands on release 26.12.0 (`bulk_update` does not undo it there; from release 27.1.0 nothing of it is kept), and on both the agent reads where the order ships from. No new right; the service changed, so it reaches every retailer when it is deployed. In a copy, take `service/app.py` again.
- The app has a new name: it was *Call-centre orders by district*. Its id, its address and its fields stay (manifest 0.5.0).

### 1.3.1

- **A draft that an earlier version left without its tax is now mended on a real site.** 1.3.0 looked for the mark `set_by_item_tax_template` on the order's tax rows. Desk's form sets it, and the saved row has it off, so the draft was only named to the agent. The app now knows the form's row by what it is: a percentage row at rate 0. The service alone changed.
- For a customer who pays no tax, use a tax category or remove every tax row. If one row at rate 0 is left on the order, the store's missing tax is added again, and the agent is told.

### 1.3.0

- **An order takes its new store's sales tax.** iVendNext charges an order's tax account only when the order has a row for it, and its save never adds a row: Desk's form does that, as each line is entered. So an order moved to a store whose tax goes to another account lost its tax (since 1.0.0), and an order entered at a warehouse with no tax of its own never got any. With the tax in the price the total stayed the same, so nobody was told. The service now asks iVendNext for each item's tax at the new store (`get_item_details`, the read Desk's form makes) and writes the store, the lines' templates and the missing tax rows in one write. iVendNext works out every amount. On our test bench each order whose tax comes from its items matched, to the cent, an order made at that store.
- **When the tax cannot be told, the order is not sent,** and the message says what to do: a store with no tax row for an item that is taxed where the order was entered. An item with no tax row at either place is sent, and the agent is told when the store's tills charge tax on it (a tax set on the store's Warehouse alone, which Desk never reads). An order whose tax rows a person removed is sent without tax, and the agent is told so. A rate typed on the old store's tax row goes to 0 when the order's lines were taxed on that account; any other typed rate stays, and the agent is told.
- **If you set a Tax Rule for each store's area, as 1.1.2 said, remove those rules when you add the item groups' tax rows,** or both taxes are charged.
- **A draft that an earlier version left without its tax gets it at the next press** (*Sales tax added*) when it has the first store's tax row. A draft with no tax row is left as it is, and the agent is told to delete its lines and add them again. A submitted order is never changed: cancel and amend it, then press **Send to store** on the draft.
- **A store's free stock is the figure its till uses** (`held_by_tills` in `service/app.py`, for you to copy). Since 1.2.0 the app counted a till return as extra stock for good once it was booked, counted goods that a customer had paid for and not collected as free, and took a till order off twice, or three times when it was changed or handed over. So an order could go to a store without the goods, or pass one that had them.
- *Serving store* no longer makes a User Permission on a warehouse hide the districts of other stores (`ignore_user_permissions`, manifest 0.4.0; it needs the update).
- An order for the top of the territory tree, which cannot have a store, asks for the customer's district.
- No new right and no new service. Everything but the *Serving store* change reaches a retailer when the service is deployed, updated or not. In a copy, take `route.py`, `service/app.py` and the manifest again.

### 1.2.0

- Manifest 0.3.0. **Ship from** on Territory: blank takes the territory above (none above: *Its own store*). *The nearest store with the stock*: **Send to store** keeps the territory's Serving store when it holds every line, else sends the order to the nearest Serving store in the district tree that does. Near is the tree: the stores under the order's territory, then under its parent, out to the whole tree; at each step the store named higher up comes first (a region's own store before a neighbouring district's), then by the territory's name. Stock is the store's stock less what submitted orders reserve and what its tills sold that the day's close has not booked (the engine's own figure for a till); a line counts its quantity in the stock unit, a bundle its parts, and a supplier-delivered line or part or a service nothing. If no store holds every line, the order stays at its own store and the agent is told.
- The app's role also reads Bin, POS Invoice and Item (`role_rights`). A moved line's stock figures are now the new store's (the old ones were kept before). On a version 16 site the order's save reads its items too, so before this version **Send to store** answered that a read right was missing there: the update brings it. The service, the feed and the button are unchanged, so an update keeps the service switched on. A retailer that never sets **Ship from** gets the earlier answers and nothing reads its stock.
- The order's save works its prices and tax out again at the new store; on our test bench the moved order matched, to the cent, an order made at that store.

### 1.1.2

- *The customer sets* names the sales tax on the order (a Tax Rule for each store's area, by the order's shipping state, city or ZIP code; 1.3.0 says otherwise): a phone order made in Desk had none, so the total that the agent read to the caller left the tax out. Words only; the service and the manifest are unchanged.

### 1.1.1

- Manifest 0.2.1. The app's role also reads Address. When the order is saved, it reads its customer's addresses: the addresses on the order, or the customer's default ones. So before, the site refused an order whose customer has an address (*may not read or change this order*). **Send to store** now sends it.
- When the site refuses a right that the app's role does not have, **Send to store** says so and asks for the app's update (App library, **Update**), not a new key. For a refused key, the message stays the same (*Connect again*).

### 1.1.0

- The role's rights move into the manifest (`role_rights`), and the install gives the feed's user its read on Sales Order, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.1

- The button asks for no confirmation.

### 1.0.0

- First version in the kit: a Desk button that routes a phone order to its district's store.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
