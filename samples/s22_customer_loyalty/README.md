# S22: Cash-back loyalty (`pp_lyl`)

This sample is for a retailer who runs a loyalty program and sets its tiers, cash back and rules. Your service keeps the rules, outside iVendNext. iVendNext keeps the members, tiers and cash back. Staff see them on iVendNext's screens, and the till shows a member's status on a **Member** key. The sample also carries *Member cash*, for spending the cash back at the till, which has not yet been run on a till (below).

**What is in it:** members, cash back, a till key, a wallet.

**Industries:** Hospitality, Liquor and wine

**When to use it:** the customer owns the rules (you write them in your service), but staff should see the members, tiers and cash back on iVendNext's screens, and the till should show a member's status.

## Start from it

```bash
ivn new acme_loyalty --from s22
```

## What to change

What a partner usually changes:

- **The tiers and rules:** the `records` in `manifest.json`: a customer group and a plan per tier (rank, spend, discount, cash back) and the program's default settings (the return window, and the days of spend that count). The sample has Bronze, Silver from 1,000 and Gold from 2,500. The currency, the walk-in customers and Member cash's payment method differ per retailer, so they stay in `config.json`. The manifest sets *Decimal places* to 2. For a currency with 0 or 3 decimals, set `currency_precision` in `config.json`, which `apply_config.py` writes over the record.
- **What earns:** `earn_base` and `goods_value` in `service/money.py`.
- **The member key's answer:** `service/app.py`.
- **Member cash:** `service/wallet.py` and `wallet_mode_of_payment` in `config.json`, which must be the exact name of the payment method.
- **A loyalty system the chain already runs:** `service/outside.py`, off until you set its address.
- **The records:** the record types and the Member key in `manifest.json`.

More: the [recipe](../../recipes/customer_owned_loyalty.md).

**Who needs a licence:** cashiers need only their till; a Desk user for managers; members none.

**The customer sets:** the tiers and thresholds. `config.json` leaves out a check on goods receipts (`receipt_workflow`, [the recipe](../../recipes/check_by_workflow.md)). So nothing changes when a receiving clerk submits a receipt, until the customer adds the check.

