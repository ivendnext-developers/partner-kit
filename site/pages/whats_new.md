# What is new for developers

This page has one entry for each iVendNext POS release train, newest first. Each entry is named by the build the train ended on, and says what you can now do, or what you now see differently, in an app you build. An entry for a build that changes nothing you call, check or install says so. The contract pages in this kit are copies taken at the newest build listed here. The [roadmap](roadmap.md) says what we build next.

A build number names the POS app's version: *Build 2.1.0.726* is version 2.1.0.726. An app that needs a feature names the build it first appeared in.

Customers get builds in releases. Release 26.12.0 (17 December) carries builds up to 2.1.0.767; builds 2.1.0.769 and later, and every *v16* line in their entries below, come with release 27.1.0 (21 January). A site on 26.12.0 shows its till app as *V3.0.0.791*, a number of the release line that does not compare with these builds: go by the release. Builds from 3.0.0.813 on are newer than 2.1.0.810, and they come with release 27.1.0 too. A site on 26.12.0 does not have them, although its own number also starts with 3.0.0.

## Build 3.0.0.835 · 30 December

- ⚠ **Look at your check service if it holds the call to a strict copy of the contract.** Each line of a sale, a return and an exchange now carries `list_minor`, the item's own list price for one unit. A service that refuses a key it does not know refuses every one of these calls from release 27.1.0 (21 January) on, and the till goes by your down answer. Ignore a key that you do not know, or take the new contracts ([the check page](../../contracts/pages/partner_check.md)). The kit's samples read each call by its names, so they need no change.
- **`list_minor` says what `discount_minor` cannot:** a price that the cashier typed below the list has `discount_minor` 0, and `rate_minor` below `list_minor`. A rule on refunds of discounted goods can now see it ([refund rules](../../recipes/refund_rules.md)).
- **A coupon is asked about as it is typed, also with no customer on the sale.** Your check is then sent the store's walk-in customer. Your *refuse* keeps the coupon off the sale and the cashier reads your reason, so where your rule needs a name, say *Add the customer first* ([coupon rules](../../recipes/coupon_rules.md)).
- **Your page has its key on the tills from the install,** on the counter and the tablet, and the key goes when the app is removed. On release 26.12.0, and for an app that was installed there, the retailer still ticks it in *POS Studio*, under *Apps*: keep the step in your guide, with its release ([a partner page](../../recipes/partner_page.md)).
- **When a site moves to 27.1.0, an app that already names what it needs about people is sent that and no more,** with nothing for the administrator to do. If your service reads both and your version names one, publish a version that names both before 21 January. An app that names neither `send_cashier` nor `send_customer_contact` is sent what it was ([chapter 7](../../guide/07_manifests.md)).
- **A till key may ask for more:** `send_amounts` for the lines' prices, the totals and the coupon codes, and `opens_without_items` for a press with nothing on the sale ([the till key page](../../contracts/pages/remote_till_key.md)).
- **A manifest says more:** `needs` names an app that yours does not work without; `label` is a number card's title on your page; `print_on_receipt` prints a sale detail on the receipt; `bypass_roles` on a lock names who may still change the record, your own service included. ⚠ Some of these must wait for a version that goes to sites on 27.1.0 alone: [which, and why](../../guide/07_manifests.md#keys-from-release-2710).
- **A planning screen says what it is for,** in one sentence of up to 75 characters: `says` ([build a planning tool](../../recipes/planning_tool.md)).
- **A 401 or a 403 of yours is told as *not connected*.** From a fulfil service the cashier always reads it. From a check or a document check it is read where your down answer is `refuse` or `ask`; with `allow_and_flag` the sale goes on and is listed in *Sales to review*. For an app that CitiXsys hosts, the administrator then presses **Connect again**. Answer them only when your app's key or its right is the reason.
- **A code cancelled with an empty `ref` must stay dead.** The till may cancel a code that it never heard of, because your answer came late: on release 26.12.0 too. Cancel by `idempotency_key`, never by `ref` alone: the kit's [conformance check](../../tools/contracts/tests/test_fulfil_conformance.py) now tests it. In *Returns* the cashier's button now reads **Cancel with ⟨your label⟩**, so choose a label that reads well there ([fulfil at sale](../../contracts/pages/partner_fulfil.md)).
- **The reads:** `till` in `till_close_review` and `brief_store_day` is the till and no longer its POS Profile; `brief_price_gaps` has no `link`; the lines of *Reorder Levels by Store* say `season_over` ([the API page](../../api/README.md)).
- **An app's user that is switched off** stops the app's key at once, and with it every service of the app that reads the site. The page on the event feed said the opposite ([the event feed](../../contracts/pages/event_feed.md)).

## Build 3.0.0.833 · 28 December

