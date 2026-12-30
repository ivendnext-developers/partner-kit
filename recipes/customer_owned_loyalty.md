# A retailer's loyalty program, with its rules outside

Many retailers run a loyalty program with their tiers, their cash back and their rules. This recipe puts such a program on iVendNext with **no code** inside the retailer's iVendNext. Your service keeps the rules, iVendNext keeps the records, and the till prices members by itself. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who would otherwise have built an app inside the customer's iVendNext.

**Reference implementation:** `samples/s22_customer_loyalty/`. It has:

- tiers as customer groups;
- cash back earned from the event feed, with a ledger that iVendNext keeps;
- returns and cancellations taken back exactly;
- tiers moved daily;
- a member key on the till;
- the cash back spent at the till as *Member cash* ([a partner wallet](wallet.md));
- a receipt checked before it books ([check by workflow](check_by_workflow.md)).

**When to use it.** Use it when the customer owns the rules and will keep changing them, staff must still see members and cash back on iVendNext's screens, reports and audit, and the till must price members offline. If the loyalty that iVendNext includes does the work, configure it instead (chapter 4).

**How the data travels, hop by hop:** [guide chapter 1c](../guide/01c_how_the_data_travels.md), example 1, follows this recipe's sample from the till to the chain's loyalty system and back (S22's opt-in adapter), with two chains in the same second.

**Who needs a licence** for *Cash-back loyalty*: the app itself needs none. Its people: cashiers need only their till; a Desk user for managers; members none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## If you would have built an app inside the retailer's iVendNext, do this instead

| Inside the retailer's iVendNext, the old way | Here |
|---|---|
| New record types for members, plans and a ledger | the same record types, declared in your **manifest** (data, no code); your service writes them through the API |
| Code that runs when a customer is created or a sale is booked | your **service**, reading the **event feed** (`customer.created`, `sale.booked`, `return.booked`, `sale.cancelled`) |
| A member discount worked out in the till's browser | **a tier is a customer group** with a **promotion** for that group (configuration); your service moves the customer between groups |
| Scheduled tasks inside the retailer's iVendNext (credit, upgrade, expiry) | your service's scheduler |
| A balance panel added to the till's screen | a **remote till key**: your service answers with a message |
| A check that blocks a back-office document at submit | **check by workflow**: a *Verified* step only your service can take |
| A rule checked when a record is saved (a format, a limit) | a **save rule** in your manifest (chapter 7) |
| A rule checked before the customer pays | a **check before payment** ([recipe](rule_guard.md)) |
| A unit's barcode recognized at the scan | a **scan source** over your record type ([recipe](unit_codes.md)) |
| A button on a Desk form that runs your logic | a **Desk action** ([recipe](desk_action.md)) |
| Workflows, notifications and numbering on the retailer's documents | **configuration** over the API, with an undo (sample S5's shape) |
| A patch or override of the product | never: request an extension point (chapter 9) |
| Paying with the cash back at the till | the **wallet extension point**: your service answers the till ([a partner wallet at the till](wallet.md)) |

## Steps

1. **Declare the records** in your manifest: settings, plans, members and the ledger, each with its permission rows written out (`recipes/manifest.md`). Give the ledger a **unique key** field and name each row by it (`"autoname": "field:source_key"`): the document and the event, such as `POS Invoice:<sale>:earn`. Declare the feed registration (the record types you follow) and the member key; both are on from the install.