**The app's role needs:** nothing from the retailer's administrator. The install makes the role *PP LYL Integration* and the app's one user, `pp_lyl@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it). It gives the role read rights on every record type that the feed follows: Customer, POS Invoice and Purchase Receipt. The manifest's `role_rights` give the rest: write on Customer, read on Delivery Note (an order's goods that the back office or a Handheld delivers earn too), read on Warehouse (each store's own walk-in customer), and read on Purchase Order and Supplier (the receipt check reads the supplier that a receipt names). The app needs POS build `2.1.0.691` or later. On an earlier site, the install warns that `role_rights` and `records` are unknown and skips them. The feed's user then has no read right, and the events wait: the service's log names the record type that the site refused to let it read (`ivn logs`). Run `python3 apply_config.py prepare` after the install. It only checks that the role exists and, when `config.json` has a receipt check, grants the rights that check needs; it makes no user ([What goes where](../../guide/07_manifests.md#what-goes-where)).

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Choose a member, press Member; the till shows their tier and cash back.
- We have not yet run Member cash on a till. Its set-up is on screens, with the payments team.
- Close the till day when you are done.

## What a till order earns

An order earns once, when its goods are handed over, on the value handed over, whatever the customer paid and when. A sale paid in full earns on its day, and handing its goods over later adds nothing. Goods that the back office or a Handheld delivers with a delivery note earn on that note, once a day, on the note's own value and day, whatever is still owed. The rule and its reasons are in [the recipe, step 6](../../recipes/customer_owned_loyalty.md#steps). To copy the rule, take everything from `on_sale` to `on_cancel` in `service/loyalty.py`, `service/without_till.py`, `part_value` in `service/money.py`, and the daily call to `earn_delivered` in `service/worker.py`. They belong together, because a return names the order and never the hand-over that earned.

**Only need to know which goods left without the till?** Copy `service/without_till.py` alone, with its tests (`tests/test_without_till.py`). `without_the_till` is the whole rule in one function: for each line of a Sales Order, what its delivery notes delivered less what the till's hand-overs delivered. It takes rows and returns rows, and knows nothing of loyalty. Your app's role needs *Read* on Delivery Note.

A waiting order shows no pending cash back on the **Member** key until its goods are handed over, whatever deposit the member left.

**Limits:**

- Goods delivered with a delivery note earn when the daily job next runs, so up to a day later, never within seconds as at the till.
- An order that the back office delivers with a Sales Invoice that has *Update Stock* ticked has no delivery note, so the app cannot tell when its goods left. It earns only if iVendNext closes the order later, when the till takes its balance.
- Goods that the till handed over and the back office takes back with a return in Desk keep their cash back. Take them back at the till.
- A layaway's later payments are till documents of their own. If a member pays one of them with Member cash, the goods still earn.
- A return that the till makes without its sale (**Return items without the sale**) names no sale, so it takes back no cash back and no spend.

## Renamed, merged, or kept in its group

- **A customer renamed in Desk stays a member.** The member record keeps its first name, and iVendNext moves only its *Customer* field. So find a member by that field (`member_of` in `service/loyalty.py`), never by the record's name. The manifest sets the member record type's `autoname` property to `prompt`, because a record type named by a field writes its name back into that field at each save: the first save of a renamed member would point it at the old name, and iVendNext refuses every save after that. A new customer who takes the old name joins under a record name of its own.
- **Two members can be merged.** A member record is unique for its customer, so iVendNext refuses the merge while both have one. A System Manager deletes the member record of the customer that goes, then merges. The ledger rows follow the customer, so the balance and the spend add up.
- **A retailer may keep *Customer Group* for its managers**, with a permission level on the field. iVendNext then answers the app's save as done and keeps the old group. The service reads the group back: the member stays on its plan, and its record says so in *Customer group not set by the app*, until a later night moves it. A customer that iVendNext refuses to save gets the same tick: save it in Desk to see why. To let the app move groups, the retailer gives the app's role *Read* and *Write* at that level.

## A store's walk-in customer

Every sale with no customer on it goes to the store's walk-in customer: the *Cash Customer* on the store's Warehouse. The till uses no other: where a store has none, it refuses a sale with no customer on it. The service reads that field and nothing else of a Warehouse, so no store's own walk-in customer joins a plan, and nobody has to name it. In the settings, name only another customer that stands for nobody (*Other walk-in customers*).

One can still have joined: before 1.7.0, or for at most a day, because the customer was made before the store named it. The next daily job takes it off the plans: its member record reads *Inactive*, and it leaves the tier's customer group.

- **A member that joined under 1.6.0 or later** gets back the group that it had before. The member record keeps it in *Customer group before joining*.
- **An older member**, or one whose old group was renamed or deleted since, goes to the first tier's group (Bronze). The service does not know the right group, so a person puts it back in Desk, and it stays. Until then, the service's log says each night how many wait for that (`walk_ins`).

Until the job runs, the till uses the group that the customer has. If the wrong price shows today, put the group back in Desk at once.

While a customer is a store's own or on the list, the job takes it out of any tier's group each night. To keep one customer in a tier for good, leave them off the list and set their member record to *Inactive*. While a customer is a walk-in customer, the daily job credits none of the cash back that it earned before. If a real customer was named by mistake, take the name off the list and set the member to *Active* again (a System Manager can).

## What leaves the retailer's iVendNext

The service asks for the fields that its rules use, never for a whole record: of a customer, the customer group; of a sale, its amounts, dates, lines, how it was paid (only where Member cash is taken) and the customer's name in iVendNext; of a delivery note, the same. A customer's phone, e-mail, address and tax number, and an item's cost, never reach it. It saves a customer's new group with a call that answers nothing of the customer (`Shop.save`). One exception, in the check on goods receipts that `config.json` leaves out: iVendNext answers the *Verify* step with the whole receipt, its supplier and costs in it.

## Versions

### 1.8.0

- **A new install rounds cash back to cents.** iVendNext keeps an empty number as 0, and 0 is also right for a currency with no cents. So an install where nobody typed *Decimal places* rounded to whole units, and a sale of 20.00 at 2% earned nothing (since 1.0.0). The manifest now sets it to 2, and the field says what 0 does. An update changes no figure that a retailer has saved: if yours says 0 and your currency has cents, set 2.
- **A renamed member goes on earning.** After a rename in Desk, the member's sales earned nothing and the **Member** key said *Not a member yet* (since 1.0.0). A new customer who took the old name earned for the renamed one. A renamed member who was due to move stopped the night's moves of every member after it. Sales that failed for this reason earn when the event feed tries them again, less what was returned since. A newcomer with a renamed member's old name joins once the site is updated; what they bought before that does not earn.
- **The total of the *Cash back* report is right after a return.** A return of pending cash back lowers its *Earn* row and has a *Netted* row of its own. The report added both, so it took the return off twice. It now leaves out the *Netted* rows; the ledger's list still shows them.
- **A plan is never said to be changed when the customer's group did not change.** See *Renamed, merged, or kept in its group*. The member record has a new field, *Customer group not set by the app*, which shows only when it is ticked.
- **Two members can be merged,** once a System Manager deletes the member record of the one that goes. Until now nobody but the Administrator could.
- Manifest 0.5.7. The app's own user gets no new right.

### 1.7.0

- **A customer's phone, e-mail and address stay in the retailer's iVendNext.** The service read each sale whole, and each customer whole, and iVendNext answered each change of a customer's group with the whole customer (since 1.0.0). It used a few fields of them and kept none of the rest. It now asks for those fields by name, and saves with a call that answers nothing of the customer. No figure changes.
- **A store's own walk-in customer stays out of the plans, named in the settings or not.** The service reads each store's *Cash Customer* on its Warehouse. Until now one that nobody wrote in the settings climbed to Gold on the store's own sales, and every anonymous shopper there got Gold's promotion. One that has joined, or that was made before its store named it, leaves the plans the next night.
- **The app's role reads Warehouse.** That is a new right, so the retailer agrees to it at the update. On a site that has not been updated the service goes by the settings' list, as before. Manifest 0.5.5.
- The nightly look for orders that a change replaced is held to their days. Release 26.12.0 keeps no index on that field, so on a chain with millions of sales the read could take too long and the night's job would stop.
- `service/money.py` reads a gift card's tax from the sale's own tax table alone, where release 26.12.0 and later keep it.

### 1.6.0

- **A walk-in customer named too late no longer climbs the tiers.** The list of walk-in customers was read when a customer joined and at each sale, never by the daily job. So a store's walk-in customer that joined in the minute before it was named stayed a member, reached Gold on the store's own earlier sales, and every anonymous sale there got Gold's promotion. Its group, put back by hand, was Gold again the next night (since 1.0.0). Now the daily job takes such a member off the plans, before it moves anyone else, and out of the tier's group.
- The list takes a name in any letter case and spacing, as iVendNext does.
- The member record has a new field, *Customer group before joining*. On a site that has not been updated it stays empty, and a person puts the group back.
- A System Manager can set a member's status, *Active* or *Inactive*, on the record.
- The app is now called *Cash-back loyalty*, in Desk's menu too. Its id, prefix, records and addresses stay. Manifest 0.5.4. The app's own user gets no new right.

### 1.5.0

- **An order's goods delivered without the till earn too.** Until 1.4.0 an order that the back office or a Handheld delivered with a delivery note earned only once iVendNext had closed it. An order with a deposit, delivered in Desk and its balance paid in Desk, never closes, so the customer earned nothing. Of an order that the till handed over in part, the part that the back office delivered earned nothing. The year's spend that sets the tier was short by the same goods. Now each delivery note earns once, on its own value and day, whatever is still owed.
- If a delivery note is canceled, its cash back goes too. Goods returned in Desk take back their share. If the return is canceled, the cash back stands again.
- The daily job reads the notes before it credits cash back and moves members, so new spend counts in the same night's moves. A daily job that fails no longer stops the ones after it. A customer that the site refuses to save (a link to a deleted record, say) still earns, and no longer stops the customers after them.
- An order that an earlier version earned on earns nothing more. The first daily job after the update reads the notes changed in the last eight days, and adds what those orders missed. It also takes back the share of goods returned in Desk in those days.
- **The app's role reads Delivery Note.** That is a new right, so the retailer agrees to it at the update. On a site that has not been updated the service does what 1.4.0 did, and its log says so.
- `service/without_till.py` is new: which goods of a till's order left without the till, in one function with its own tests, for any app to copy.
- The ledger's column *Sale it belongs to* is now *Sale or delivery note*. Manifest 0.5.3.

### 1.4.0

- **An order earns once, at its hand-over.** From 1.0.0 to 1.3.2 an order with a deposit earned when it was placed, and again when the balance was paid at the hand-over. The year's spend counted it twice too, so a member could reach a tier too early. A changed order earned on the old quantity and then on the new one. The return of an order that was handed over took back only one of the two. An ordinary sale was right.
- An order that an earlier version earned on gives that back when its goods are handed over, or when it is canceled, so it counts once. If that cash back was already credited, the member's balance goes down by it at the hand-over, and comes back when the return window of the hand-over ends.
- The service does not take back cash back that an earlier version gave twice on orders already handed over. To find it, look for an *Earn* row that names an order, for goods whose hand-over has a row of its own, or for an order that was changed and then canceled. If a *Cancel* row names the same order, it is right. If the goods were returned, the extra is what is left on either of the two rows.
- The install works on a site set up in any language. The plans' customer groups named their parent group in English, and a site set up in French has no *All Customer Groups*, so the install stopped. They now name no parent, and iVendFramework puts them under the site's own top group. Manifest 0.5.2.
- The app asks for no new right.

### 1.3.2

- Desk shows plain names (Customer loyalty plan, Customer loyalty member, Cash back) through the manifest's `translations` block, so a search for *loyalty* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.5.1.

### 1.3.1

- A sale with a total and nothing paid on it earns no cash back. Such a sale is an order placed for another store, and it takes no payment at the till. The sale record that takes the payment earns the cash back. No change to a sale paid in any tender, a gift card included.

### 1.3.0

- The tiers' customer groups and plans, the program's default settings, and the role's rights beyond the feed's reads move into the manifest (`records`, `role_rights`), so the install makes them. `apply_config.py` keeps only what differs for each retailer: each tier's promotion, the receipt check and the switches. The install gives the feed's user its reads, so the retailer's administrator has nothing to grant. Needs POS build `2.1.0.691` or later.

### 1.2.1

- `receipt_workflow` leaves `config.json`. So nothing changes when a receiving clerk submits a receipt until the customer adds the check, and until then the app's user has only a read right on receipts.

### 1.2.0

- We host it on a schedule as a function, paid per call, instead of an always-on container.
- An optional link to a loyalty system that the chain already runs. The Member key shows that system's points and offer, and the app posts each sale's earning to it.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 1.1.0

- First version in the kit: loyalty whose logic runs in your service and whose records are kept in iVendNext.
- A member earns cash back on what they bought, so a gift card earns once.
- It serves many retailers. The app keeps each retailer's daily balance rows under the app's name, and tries a daily background task once a day.