- ⚠ **Ask for the cashier's name, or a customer's phone and email, if your service reads them.** From release 27.1.0 an app installed new is sent them empty (`""`) unless its manifest asks: `"send_cashier": 1` on a `check`, `capture`, `payer` or `earn` service or on a till key, `"send_customer_contact": 1` on a `capture` asked when a customer is added or picked. Name every key that a service needs: naming one turns the other off on that service. An app installed before the move is sent what it was, unless its installed version names one of the two on that service: from the move it is then sent what it asked for, and no more. **Look at your manifest before 21 January:** release 26.12.0 takes both keys and asks nobody for a new consent. An update there that changes a check also clears the retailer's tick *May ask for a manager's approval* ([chapter 7](../../guide/07_manifests.md)). S20, S39 and S48 now ask.
- ⚠ **Look at your check too, if it holds the call to a strict copy of the contract.** A sale with a promotion or a coupon now names them (`promotions`, `coupons` with each coupon's own serial number), and a strict copy rejects such a sale. A payer with an older strict copy refuses the empty cashier's name, which reads as *no cover*. Ignore a key that you do not know, or take the new contracts ([how to use the new facts](../../recipes/rule_guard.md)).
- **`return_of.paid_by` also names the ways behind an earlier exchange,** so a refund rule can send the money back to the first card.
- **One figure, and nothing beside it.** `item_tax` answers an item's tax at a store, `till_cash` an open till's cash against its limits, and `unit_price` what a till rings for one unit now, promotion included. Use them in place of a call that also sends you a cost, a sale or a customer ([one figure at a time](../../contracts/pages/one_figure.md)).
- **An app may submit with `bulk_update`.** Nothing is kept of a record that it lists in `failed_docs`: a refused submit is still a draft, and no stock has moved. **On release 26.12.0 never submit with it** ([the API page](../../api/README.md)).
- **`price_check` answers the till's price, and names the offer.** Its `price_list_rate` now starts from the price list of the store's walk-in customer, or of that customer's group. With `with_offer` it says which offer is on the item ([the price check page](../../contracts/pages/price_check.md)).
- **`transfer_to_receipt`** answers the entry that receives a shipment in transit, unsaved, as Desk's *End Transit* builds it ([its page](../../contracts/pages/transfer_to_receipt.md)).
- **A page of its own for `promotion_conflicts`.** Its answer gains the price without tax beside the cost, and the names of what it could not compare ([clashing promotions](../../contracts/pages/promotion_conflicts.md)).
- **The reads for the role briefs:** `discount` is back in `brief_store_day`, and right; `without_tax` stands beside a price below cost in `brief_price_gaps`; `brief_returns_by_supplier` has `totals`, and counts goods brought back in an exchange or without their sale. **A `link`, a `fix` or a `cost` may now be absent,** where the caller may not open the page or read costs ([the API page](../../api/README.md)).
- **A print template can use today's date,** `ivn_today()`, for example to leave out a price that has ended ([the page](../../contracts/pages/print_template_readers.md)).
- **An app that was removed can be installed again at the same version,** also when the summary's words have changed since: the administrator reads today's words and agrees again. On release 26.12.0 the site may ask for a higher version.
- **An app with any number of records can be removed.** A record saved during the removal is no longer lost: the package says so, and **Finish** writes it to a second file. On release 26.12.0 remove an app when nobody uses it ([the manifest recipe](../../recipes/manifest.md)).
- **A code that your fulfil service could not give is asked for again for a day:** 15 minutes, 1 hour and 3 hours after the sale, then every 2 hours. Keep the key with the code for good, so that a late ask gets the same code ([fulfil at sale](../../contracts/pages/partner_fulfil.md)).
- **Your page in Desk fills the window** down to its foot.
- **At the till, goods brought back without their slip are offered at what the store sells them for today,** offers counted. The ticket price is one press away. If your guide says that the till pays back the full price, change it for release 27.1.0.
- Build 3.0.0.832 changes nothing you call, check or install.

## Build 3.0.0.831 · 27 December

- **The check reads your planning screens.** An entry of `planning_screens` that names a screen your app does not bring, or a number card that is not yours, is now refused by the kit's check and by the site, with what to write. The notice *'planning_screens' is not a kind this product installs* is gone from the kit's check. A site on release 26.12.0 still shows it, and nothing is needed. From release 27.1.0 the *Planning* page, at the top of the *Retail* menu, lists these screens ([the recipe](../../recipes/planning_tool.md)).
- **Ask which week, period and season a day is in.** `trading_day` answers by the chain's own trading calendar, with the same day last year, so *last week* is one week on every screen. A chain that set no calendar gets calendar months ([the trading calendar](../../contracts/pages/trading_calendar.md)).
- **An update no longer stops at the site's file size limit.** It writes no copy of your app's records, and the copy that an uninstall writes may be of any size. On release 26.12.0 both still stop at *Max File Size* ([what an update does](../../recipes/manifest.md)).
- **An app with a certified module installs again at the same version** after an uninstall. On release 26.12.0 it needs a higher one.
- **Two things about an update's fields.** `allow_import` on your record type now reaches the site. A lower `precision` or `length` on a number does not, because it would round the values already stored.
- **Say how long a reorder level is meant for.** `set_reorder_levels` takes `keep_until`, a day such as the season's last. Until then the report *Reorder Levels by Store* leaves the level as you set it ([the API page](../../api/README.md)).
- **A save rule on *Item Price* also speaks while a price file is looked at,** on a price that is not saved yet. The person sees your rule's words beside that row of the file.
- **The reads for the role briefs say more:** people's and items' names beside their codes, each exchange that paid money back, and several stores in one call. **If you read `discount` from `brief_store_day`, stop:** it is gone, because it counted a discount on a whole sale once for each line ([the API page](../../api/README.md)).

## Build 3.0.0.830 · 26 December

- **A package may not bring one of the framework's AI records.** A default record (`records`) of any type named *Flow …* (an agent, what starts it, a tool, a model) is refused by the kit's check and by the site. A trigger acts by itself, as any user it names. For steps that run when a record changes, use `automation_flows`; for AI, use your own service, fed by the events of `registered_applications` ([the manifest recipe](../../recipes/manifest.md)).
- **An order carries the reference your check was asked with.** The POS Invoice of an order, a changed order and a layaway plan has it in `custom_mpos_sale_ref`, as a sale does. A plan's order also has the plan's number in `custom_mpos_layaway_plan`. An order placed before the site moved to release 27.1.0 has no reference ([how to find what was booked](../../contracts/pages/partner_check.md)).
- **An exchange offers the first sale's details.** Where your check asks for a sale detail on the new goods, the cashier opens *Sale details* and saves or changes the values of the original sale. A sale made at another store offers none.

## Build 3.0.0.828 · 25 December

- **Your page on Desk is a row in the Retail menu,** under your app's name, and on *Installed Apps*. It reads the page's `label` and opens the page with no record. **Open your page that way before 21 January:** it must show something, or say what to do next ([the page recipe](../../recipes/partner_page.md)). S17 and S28 now do.
- **An update clears what your new version leaves out** of a Desk button (`confirm_text`, `group`, `conditions`, `inputs`) and of a page (`page_send_user`, `page_route`). If you left one out and counted on the old value, write it again.
- **An update keeps what the retailer chose.** *May ask for a manager's approval* stays ticked, and so do the roles that the retailer changed on your Desk button and the recipients that they changed on your notification. On release 26.12.0 an update that changed one of these wrote over it, so **ask your customers to look at them once** ([what an update changes and keeps](../../recipes/manifest.md)).
- **If staff are refused on your own records after an update,** the site may still have the rights of an older version of your app. Its administrator puts that right once with *Restore Original Permissions* ([the same page](../../recipes/manifest.md)).
- **An app can write a store's reorder levels.** `set_reorder_levels` takes the level, quantity and maximum for up to 200 items a call, and the day from which a store orders no more of an item. It answers row by row what was written and why not ([the API page](../../api/README.md)). A planning tool that decides what a store orders [writes its plan with it](../../recipes/planning_tool.md).
- **Up to 200 records in one call.** `insert_many` creates them all, or none when one is refused.
- **The report *Reorder Levels by Store* tells an app more:** whether the shelf ran out, the day that a new item came to the store, and what the sales of an item no longer ordered would call for.
- **The till's *Pickup & curbside* is now *Pickup & delivery*.** If your guide names that board, say both words until your customers run release 27.1.0.

## Build 3.0.0.827 · 24 December

- Nothing you call, check or install changes. Build 825, of 23 December, changes nothing for you either.

## Build 3.0.0.826 · 24 December

- **A check before payment is told what an exchange gives back, and which order a change replaces.** Two new facts in the call: `exchange_of` (the original sale and the lines coming back, while that return is still to be booked) and `changes_order` (the order that this one replaces). With them a check with a limit for each customer lets a fair swap through ([how to use them](../../recipes/rule_guard.md)). S36, *Duty-free allowance*, does so from its version 1.3.0, and S39, *Pharmacy counter*, from 1.4.1. S32, *Coupon rules*, reads `changes_order` from 1.2.6, so a new customer can change their first order and keep its coupon.
- **Look at your service before 21 January.** If it holds the call to a strict copy of the contract, it rejects exchanges and changed orders once a customer's site runs release 27.1.0. The till then goes by your down answer: `allow_and_flag` lets the sale go on, and flags it; `refuse` stops it. A page's server with a strict copy rejects a sale with a planned line. Ignore a key that you do not know, or take the new contracts. A consent already given stays: the customer's site carries it over.
- **A till page is told the day a line is planned for.** Each planned line of `sale.lines` carries `delivery_date`, so a page that books a delivery slot opens on that day ([the page's context](../../contracts/pages/partner_page.md)). A till key is never sent it.
- **`item_prices` answers what the till charges a walk-in customer.** It starts from that customer's own price list, else its customer group's, and answers in the till's currency. A new key, `price_list_currency`, says the list's money. An answer without that key comes from an earlier release. **If your app converts these prices, stop where the key is there.** A list in another currency needs its rate in *Currency Exchange*: without one the figure is the list's own, and nothing marks it ([the API page](../../api/README.md)).
- **An app's first update after a site moves to release 27.1.0 adds a flow that the site left out.** Release 26.12.0 installs an app without its automation flow. Publish a higher version once your customers run 27.1.0: its update adds the flow and asks for consent.
- **Your app's new title reaches its own menu.** After an update that renames your app, the heading over its lists reads the new title, unless the administrator typed one.
- **Words for what is not connected.** A till key or a Desk button of an app that CitiXsys hosts now says, when the site is not connected, where *Connect again* is.
- The event feed's page names every document that one till order makes, and how to count each line once ([the recipe](../../recipes/event_feed.md)).

## Build 3.0.0.824 · 23 December

- **Your app has a place in the Retail menu.** Each installed app gets one closed group there, under your app's title, with the pages, lists and reports that the person signed in may open. The install window says so where your app places a Desk page. The administrator's own arrangement of the menu is not changed, and an uninstall leaves nothing behind.

## Build 3.0.0.823 · 23 December

- **A page that lists what each app added.** *Installed Apps* in Desk has a box for each installed app, with the app's screens that the person may open.

## Build 3.0.0.822 · 23 December

- **A new read: `brief_reorder_levels`.** For each store, the reorder levels that no longer match its last 90 days' sales, and the items that sell with no level ([the API page](../../api/README.md)).
- Build 3.0.0.820 changes nothing you call, check or install.

## Build 3.0.0.821 · 23 December

- **A user kept to some stores reads those stores' records only.** This holds for *Retail Open Check*, *Retail Floor Section*, *Retail Floor Place* and *Retail Drawer Spot Count*, in Desk and over the API. Your app's own user reads every store, unless the administrator gives it stores of its own or a User Permission on a company.

## Build 3.0.0.819 · 22 December

- **`replenishment_draft` also drafts transfers.** `request_type` *Transfer* drafts a request for each store whose reorder level moves stock from another warehouse; without it the call drafts purchases, as before. `not_drafted` says which lines were left out and why ([the API page](../../api/README.md)).
- `brief_running_out` counts what the tills sold in each item's stock unit, looks for spare stock only in the same company, and names an open transfer request to that store, a draft or a submitted one (`open_request`, with `submitted`).
- Nothing else you call, check or install changes.

## Build 3.0.0.818 · 22 December

- **A sale is booked without a *retry* message where a flow starts on it (v16).** With the site's background queue full, a booked sale could show *Too many queued background jobs* and ask for a retry. The sale stands and the flow runs after it.
- Nothing else you call, check or install changes: the rest of this build is the till's and the back office's. If your guide shows till screens, read them again: *More ways to pay it back* is now *Split the refund*, and the basket's *Tax* line says *(incl.)* where prices include tax.

## Build 3.0.0.817 · 22 December

- **The brief calls answer a little differently.** Read this if you call them ([the API page](../../api/README.md)):
  - `brief_gift_cards` no longer returns a card's number in `expiring`: each row has the store, the balance and the date, and `expiring_count` counts them all.
  - `brief_running_out`, `brief_fiscal`, `brief_layaway` and `expiring` list 50 rows at most, the most urgent first, with the whole count beside them. A promotion's `below_cost` names 50 items at most, in no order of loss, and `below_cost_count` counts them all.
  - `brief_running_out` takes off the till sales whose day is not closed yet, and leaves out services and bundles; `elsewhere` names the three stores with the most to spare. `brief_layaway` totals each currency by itself. `brief_connectors` counts the records that failed or need a decision. `promotion_conflicts` reads a discount on an item group item by item.
  - `brief_stores_compared` and `brief_loyalty` take a `day`, and `brief_loyalty` shows only the stores the caller may read.

## Build 3.0.0.816 · 22 December

- **One till close, explained: `till_close_review`.** A new read under `/api/method/ivendnext_mpos.api.v1.till_close_review`: with a submitted POS Closing Entry in `closing`, it answers what came out short or over by payment method, the sales that gave change (and which of them matches the difference), and the cash in and out. It asks *Read* on that close and on POS Invoice.
- `replenishment_draft` answers differently for a store that already has an open draft: no `lines`, but `draft_lines` (what is in that draft) and `not_drafted_today` (what today's levels ask for).
- `brief_running_out`, `brief_promotions` and `brief_returns_by_supplier` take a `day`; `brief_store_day` marks each payment method `short` or `over`; `brief_returns` counts the returns.

## Build 3.0.0.815 · 20 December

- **A price checker gets its price on version 16.** `price_check` answers a user who may read *Item* and *Item Price* and nothing on sales, with the item and its list price. On release 26.12.0 of 17 December that user gets `403`, so a price-checker kiosk shows no price there ([the recipe](../../recipes/price_checker.md)).
- **A step only your app takes.** `by_the_app` in a workflow step's condition offers the step to your app's own user alone, never to a person or the Administrator ([how to write it](../../recipes/approvals.md#a-step-only-your-app-takes)). Publish it once your customers' sites run release 27.1.0.
- **What an update leaves out goes back to its default.** A property that your installed version gave a record type or a field, and your new version does not name, returns to its default, unless the site changed it since. Before, the old value stayed ([what an update does](../../recipes/manifest.md)).
- **Your app's user carries your app's title.** Records your service writes read *Created by* and your manifest's `title` with *app*, not your prefix. An installed app's user takes the name at its next update, unless the administrator renamed it.
- Desk's search finds your Desk page by its label, for the people who may open it. Before, only *Partner page* was found.
- A till field rule in your manifest that names no language holds for every language, and no longer stops your app's next update. Your app's new words show within seconds of an update.
- The delivery note of a till sale or order carries the customer's phone number in *Mobile No* (`contact_mobile`), so a delivery app can show it.
- The App library's words for an update changed. If your install guide quotes them, they now read *Review and update*, *Updating…* and *⟨app⟩ is updated to version ⟨y⟩.*
- An uninstall gives the retailer's record types their standard rights again where your app was the only reason they had rows of their own.

## Build 3.0.0.814 · 19 December

- **A flow in your package can start on a sale, a return or a till's close (v16).** *Check* now takes `"trigger_type": "Custom Event"` with `sale.booked`, `return.booked` or `pos_closing_entry.on_submit`, so your app can make a record for each sale with nothing hosted. Filter on `transaction_mode` for a real sale ([how to write it](../../recipes/automation_flows.md#a-flow-that-starts-on-a-sale-a-return-or-a-days-close)).
- **A workflow on a status your record already has.** `workflow_state_field` names your own `Select` field, so the record does not carry a second state ([how to write it](../../recipes/approvals.md#a-workflow-on-a-status-your-record-already-has)). *Check* refuses a field whose options are not exactly the workflow's states. Publish it once your customers' sites run release 27.1.0.
- **An update puts your fields in first and your form in order.** A field of yours may fetch from a field the same version adds, and an updated form follows your manifest's order, as a new install does.
- **A print lists the till's sales by a sale detail.** `ivn_rows` on POS Invoice takes `"sale_detail": ["Project", doc.name]` in its filters ([chapter 7](../../guide/07_manifests.md)).
- The partner check page now gives each sentence that the till says when a sale changed after your check. The words are the till's as before: a guide that says *Press Pay again* for the payment screen should say *Go back to the basket and tap Checkout again*.
- Builds 811 to 813 change nothing you call, check or install.

## Build 2.1.0.810 · 16 December

- **A page for people who never open the Desk.** A page your app places in Desk may name a short address of its own (`page_route`, such as `/delivery`). A person who holds the page's role signs in on the retailer's site on their own phone and lands on it; with several pages they get a list. The Desk stays closed to them. Such a person is a **Limited user**: the retailer ticks *Is Limited User* on their login, which comes with iVendNext release 27.1.0 (January 2027). The install makes a role that you name only there without Desk access, and refuses an address the site already uses. Start with [who may open your page](../../recipes/partner_page.md#who-may-open-your-page); [S76, Customer deliveries](../../samples/s76_deliveries/README.md) is the example.
- **A page on iVendNext Handheld.** A page placed *Handheld page* (`page_placement`) is listed under **Apps** on the Handheld's home for the people its roles allow (none named: every Handheld user), and opens framed, with the store the person chose there in its context (`store`) and their user id when the page asks for it. No Desk login is needed. It is the Handheld's one extension point: no code or key of yours runs in a Handheld screen ([chapter 12](../../guide/12_handheld_and_other_apps.md)). [S66, Store checklists](../../samples/s66_store_tasks/README.md) places its checklists there in 0.3.0. The Handheld lists app pages from its build of 16 December.
- The field that narrows a page's readers is now *Who may open the page* (it was *Who may open the Desk page*), and a person without the role is told where an administrator adds it.
- A phone number your page shows as a `tel:` link dials from the short address, and a link to the phone's own maps app opens it.

## Build 2.1.0.809 · 15 December

- **A flow can start on a sale (v16).** An automation flow on the site can start when a sale is booked, a return is booked or a till's day is closed: name `sale.booked`, `return.booked` or `pos_closing_entry.on_submit` as its *Custom Event*. It runs after the save, so it never slows or refuses a sale ([the event feed page, section 10](../../contracts/pages/event_feed.md)).
- **A reminder minutes before a time (v16).** A notification your app ships may be *Minutes Before* or *Minutes After* a Datetime field, with `datetime_changed` and `minutes_offset` of 10 or more: an hour before a booked pick-up, for example ([the package install page](../../contracts/pages/package_install.md)). *Check* refuses one with no field or under 10 minutes, as the install would.
- *Check* refuses a field that is hidden and required with no default, as the install would. Give it a default, show it or make it optional.
- Builds 2.1.0.802 to 2.1.0.808 change nothing you call, check or install.

## Build 2.1.0.801 · 14 December

- A partner check at a store whose cash rounds to a coin holds for the sale it saw. A cash sale with a check in scope now books at the coin on the first press; a basket changed after the check is still refused. The refusal the build 2.1.0.796 entry describes is gone.
- `totals.grand_minor` in a check's call and in an `earn` call is the sale's total before rounding, at any store whose sales are rounded (it was the rounded total), so the same basket paid by card or in cash is one sale. The amount paid or refunded can differ from it by up to half a coin, on a return too, so a service that matched `grand_minor` to the amount paid should allow that half coin ([the partner check page](../../contracts/pages/partner_check.md), [the earn page](../../contracts/pages/earn.md)).
- `run_report`'s `user` argument reads as that user on a v15 site; a v16 site, as every customer runs from release 26.12.0, ignores it (the API page and the shop reports recipe now say so).
- Nothing else new for developers: the rest of this build changes only the till (each card part's figure from the server, the receipt's payment-discount lines, End of day, a basket set aside offline).

## Build 2.1.0.800 · 14 December

- Eighteen new calls under `/api/method/ivendnext_mpos.api.v1.<name>`, seventeen reads and one that writes, for the role briefs (store manager, buyer, owner, finance, admin): the day's sales and cash, returns, expenses and open checks; stock running out, missing prices and how promotions did; stores compared; gift card, loyalty and layaway balances; connector health and waiting tax receipts. Each runs as the person who calls it, with the caller's rights on what it reads; the fifteen sections answer `section`, `title`, `applies` and, where it applies, `rows`, with `totals`, `link` and `note` where they have them. `brief_sections` lists a brief's sections, `promotion_conflicts` reads a promotion's overlaps and the lines it would sell below cost, and `replenishment_draft` writes draft purchase requests from reorder levels, never submitted ([the API page](../../api/README.md)). On v16 the assistant connection's read-only mode also runs the seventeen reads, never the draft.

## Build 2.1.0.798 · 12 December

- The partner checks at an address are asked at the same time. Every check at an address in scope at a POS Profile is asked at once, so Pay waits for the slowest check, not the sum. The answers are still read in `sequence`, and the first refusal in `sequence` is the one the cashier reads. Your service may now be asked about a sale another check refuses, so do not count an ask as a sale. Each check at an address gets up to ten seconds to answer ([the partner check page](../../contracts/pages/partner_check.md)).
- Nothing else new for developers: no other extension page, contract, check or `v1` read changed.

## Build 2.1.0.797 · 12 December

- A variant's sale line from the till is booked with its attribute words (*iPhone 15 Pro · Natural Titanium · 256GB*, at most 140 characters) where the item still has a coded name. Code that matches POS Invoice lines by `item_name` should match by `item_code`.

## Build 2.1.0.796 · 12 December

- At a store whose cash rounds to a coin, every cash payment at the till pays the coin figure with a *Cash rounding* line, and the day's close books the difference to Round Off, as the Desk does. Card, store credit and splits stay exact. While a partner check is in scope, a cash sale whose total is off the coin is refused with *The sale changed after the check. Press Pay again.*

## Build 2.1.0.795 · 12 December

- *Check* refuses the field names and words the install would refuse. A field your manifest adds may not take a name a record keeps for itself (such as `owner`, `name` or `docstatus`) or a reserved word; *Check* and `ivn check` now say so before the install, instead of the install stopping partway through. Rename the field.
- An uninstall keeps your records' files and clears what pointed at them. A file attached to one of your app's records is kept, as private or public as it was, among the package record's attachments (the export's `files` names the record each one was on), and the to-dos, bell notifications and shares that pointed at your records are deleted with the records; the uninstall's confirm says so ([the package install page](../../contracts/pages/package_install.md)). Before this build those files stayed behind, linked to no record.
- A one-per-scope rule names its scope on the install screen.

## Build 2.1.0.794 · 11 December

- Nothing new for developers: this build brings the fixes of release 26.12.0 into the next release.

## Build 2.1.0.793 · 11 December

- Nothing new for developers: no extension page, contract, check or `v1` read changed.

## Build 2.1.0.792 · 11 December

- Nothing new for developers: no extension page, contract, check or `v1` read changed.

## Build 2.1.0.791 · 11 December

- Four label placeholders for a shelf talker: `{promo_price}`, `{regular_price}`, `{promo_end}` and `{promo_text}`, filled only for an item that one active promotion prices down for one unit at the till's store today, and printing nothing otherwise ([the label layout page](../../contracts/pages/label_layout.md), with a 60 × 40 mm talker; sample `07_promo_talker` in `contracts/extension_contracts/samples/label_layout/accepted/`). A checker older than this build refuses a layout that has them, so a talker layout needs this build on the retailer's site.
- A *Returnable container* tick on Item (`custom_mpos_returnable_container`), which a catalog sync may set: the till takes such an item back without a manager.

## Build 2.1.0.790 · 10 December

- Nothing new for developers: no extension page, contract, check or `v1` read changed.

## Build 2.1.0.788 · 9 December

- *Check* refuses a call inside a notification's subject or message, with its reason. The record's fields and their formatting pass.
- On v16 an update's permission changes reach the site. When your new version changes the permissions on your app's record type, the site's copied permission rows follow: a role your update drops loses its row, and given back later, the row comes back as it stood. A copied row the retailer changed before this build stays as the retailer left it.
- An automation flow is owned by the administrator who consented, so the site's breaker, which switches a flow off after ten failed runs in a row, tells that person; your next update switches back on a flow the breaker switched off. The flow still runs as your app's user.
- The till writes each `earn` state with your label (*⟨your label⟩: no answer…*), and the `earn` page now says to register on the event feed too: `sale.booked` waits in the feed while your service is down.

## Build 2.1.0.787 · 9 December

- An automation flow in your package (`automation_flows`, manifest version 2, v16 sites). When a record is made, changed, submitted or cancelled, matched by field filters, a flow can set or add to your app's fields, make one of your app's records, or tell the record's owner or assignees, also on a record the trigger links to. It runs as your app's user with exactly the rights its steps need, named in the consent; no script, no outside call, and never on sales or other records the till makes. *Check* refuses every other shape with its reason ([what an app may not do](../../contracts/pages/what_an_app_may_not_do.md)); a v15 site refuses the package in one line saying the kind needs version 16. Sample: `22_a_flow_that_keeps_the_apps_own_count` in `contracts/extension_contracts/samples/package_manifest/accepted/`, and one refused sample per refusal (`35` to `51`).
- The assistant connection's read-only mode runs reports (v16): a person's assistant may run the site's reports through `run_report`, as that person, with their report rights.

## Build 2.1.0.786 · 9 December

- A paid sale you send through `submit`, `bulk_update` or `apply_workflow` that sells a recalled or expired lot is refused, as the Desk refuses it. The till's Pay is unchanged.
- A print template can call `sale_discount_shown(doc)`: the whole-sale discount as one figure before tax, the one the till, the customer display and the 3-inch paper show. The seeded *mPOS Receipt* prints that one figure after the upgrade (a site that edited its Discount row keeps its own); a template of your own is unchanged.

## Build 2.1.0.785 · 9 December

- *Check* refuses a till service's label that is missing or outside 1 to 40 characters, in the words the install uses (before this build the update stopped on it). A manifest that passed *Check* before may need a label.
- A workflow step may say its condition in words. `condition_words` on a transition, plain text of 1 to 140 characters with no `<`, `>`, `"` or `&`: the package page reads *⟨action⟩ is offered only when …* in your wording instead of *its condition is met*, and the code stays under *Show details*. *Check* refuses any other value ([the approvals recipe](../../recipes/approvals.md)). An older site installs the step and does not show the words.
- On v16 your package's Desk page is headed by its title, not its code: the install makes one site-wide sidebar label for your module when the site has none, and removes it with the module.
- An `earn` answer that arrives after the receipt screen is drawn appears on that screen without a new read. The contract is unchanged.
- A *Not for layaway* tick on Item and Item Group (`custom_mpos_not_for_layaway`), which a catalog sync may set.

## Build 2.1.0.782 · 7 December

- A new extension point, `earn`: say what a sale earned with your app. After a sale with goods is booked, at any door, each app subscribed to `earn` is asked once; your answer shows under the change after Pay and prints in the receipt's footer. Answer `earned` with 1 to 3 lines, or `none` with up to 3 saying why not, each at most 48 plain characters, in the customer's words. The sale is never held for you ([the earn page](../../contracts/pages/earn.md); its stand-in, `contracts/extension_contracts/standins/earn_service.py`, answers as a gift card on spend and a monthly draw would).
- An update leaves a workflow the retailer changed or deleted as it is, and the update's screen names each state and step your new version would add, change or drop ([the package install page](../../contracts/pages/package_install.md), now copied with this rule).
- An app installed from a file shows *Update* on its App library card, naming the version the new file brings; the installed form opens each approval flow your app made.
- A free app's key is asked once more at its connect when the first ask was refused or slow.
- The assistant connection (v16): an administrator can let people connect their AI assistant through `/api/method/ivendnext_mpos.api.v1.assistant`; each call runs as that person, with that person's rights, and is recorded ([the API page](../../api/README.md)).

## Build 2.1.0.781 · 7 December

- Nothing new for developers: this build brings release 26.12.0's offline figures on v16 and the day's sales total into the next release; no call, hook or field changed.

## Build 2.1.0.780 · 7 December

- A till you make through the API may take the newest till's Payment Template on an updated site, and then offers that template's tenders instead of its own. Clear the till's `custom_payment_template` to keep the till's tenders.

## Build 2.1.0.779 · 7 December

- Your update no longer overwrites a workflow an administrator changed. If the administrator changed your package's workflow in the Workflow Builder, your next version leaves it as they left it. The update's screen tells them what your new version would have changed, so they can add it in the Builder. If they deleted the workflow, it stays deleted and the update goes on. A webhook they deleted behaves the same way: it stays deleted and the update goes on, as a page and a field rule already did. Code that expected an update to put your workflow or webhook back must not expect that now.
- A workflow in your package can carry its picture. A workflow in `workflows` may carry `workflow_data`, the Workflow Builder's layout as the Builder stores it (a list of boxes), with each state's `workflow_builder_id`, so it opens laid out. The checker refuses a layout that is not a list of boxes, one carrying script, and an arrow that names a box no state or step carries. v16's three switches (`enable_action_confirmation`, a step's `send_email_to_creator`, a state's `send_email`) are written only where the site's record type has the field. The accepted manifest sample `20_a_workflow_that_opens_laid_out` (in `contracts/extension_contracts/samples/package_manifest/accepted/`) shows it.
- **A step of your workflow can act (v16).** A transition may carry `tasks`, each one thing: `{"webhook": "<one of your package's webhooks>"}`, told of that step alone after it is saved (the webhook's event is `workflow_transition` on the workflow's record type; a condition on it is refused, because the step never reads it: filter in your service), or `{"task": "Apply the approved price"}`, which writes the request's `new_rate` for its `item` and `price_list` through the item price's save, inside the step, so a refused price refuses the step. That task needs the fields `item`, `price_list` and `new_rate` on your request's record type; the new price must be above zero and the item must not be a style (an item with variants), or the step is refused. The price is written with the workflow's authority, so whoever may take the step sets the price, whatever their Item Price rights: give that step only to the people who may change prices. Any other task name is refused, a script included. Two steps that leave one state by one action carry the same `tasks`. A site on v15 runs none, and a site moved from v15 to v16 does not gain a webhook your step names. The accepted manifest sample `21_a_step_that_acts` (same folder) shows it.
- An install refuses, before anything is made, a workflow state that submits or cancels a record type that cannot be submitted. On v16 the site's check would refuse it partway through.
- The install reads plainly for the administrator: the consent says at its top where its tick is, the installed form's to-do (*Before each part works*) is its headline, the App library says *Loading* while it opens, and the install ends with a done message.
- Nothing else new for developers: the other changes in this build are CI and the till's tests.

## Build 2.1.0.769 · 6 December

- Your app's user is now at `<app>@integration.example`. An app installed from this build on makes its user there (a fiscal reader's writers at `<key>.<app>@integration.example`), because the engine release that reaches retailers' sites in December refuses a new user at `@integration.invalid`. A user an earlier install made keeps `@integration.invalid`, and the till finds both. Read your app's user from `application_user`, never build the address; code that matches the old ending must accept either.
- A customer can add your app from its file in one press: *Add a partner's app from a file* on the App library page opens the package form with the paste box. Tell your customer to press it instead of looking for *Extension Packages*.
- An installed app that adds a Desk page has an *Open* button on its record, to the first page in your manifest's `workspaces`.
- On v16 the App library has a separate area on the iVendNext rail, and your app's Desk page sits under it: a new install puts it there, and the next migrate moves an app installed earlier. The App library's module is now named *iVendNext App Library*. Point people to the App library, not the Admin rail.
- On v16 a print template in your app cannot read the *Bank* record through the till's record readers (from v16.62 *Bank* has a password field); on v15 it still can, and Check warns about a direct read of *Bank* instead of refusing it.

## Build 2.1.0.767 · 5 December

- An app that found the till by its title should find it by its app name. The app's title (`app_title`, what Help → About and the app list show) is now *iVendNext POS app*; the app name, `ivendnext_mpos`, and the module name, *iVendNext mPOS*, are unchanged.
- A return or exchange of an item that is not set *Returnable* and has no sale now raises a narrower refusal, a kind of the same `ItemNeedsItsSaleError`, so an app that catches that error inside the till keeps catching it, and code that reads the error's name from an API answer should accept `ItemNotReturnableError` as well; its words name a manager and the item's *Returnable* box.
- The refund chooser refuses a card-terminal payment method (a *Payment Gateway* type) on its row, with *Refund it on the card machine, then choose Card.*; Payments Core's refusal at submit is unchanged.
- Nothing else new for developers: the till's password form signs in through a separate method (`ivendnext_mpos.api.associate_auth.password_login`), which is the till's, not an API for an app; an app keeps signing in as it did.

## Build 2.1.0.756 · 4 December

- On an order put on a *Store Pickup* Fulfillment Plan, the plan row's address is now the customer's address (the store's only when the customer has none), so a Delivery made from it carries the customer's address as ship-to. An app that read a pickup row's address as the store's should read the store from the order's `set_warehouse` instead. On a sale's collect-later line the row carries no address and the Delivery keeps the sale's ship-to. The till's screens still show the store's street.
- Two refusal sentences on an order's plan were reworded (*This plan can't go on this order.* and *A delivery order keeps a delivery plan. Pick another delivery plan.*). An app that matched the old words should match the error type, `OrderPlanModeError`.

## Build 2.1.0.751 · 4 December

- A payer service's `claim_ref` longer than 30 characters is shortened where a person reads it. The till's payer line and the receipt show *…* and its last 8 characters; the sale's record, iVendNext Desk and a bill-back keep it whole, so nothing a payer service sends or reads changes. Make the end of a long code the part that tells two claims apart (the payer page says so).
- A Fulfillment Plan of mode *Store Pickup* that a retailer or your app sets up now also serves orders, not only same-day sales: an order put on it takes a deposit and its balance at collection, and the seeded receipt reads *Balance at collection*.

## Build 2.1.0.750 · 4 December

Nothing new for developers: no extension page, contract, check or `v1` read changed. A set's capture words and the lot box's *Back to the basket* changed the till's screens only.

## Build 2.1.0.749 · 4 December

- A partner check's question can name its two buttons. An `ask` answer may carry `buttons`, `{"yes": "…", "no": "…"}`, each plain text of 1 to 30 characters: the till shows your two words in place of *Yes* and *No*; `yes` goes on and `no` goes back to the sale, as before. It rides only `ask`, online and from an offline module. Leave it out and the till asks *Yes* / *No*. A till before this build does not know the field and refuses the whole answer, so your down answer applies: send it only to build 2.1.0.749 and later.
- A capture service's answer on customer select can carry values for the lines already rung, named by item: `allow` or `notice` with `line_attributes` rows of `{"item_code", "name", "value"}` (1 to 10, a name once for each item). When the cashier puts the customer on after ringing the items (a dose from the patient's prescription for a medicine rung first), the Sell screen lists the values, and *Add with these details* fills only the rung lines of that item whose value is still empty; one the cashier typed stays. The request carries no lines: name items, never lines.
- A scan or quantity capture's item field can name any number of items. The save no longer refuses a field set on more than 2,000 items. Online, the till asks about every item the field names. Offline, the till carries the first 2,000 by item code. An item past those goes on the sale offline without a question or a flag, even under `refuse`.
- The cashier now reads a payer service's message for a line it leaves uncovered. A `cover` answer with a line `covered: false`, `payer_share_minor` 0, its `reason` and `message` keeps that line on the sale as the customer's, as before; from this build the split names that line under your leg, with your message (or *Customer pays* when you send none), and the payer page says plainly that you may answer so instead of refusing a line the plan's list does not carry. A plan with `no_partial_refund` now counts only the lines it paid a share of: a return that takes any of them takes all of them, whole, and a line you paid nothing of comes back alone (*"A sale ⟨payer⟩ paid part of is returned whole: return every line it paid for."*).
- A register count is numbered and names who counted. A *Retail Register Count* made from this build is named `REG-COUNT-⟨year⟩-⟨number⟩` (counts made before keep their names), its *Kind* field reads *Count type* (the field is still `count_kind`), and a new read-only field, *Counted by* (`counted_by`), names who last saved what it counts.
- Nothing else new for developers: the till's open and sign-in, Setup, *Me* and Home, the lot box's words, the set warning, the deposit order's date and *Change the order* changed the till's screens and reads only.

## Build 2.1.0.748 · 3 December

- Your receipt print format can print the coupons a sale used and a payment's reference. Two new print helpers, beside the ones the seeded receipt already uses: `coupons_used(doc)` (a row of `code` and `amount` for each coupon: its code and the money it took off; none on a return) and `payment_reference(p)` (a paper check's number, as *Cheque number*, or a reference such as a mobile-money code, in the store's words for that box, else *Transaction number*; empty where a payment has none). The stored *mPOS Receipt* is reseeded to print them, and a delivery visit's payment reference; the reseed does not touch your receipt format.
- A register book's app can ship a purchaser's slip: a print format on POS Invoice named `⟨prefix⟩ ⟨data set⟩ ⟨book⟩ slip till`. The till's receipt screen offers it after an online sale that wrote a line in the book, to anyone who may read the book's lines; a sale taken offline has none at the till.
- A register book's `required` columns that a till sale detail fills are asked at Pay, on one sheet naming the book (*Save and pay*, *Pay without them*). A missing detail never stops the sale: a sale paid without them writes its line flagged, as before.
- A register count's *Register store* is picked from the book's register stores, on the count and in the book's *Print book*, *Official book page* and *Erase persons' details* dialogs, and the form shows each row's balance before it is saved. The field's type is now *Autocomplete* (it was *Data*); the value is still the store's name.
- `receipt_tax_detail` leaves out a rate line that reads 0.00 before it counts the lines, so a sale left with one rate line (an exempt sale's three 0.00 lines, or one taxed rate beside a 0.00 one) gets no list and prints the single *Tax* line; a print format that prints per-rate tax from it needs no change.
- Nothing else new for developers: offline prices, points, on account, Discounts, lots and markdowns, Returns, End of day and Start the day changed the till's screens and reads only.

## Build 2.1.0.742 · 30 November

- A sale in another currency than its price list carries converted line prices. At a store selling in another currency than its price list, each line's price is the list's price converted into the sale's money (the list price × the list's rate ÷ the sale's rate, as the back office converts it), online and in a sale taken offline and sent later. An app that reads a line's price or its base figure reads the converted price, not the list's number or 0.00.
- A round-up taken from the quick Cash or Card key on the sale is booked as one taken at Pay: the same *Round-up* journal entry beside the sale, so an app that reads round-ups needs no change.
- Nothing else new for developers: the other changes in this build are on the till's screens.

## Build 2.1.0.738 · 28 November

- **A split payment can carry the round-up.** A split payment's last cash, card or *Custom* payment may carry the customer's round-up for a charity (a split a third-party payer pays part of takes none): that payment's amount, sent to the card machine or on the bank's slip, includes it, and it is booked as the same *Round-up* journal entry as at Pay; on a *Custom* payment, such as a room charge, it is booked from that payment's account. An app that reads a split sale's payments finds the round-up on exactly one of them.
- Nothing else new for developers: editing a saved quote changed the till's screen only.

## Build 2.1.0.737 · 28 November

- A sale can carry a round-up for a charity beside its tip, where the POS Profile ticks *Offer a Round-up at Pay*, at a till selling in the company's currency. The sale stays the bill; the round-up is a separate journal entry to the account set on the POS Profile. The sale's round-up figure is the POS Invoice field `custom_mpos_roundup_amount`, which an app can read, and it is never inside the sale's total, tax, promotions or loyalty.
- Nothing else new for developers: the day's close screens now show a payment method's round-ups beside its tips, and at a store selling in another currency than its company's, its count grids and shortfall show the store's currency sign.

## Build 2.1.0.734 · 28 November

- A till sale's exchange rates are the ones the engine settles. A sale the till prices leaves both of its exchange rates to the engine, so an app that reads a till sale's rate reads the one set for the sale's price list and currency, as in Desk, including for a customer on a separate price list in another currency.
- A new site's *iVendNext POS* shortcut opens the till. On a fresh site, unless it keeps the classic POS interface, the shortcut on the Retail workspace opens the till from the install itself, so cashiers on a partner's sandbox or a new customer's site open the till on their first day.

## Build 2.1.0.732 · 26 November

- An installed app's user keeps its API key when it is saved again, as when a retailer opens a new store or a demo pack refreshes its apps, so an app hosted outside the site keeps calling it. On a site where an app had already stopped, press **Connect again** once on that app's package in Desk, or install it again. The key the install makes now leaves that user as Desk's *Generate Keys* does.

## Build 2.1.0.728 · 23 November

- Check refuses two save rules before the install does. A `required_when` rule with no condition or more than three, and a `derived` rule that writes a booked sale's standard field, a total of rows or days between into a standard field (or into a field of a record type your app creates), or a field a total is computed from, are refused at Check, in the save's words for most cases. So you learn at Check what you used to see only on the retailer's install day. A label in a manifest that is not text no longer stops Check with a server error.
- The manifest's published schema names `field_rules`, `scan_sources` and `label_layouts`. The schema no longer lacks three keys that Check already accepted.
- An app that follows a feed only to get its user can mark the feed `"reads_events": false`. For an app that reads its records itself, the package's connection test (the one the hosting dashboard and `ivn try` read) then answers *Passed* for that feed instead of *Failed*, and `ivn try` ends on *Passed*. The samples that follow a feed only for their user carry the mark.
- A Desk button's and a document check's consent list names its fields by their Desk labels, so the retailer approving an install reads the names they know.
- A document check's answer names the record type as Desk does, so a partner reading a refused check sees the record type the retailer sees.

## Build 2.1.0.726 · 22 November

- A refused install or update lists each refusal on a separate line. When an app's install, update, check, finish or connect-again is refused, the popup shows each refusal with where it is in your manifest (*where (name): reason*, the place in bold), the same list the package's *Refused because* shows. A manifest refused on several rows now shows which row each refusal is about. The server's answers are unchanged.
- A payment method's discount shows on its button. A store that sets a discount on a payment method sees it on the method's button on the Pay screen before the cashier picks it.

## Build 2.1.0.724 · 21 November

- A return of the paid item of a buy-one-get-one. The till no longer refuses it with *Return both together*; the engine's take-back handles it, shown as *Offer discount taken back*, on an engine that carries the take-back (the engine's development line today; the release customers run never raised the refusal and takes nothing back). A screen that caught that refusal by name sees the take-back instead.
- An update of a payer app asks before it sends more. The update lists the new information the payer's service will receive and asks the administrator once, so an app can add a field it sends to its service in an update. A payer service that was switched on keeps running under that agreement.
- **A field rule may name a theme.** A till field rule in your manifest may name a theme the same manifest creates; the theme is installed with the rule and removed with it.
- **Notifications under Desk.** The App library lists an app's in-app notification under Desk, not as a connection to an outside service.

## Build 2.1.0.721 · 20 November

- **The install list reads an app's words.** The record types, the Desk page and the roles of an app read by the words its `translations` give them (the reader's language, else English), as Desk will name them once the app is in; its print layouts and event feeds read by the app's words too, while Desk itself shows those two by their stored names. *Show details* keeps the exact names.
- A two-for-one's `promo_qty_milli` counts both units, the paid one and the free one: 2000, not 1000.

## Build 2.1.0.718 · 17 November

Nothing new for developers: no extension page, contract, check or `v1` read changed.

No developer changelog was written for these two releases. The kit's copies of the product's files at build 2.1.0.801 are the reference.

## Build 2.1.0.717 · 17 November

- An app's install and update lists use Desk's names for fields and record types, and a Desk button whose service answers an error says so.
- Removing an app that brought a receipt layout empties the POS Profile layouts that named it (receipt, gift receipt, park slip, shift count, shift summary, X-report), so the store prints its standard layouts again; the install record's log names each store.
- An app's report with no page size set opens at 2500 rows, so its *Totals* row adds the whole result. The update gives installed reports the same, unless an administrator saved them manually.
- A new or updated app's event feed takes the very next sale, and a removed app's feed stops at once, with no restart.
- The till asks a partner's coupon check when the coupon is applied, so a coupon the check refuses never shows as applied.
- **The customer display's closing push** names the booked sale's screen (`mpos_screen`) and its receipt QR beside the engine's answer. A display that reads only `screen` keeps the engine's behavior.

## Build 2.1.0.714 · 16 November

- **An update reads in plain words.** The App library's installer writes each update's lines as *What changes, in plain words*, and a field rule's words change in an update.
- An app made from several samples keeps every sample's Desk words when it is updated.
- A Desk button whose words change in an update changes in place, keyed by its record type and service; a second button on the same record type and service is kept.
- A report's page size comes from your manifest: 20, 100, 500 or 2500 rows. The checker refuses any other size.
- The App library opens with every app shown, and a card shows its version's notes from the library's changelog before and after an update.
- A payer service's clearing account may be a Bank account, the type the next platform release requires. Set an existing clearing account's type to Bank before that move.
- The till asks a capture service about an item the cashier picks at the sell screen, as it does for a scanned item, while the till is online.

## Build 2.1.0.711 · 15 November

Nothing new for developers. It changes how the till settles a phone's points-sale return; no extension point, call or check moves.

## Build 2.1.0.709 · 15 November

- The print checker's served list is shorter by six record types: Lead Source, Closing Stock Balance, Homepage Section, Print Heading, SMS Log and Bank Account. The next platform release refuses to serve them to a print, so a partner print that reads one is now warned on today's release instead of passing, and would be refused on the next.
- A partner key keeps working on the next platform release. The app's permission checks for the partner feed, the extension point, partner fulfillment and item availability answer the same on today's release and the next; nothing you call changes.

## Build 2.1.0.706 · 14 November

- The app answers `get_item_details`, and the call takes `args` on every release, as the kit teaches. It hands the call on to iVendNext's line pricer, whose checks run as before; its whitelist, guest rule and HTTP methods are unchanged. On the next platform release a call that sends `args` keeps working only through this name.
- Three pages name Desk at `/app` and at `/desk`: *Installing a manifest*, *Partner page* and *Station ticket*. A release that serves Desk at `/desk` sends `/app/…` on to it with its query; a call that carries a key should use the address it means and never follow a redirect with the key.
- **One patch clears a stamp on older lines.** Lines a sale or order sent from another store, booked before the previous release, no longer carry the selling store's sale type: you find such a line at the store the goods leave from.

## Build 2.1.0.702 · 13 November

- The stored *mPOS Receipt* print format is reseeded where prices include tax: the sale's charges and the delivery fee print under SubTotal and above *Tax (incl.)*, before their tax. Where tax is on top the format is unchanged. A format edited at any of the six reseeded places is left as it is (named in the Error Log), and the reseed never touches your copy of the format. Compare your copy with the new seed if it should read the same.
- **Five of our fields carry *Print Hide*:** on Delivery Note `custom_mpos_pickup_handed_by` and `custom_mpos_pickup_handed_at`, on POS Closing Entry Detail `custom_mpos_counted`, on POS Opening Entry `custom_origin_channel` and `custom_mpos_drawered_open`. A print format that names one directly still prints it; the standard print no longer does.
- A planned sale line sent from another store no longer carries a sale type stamped for the selling store: its fulfillment mode, store and ship-to fields are cleared. A partner reading the board or the fulfillment rows finds the line at the store the goods leave from.
- The receipt change needs the engine's next release: the release customers run today does not carry the method it uses yet.

## Build 2.1.0.701 · 12 November

- A capture service can be installed beside another switched-on capture service that answers the same event. The install finishes with the new service switched off and consent recorded, and the package's to-do names the other service and says what to do: give each service separate POS Profiles in *Only for these POS Profiles*, then tick *Enabled*. Before, the install stopped with *already answers*.

## Build 2.1.0.700 · 11 November

- **You can preview a package.** `preview` answers as `check` does and keeps no record on the site. Then run `check` and install as before.

## Build 2.1.0.699 · 10 November

Nothing new for developers. The release changes the till's screens and our checks.

## Build 2.1.0.698 · 10 November

- **A price checker reads a weighed label.** `price_check` reads a price-and-weight label the way the till does: it prices the item the label names for one unit and returns the label's price and weight beside that price, so a kiosk can show them. A plain barcode answers as before.
- **A payer service's to-do line clears.** The line in *Before each part works* goes away once the service is switched on and has its consent, and comes back if either is undone.
- A partner capture knows the sale it is scanning into. On a sale's first scan, `scan_context.sale_ref` carries the reference the sale's first line will take; before, it was empty.

## Build 2.1.0.697 · 10 November

- **Many list prices in one call.** A `v1` read returns many items' list prices at once; an item sold in a pack is priced in its pack.
- **A check sees each line's item name.** Each line in a check's context carries `item_name`.
- **App rights reach a Page and a Report.** An app's manifest can give its role a Page or a Report.
