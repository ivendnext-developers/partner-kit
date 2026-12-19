# Consignment payouts: the recipe

A resale or consignment store sells pieces that it does not own, and pays each consignor the share of what sold that their agreement sets. This recipe gives the retailer two records in iVendNext Desk, the **consignor** and the **payout**, and names the consignor on each item. The app works out a payout from the retailer's till sales and Desk invoices, and pays every sold line **once**. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants to move a store's consignment payouts from a spreadsheet to iVendNext without code inside the retailer's iVendNext.

**Reference implementation:** `samples/s61_consignment_payouts/`.

**When to use it.** Use it when the store takes pieces in from consignors (second-hand clothing, furniture, books, collectables, luxury resale), sells them at the till or in Desk, and pays each consignor their share once a month or when they ask. The sale itself is ordinary: the app reads what iVendNext booked.

**The four rules, here.** No code runs inside the retailer's iVendNext. One service, a function paid per call, answers three Desk buttons. It reads and writes through the record API as the app's user. It reads the retailer's sales and items and never prices anything: the money comes from the sale lines. It moves no money: the retailer decides how to pay the consignor, and records it on the payout.

**Who needs a licence** for *Consignment payouts*: the app itself needs none. Its people: a Desk user for finance, buyers and sales staff. Consignors and suppliers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the store sees