2. Name **the app's role's rights** in the manifest. From POS version 2.1.0.667, the install makes the one integration user for the feed, `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it). S22's user is `pp_lyl@integration.example`. The user has one narrow role that **only this app uses** (*PP LYL Integration*), and never Workspace Manager. If another app's user also had the role, that user could take your *Verify* step. The install gives the role **read** on every record type that the feed follows (S22 follows Customer, POS Invoice and Purchase Receipt), so the retailer's administrator grants none. A right beyond those is a `role_rights` entry in the manifest, each for a reason. S22's are write on Customer (to enroll a customer into a tier), read on Delivery Note (goods that left without the till, step 6), and read on Purchase Order and Supplier (the receipt check reads what an order waits for and the supplier that a receipt names). The install makes the tiers' customer groups and plans and the program's default settings as `records`; what differs per retailer stays in `config.json`. The sample's `apply_config.py prepare` runs after the install and makes no user. It grants only what a receipt check needs, which the customer chooses. This needs **POS build `2.1.0.691`** or later (an earlier site skips `role_rights` and `records`, and gives the feed's user no read).

3. **Configure the tiers.** One customer group per tier; one promotion per tier, limited to that group by **excluding every other group**. Build the exclusions after every group exists, and rebuild them whenever a group is added, or a new group gets every discount (sample S5's rule). Set the plans and settings records.

4. **Check the till key** (the retailer's administrator): the install puts the member key on every store's till; a till whose profile has no theme (POS Studio → Apps) offers no key, so give it one (a site's move to release 27.1.0 gives each such profile the theme *Standard*).

5. **Read the feed.** Pull your events, act on the labels you need, mark the rest done. Write every ledger row **named by its key**: when iVendNext answers *409* (the name is taken), your service already handled the event: treat it as done. Your note of handled events is only a cache in front of that.

6. **Get the money right**, in one place: `Decimal`, rounded half-up to the currency's decimals. Earn on what the customer bought: the sale's total less any gift card sold on it, which earns when it is spent, and less the goods' share of a tender discount. Keep the sale's value without its gift cards on the earning row: the tiers count it, and each return is measured against it. A return takes back its share of what the sale earned, never more than is left; the return that completes the sale takes exactly what is left. While the earning is still *Pending*, reduce it; after it is *Credited*, write a negative row. A canceled sale takes back the rest.

   **An order earns when it is handed over.** The till books an order, each change of it, its hand-over and its cancellation each as a `POS Invoice` of its own, and the feed reports each one. A service that earns on every booked sale with money on it pays an order with a deposit twice. The document's `transaction_mode` says what it is:

   | `transaction_mode` | What it is | Earns |
   |---|---|---|
   | `Sale` | a sale, taken now or paid in full and handed over later | on its day, on its whole value, once money is paid on it |
   | `Order` | an order, or a change of one (`custom_pos_recall_reference` names the order that it replaces, when that document is an order) | nothing |
   | `Delivery` | a hand-over (`custom_deliver_against` names the order or the sale) | on its own value, whatever is paid at it; nothing if it hands over a sale paid in full |
   | `Quotation` | a quote | nothing |
   | `AR-SO` | a payment on an order, with no goods on it | nothing |

   Two more things to know:
   - **A return of an order's goods names the order**, never the hand-over that earned. Find the hand-overs through `custom_deliver_against`, and match each returned line to its own by `pos_invoice_item` (S22's `on_return`). A canceled order is a return too, in mode `Order`: it earned nothing, so nothing goes back.
   - **An order can be delivered without the till**, with a delivery note made in Desk or on a Handheld. No till document reports it, and the order's `status` does not either: iVendNext sets it to *Closed* only when nothing is owed at that moment, so an order whose balance is paid in Desk stays open. Read the delivery notes changed in the last days, once a day (S22's `earn_delivered`).

   **Which goods left without the till.** A hand-over at the till makes a delivery note too, and nothing on a note says who made it. So do not sort the notes. For each line of the Sales Order, take what its notes delivered, less what the till's hand-overs delivered: the rest left without the till. S22 has this rule in one function, `without_the_till` in `service/without_till.py`, with its own tests. Copy that file into any app that must know when an order's goods left, such as a production plan or a stock count. It takes care of the following:
   - A note's line names the Sales Order and its line (`against_sales_order`, `so_detail`), and a hand-over's line names the same `so_detail`. If a line of an older hand-over has none, compare that whole Sales Order by item.
   - Compare `stock_qty`, never `qty`: a box of six is 1 in `qty`.
   - A changed order keeps its Sales Order. Read every order that names it.
   - A return in Desk is a note with `is_return` 1, and `return_against` names the note that it returns.
   - Read by name in parts, measured as they are sent (`parts`): a site refuses a request line over 4,094 bytes.
   - Your app's role needs *Read* on Delivery Note: a `role_rights` entry.
   - A Sales Invoice with *Update Stock* ticked delivers with no note at all. Say so in your guide.

   **Ask for the fields you use, never for a customer or a sale whole.** A `GET` of one sale brings the customer's phone, e-mail and address, and a `PUT` of a customer is answered with the whole customer. Read through the list API with one name in the filter and the fields by name, a sale's lines as `items.<field>` (S22's `Shop.row` and `read_sale`), and save the customer's group with `ivendnext_mpos.api.v1.bulk_update` (S22's `Shop.save`): its answer holds only what was refused, with HTTP 200, so read `failed_docs`.

7. **Run the daily tasks:** credit what the return window has closed on; move each member to the tier the year's spend reaches, by moving their customer group. **Read the group back after you save it.** Where the retailer keeps *Customer Group* for its managers (a permission level on the field), iVendNext answers your save as done and keeps the old group. Then leave the tier as it is and say so on the member record (S22's `_move_group`). **Find a member by its *Customer* field, never by the record's name:** a rename in Desk moves only the field (S22's `member_of`).

   **Leave the store's walk-in customer out of every task, not only when customers join.** Each sale with no customer on it is that customer's, so as a member it reaches the top tier in days, and every anonymous shopper gets that tier's price. iVendNext knows who it is: the *Cash Customer* on each store's Warehouse (`custom_cash_customer`, with *Read* on Warehouse), which is the customer the till puts on such a sale. Where a store has none, the till refuses the sale; it never uses the customer that a POS Profile names, so do not go by that one. Read it before a customer joins, and let the settings name any other customer that stands for nobody. One can still have joined before the store named it, so your daily task does those customers first: while one is in a tier's customer group, it takes it out. It can put the old group back only if your service wrote it down when the customer joined (S22's `group_before` and `_walk_ins`); if not, use the first tier's group and tell the retailer to put the right one back. Compare names as iVendNext does, in any letter case.

   A balance report with **opening and closing figures** is one more daily task. Your service writes one balance row per member per day for the day that ended (S22's `PP LYL Balance`, named `balance:<customer>:<day>`):
   - the **opening** is that member's last row's closing;
   - the **closing** is what the member can spend now;
   - the **change** is the difference.

   A Report Builder report over the rows (S22's *PP LYL Member cash by day*), filtered by date, reads the opening of the first day and the closing of the last. S22's `loyalty.daily_balances`, two tests; a second run of the day writes nothing. **The limit:** the closing is taken when the job runs (the first pass after 02:00 UTC), so a move between midnight and the run counts in the day that ended. A day the job did not run has no row: the next row's opening still follows from the last closing.

8. **Answer the member key:** the plan, the balance (and what is pending), and how much more reaches the next tier. Verify iVendNext's signature over the raw body first (sample S18's `verify`).

## What iVendNext needs from you, and what it checks

- The manifest passes `tools/manifest/validate.py`; the retailer's administrator installs it from the install screen (`recipes/manifest.md` step 4).
- The integration user has one role; each right has a reason; `apply_config.py diff` shows every permission table against its state before.
- `apply_config.py remove` puts every permission row back first, then removes what it made.

## When your service is down, and when the till is offline

- **Down:** your events wait in the feed, undone, until you come back; nothing is lost. The member key reads *"⟨label⟩ could not finish"* and the sale goes on.
- **Offline till:** member prices still apply (they are promotions); a tier change made while a till is offline reaches it at its next start. The member key is not offered offline.

## Technical notes

### Limits

- Cash back and tier changes arrive **seconds after** the sale books, not inside it.
- Combined discounts follow the promotion rules; multiplying a member discount with other offers needs an extension point.
- Spending the cash back at the till is the wallet extension point ([a partner wallet at the till](wallet.md)); S22's *Member cash* has run only in its laptop tests.

### What was proven where

- **Laptop:** the sample's 70 tests and 47 canaries against an in-memory stand-in for iVendNext (money, replay after a crash, permissions, the receipt check, the member key, Member cash, many retailers).
- **Test bench** (2026-10-09, before Member cash was added): the sample on a site in the sandbox's shape, and a fuller customer build on a second site, each through our installer, the configuration over the API and the service on the real event feed. Proven there: enrollment and tiers by customer group (a walk-in pays no member discount; each tier only its rate), earnings of 2% in `Decimal`, partial returns taking their exact share (netted while pending, a negative row after the credit), the service killed between iVendNext's write and the service's note, and replayed (one row), every event delivered again (nothing changes), the member key on the till, and check by workflow.