1. **At intake.** Store staff open **PP CSG Consignor**, **+ Add**: the consignor's name, phone, e-mail, **Consigned since** (today) and **Consignor's share** (50% unless changed). Then, on each item taken in, the **Consignor** field (under the item group), and **Consignor's share for this item** where this piece pays differently.
2. **At the till.** Nothing new: the piece is sold, returned or exchanged as any other.
3. **A payout.** The back office opens **PP CSG Payout**, **+ Add**: the consignor, the company and **Sales up to** (today). When saved, it is a draft numbered `CSG-P-00001`. Press **Work out the payout**: the lines appear, each sold line with its date, item, *Sold for*, share and *Consignor's part*, returns negative, and the summary.
4. **Paying.** **Print**, format *PP CSG Payout statement*, for the consignor. The back office pays them your way and fills **Paid with**, **Paid on** and the **Payment reference** (a draft is the Accounts User's to edit), and an Accounts Manager checks it and takes **Pay** under *Actions*. The payout reads **Paying** while the app checks it against what is owed now, then **Paid**, locked; or **Draft** again, with *Why it was not paid* saying what to do. (*Pay this payout* does the same in one press, on a draft or on a payout left *Paying*: if it still reads *Paying* after a reload a minute later, press it, or take **Back to draft**.) Choose **Pay**, never **PP CSG Paid**: anyone who holds the app's role, such as the Administrator, is offered it from *Draft*, and it skips the check.
5. **A mistake.** A draft that is not wanted: **Drop** (Accounts User). A paid payout that was never really paid: **Cancel** (Accounts Manager); its lines come onto the next payout.

![A consignor on a demo site: her share, the day her consignment began, and her payouts](../samples/s61_consignment_payouts/screenshots/02_consignor.png)

![A payout worked out on a demo site: two pieces at the consignor's share, and Pay under Actions](../samples/s61_consignment_payouts/screenshots/04_payout.png)

![The payout Paid: the manager under Marked paid by](../samples/s61_consignment_payouts/screenshots/07_paid.png)

![A payout sent back to Draft after a sale was canceled, with Why it was not paid](../samples/s61_consignment_payouts/screenshots/08_not_paid.png)

![The payout statement](../samples/s61_consignment_payouts/screenshots/05_statement.png)

## Consignors

The record type `PP CSG Consignor`, numbered `format:CSG-C-{#####}`, shown by its name in links, tracked:

| Field | What |
|---|---|
| `consignor_name` | the consignor, required |
| `phone`, `email` | how to reach them; never read by the service |
| `since` | **Consigned since**, today by default, required: the app never pays the consignor for a sale before this date, even of an item named to them later |
| `share` | **Consignor's share**, a percent of what a piece sold for after discounts and before tax; required, 50 by default |
| `terms` | **Terms**: *Share of the sale* (the default) or *Cost per unit sold* (1.2.0) |
| `supplier` | **Supplier**, a Link, required at *Cost per unit sold*: its buying Item Prices are the costs in the agreement, and its statement goes to the ERP's payable |
| `notes` | the agreement's terms, how they like to be paid |

Two fields on **Item**: `pp_csg_consignor` (a Link to the consignor, a standard filter of the Item list) and `pp_csg_share` (a percent; 0 means the consignor's share applies). **Sales User**, **Item Manager**, **Accounts User** and **Accounts Manager** keep consignors; a consignor's payouts show under the consignor (manifest `links`).

## Payouts

The record type `PP CSG Payout`, numbered `format:CSG-P-{#####}`, tracked: `consignor`, `consignor_name` (read only, fetched), `company`, `currency` (read only, the company's), `up_to` (**Sales up to**), the read-only `summary`, `lines`, `sales_total` and `payout_total` (**To pay**) the service writes, `worked_out_by`, the payment's `paid_with` (a Mode of Payment), `paid_on` and `payment_reference`, and `paid_by`, the manager whose press marked it paid. Since 1.2.0, it also has `supplier` and `terms` (read only, written by the work-out), and `tax_total` and `settled_to` (read only, written by *Pay* when the payout had every line owed). Its table `PP CSG Payout Line`, all read only: `posting_date`, `kind` (*Sale*, *Return*, *Taken back*, *Correction*), `item_code`, `item_name`, `qty`, `sale_amount`, `share`, `unit_cost` (**Cost per unit**, at *Cost per unit sold*), `payout`, `tax_amount` (**Tax**: the sale's tax on the line, never owed), and the sale it came from (`sale_type`, `sale`, `sale_row`, the sale line, and `sale_line`, the settlement's key).

**A sold line** is a line of a submitted till sale (POS Invoice) or of a submitted Desk invoice that is not the till day's combined invoice (Sales Invoice with `is_consolidated` 0: the combined invoice repeats the till's lines), in the payout's company, dated from the consignor's *Consigned since* to *Sales up to*, for an item whose consignor is the payout's. Its *Sold for* is `base_net_amount`; its part is that times the share, to the cent. **At *Cost per unit sold*** its part is the line's `stock_qty` times the supplier's buying Item Price for the item (`buying` ticked, its `supplier`, in the item's stock unit or none, in the company's currency) valid on the sale's date, the latest *Valid from* winning, to the cent; a return's units are negative. A return is priced on the day its units were sold (its `return_against` sale's date). A line with no such price stops the work-out, and the message names every item to price. For a consignor with a supplier, the app reads **the tax** on each line from the sale, for the sales with a line still owed: on v16 the invoice's *Item Wise Tax Detail* rows by line; on the customers' release each tax row's `item_wise_tax_detail` by item code (already in the company's currency), a code on two lines of one sale shared by their net amounts. The payout shows the tax, but never owes it. **A sale line is paid once:** a line on any payout that is not Cancelled never goes on another, and a consignor has one open payout (a draft, or one being paid) at a time. The app settles a canceled sale that the consignor was paid on once, by its balance: *Taken back* (negative) or, when someone canceled a payout that paid it after the take-back was paid, *Correction*. Only the consignor who was paid settles it.

**The workflow** `PP CSG Payout`. **PP CSG Pay**, *PP CSG Draft* to *PP CSG Paying*, allowed to Accounts Manager, offered once the payout is worked out and *Paid with* and *Paid on* are filled (`condition` and `condition_words`), with one task: the webhook `PP CSG Pay check` (event `workflow_transition`, v16). From *Paying*, `PP CSG Integration` alone (the app's role, which only the service has) moves it to *PP CSG Paid* (**PP CSG Paid**) or back to *Draft* (**PP CSG Not paid**); an Accounts Manager may take it **PP CSG Back to draft** (a webhook that never came). *Paying*'s `allow_edit` is the app's role: nobody types on a payout being checked. The app's role's own move from *Draft* to *Paid* is **PP CSG Paid**, for *Pay this payout*: never the person's action name, which a user holding both roles would land on (the step takes the last of one name). *Draft* to *PP CSG Cancelled* by **PP CSG Drop** (Accounts User); *Paid* to *Cancelled* by **PP CSG Cancel** (Accounts Manager). iVendNext refuses a move that a user's role has no transition for, by every route, and refuses a record made straight into a later step. So a person decides to pay, and only the service's check marks a payout paid.

**Why a webhook, and not the step itself.** A step's webhook is sent after the step is saved, so it can never refuse the step: the step lands on *Paying*, a state of its own, and the service moves it on. A step's `condition` reads only the payout's own fields: it cannot total the lines or see a sale cancelled since the work-out, which the service's check does.

**The lock** `PP CSG payout locked once paid` (`locked_in_state`, refuse, *Paid* and *Cancelled*) keeps every field the money rests on. It judges the step the record was saved in, so *Pay* (from a draft) and *Cancel* (which writes only the step) pass it.

## Steps

1. **Add the record types above** to your manifest (`doctypes`, the lines table with `"istable": 1`, every line field `read_only`), and the two Item fields (`custom_fields`).
2. **Add the workflow** (`workflows`): the person's step to a state of its own (*Paying*) with your webhook as its task (`webhooks`, event `workflow_transition`, your service's address in `allowed_urls`), and the moves on from it `allowed` your integration role, the role the install makes for your feed registration. Your webhook route checks the signature over the raw body with the webhook's secret (its name at the connect), reads the payout, and acts only on one still *Paying*; every write carries the payout's `modified`, so a second delivery or two at once move it once. A manifest's record types are never submittable, so the workflow, not a submit, makes a payout final.
3. **Add the lock** (`save_rules`) over every field the payout's money rests on. It is on from the install, and your *Pay* service refuses if someone switches it off (it reads the rule's `enabled` and `mode` from **Retail Save Rule**, so your role needs Read there).
4. **Add the buttons** (`desk_actions`, `send_fields` `name`, `conditions` on `workflow_state`: *Work out* on your Draft; *Pay this payout* on anything not Paid or Cancelled) and their services (`extension_subscriptions`, point `desk_action`). A third, *Work out a payout* on the consignor, has a service of its own (`owe`: a new button that named an existing service would clear that service's consent on update): it fills the consignor's draft payout, or makes one, works it out as *Work out* does, writes the owed figures on the consignor and answers with them and `refresh` (never `open_record`: a site refuses the whole answer when the presser may not read the record, and a shop's own *Role Permissions Manager* copy can replace the app's rights); *Pay* clears those figures. *Work out*: read the consignor's share and items, their sale lines through each sale type's table (`parent`), those sales' headers, and the lines that other payouts have. Write the lines that are owed. *Pay*: read all of that again, check the payout's lines against it (`consign.check_to_pay`), then write the step. Each write carries the payout's `modified` as read. Read the consignor's `terms` and `supplier` by name and, on a 417, read again without them: a retailer still on the earlier version has neither. Start the line reads at the window `consign.window_from` gives (each line's `modified`, which a submit rewrites, on or after the last complete paid payout's `settled_to`), and read in full the items whose `modified` is in the window (named to the consignor since). Find canceled sales with one read per sale type (`docstatus` 2, changed since the window began, or every one before the first complete payout) and settle them through the payout line's `sale` (indexed): a complete payout carried every take-back owed before its window. So the press for a busy supplier stays inside its time.
5. **Add the statement** (`print_formats`, Jinja, placing the letter head itself), the Connections (`links`) and a `documentation` property setter per record type.
6. **Check it before it reaches a retailer:** `python3 tools/check/check.py samples/s61_consignment_payouts`.

## What the retailer does

1. **Install the app.** It adds the consignor, the payout, the two Item fields, the workflow, the lock, the statement and the buttons, and makes the role `PP CSG Integration` and a separate user for the app, with that role alone.
2. The manifest lists the reads of **the app's role** (`role_rights`): POS Invoice, Sales Invoice, Item, Item Price and Retail Save Rule. The administrator gives none (POS build `2.1.0.691` or later).
3. **Read what the services send** (Retail Extension Subscription); the services and buttons, and the lock, are on from the install.
4. **Decide who does what:** intake (Sales User, Item Manager), payouts and how each was paid (Accounts User), the **Pay** step and a cancel (Accounts Manager: change the step's role in the Workflow Builder to give it to someone else, and the *Pay this payout* button's roles with it). Write on Item and on consignors is a money right here: an item's consignor and share, and a consignor's share and *Consigned since*, decide what a payout pays. A payout's consignor and company are set once.

## Limits

- **The share at the work-out** applies; *Pay* refuses if it changed since. An item moved to another consignor takes its unpaid lines with it.
- The app counts **a piece sold after *Consigned since*** for the consignor, even if the item named the consignor only later. It never counts a sale before *Consigned since*.
- **One consignor a press**, at most 500 lines a payout; the rest wait for the next. Once a payout that had every line owed is paid, the next press reads only lines submitted or changed from its *Sales up to* (or the day before it was paid, if earlier) on. A payout cut at 500 lines does not shorten the next read: a busy supplier is worked out weekly rather than monthly, so each payout fits.
- **A future-dated invoice:** the app does not read again an invoice that someone submitted before a paid payout's *Sales up to* but dated after it (a future date set on a Desk invoice). Date an invoice when you submit it.
- **Cost per unit sold** reads the supplier's buying Item Prices only. A price in another unit of the item, or in another currency, does not count, and two different prices from one *Valid from* stop the work-out until one is kept.
- **A return counts by its date** and by the item's consignor now (the app does not follow its link to the line it returns). After an item moves, the app charges its return to the new consignor, and it charges a return of a sale before *Consigned since* to the consignor. Settle either case manually.
- **Starting and reinstalling:** set *Consigned since* to the day after the last sale already paid; an uninstall removes the payouts, so a reinstall restores them with the consignors (`copy_records.py`) or resets *Consigned since*.
- **A paid payout is counted:** *Pay* writes its number of lines (`lines_paid`); a paid payout whose lines changed stops every later work-out and pay of the consignor.
- **The app books nothing.** It records the payment only. A purchase invoice or journal for the payout, or store credit issued as a gift card, is a version that you build.
- **A System Manager** can delete a paid payout or switch the lock off, and its lines may then be paid again. No other role may. The payout's history shows it.
- **Rounding is per line:** a sale returned piece by piece can leave a cent between what was paid and what was taken back.
- Desk shows the steps and buttons **with the app's prefix** (*PP CSG Pay*).
- **Uninstalling** removes the consignors and payouts; the install's export keeps a copy.
