# What's new for developers

One entry for each iVendNext POS release train, newest first, named by the build the train landed on: what you can now do, or meet differently, in an app you build. A build that changes nothing you call, check or install says so. The contract pages in this kit are copies taken at the newest build listed here; the [roadmap](roadmap.md) says what we build next.

A build number names the POS app's version: *Build 2.1.0.726* is version 2.1.0.726. An app that needs a feature names the build it first appeared in.

## Build 2.1.0.779 · 7 December

- **Your update no longer overwrites a workflow an administrator changed.** If she changed your package's workflow in the Workflow Builder, your next version leaves it as she left it, and the update's screen tells her what your new version would have changed, for her to add in the Builder; if she deleted it, it stays deleted and the update goes on. A webhook she deleted behaves the same way: it stays deleted and the update goes on, as a page and a field rule already did. Code that expected an update to put your workflow or webhook back must not. (The *update* section of the package install page, copied at this build, still describes the earlier rule, that an update writes a workflow whole; this entry is the newer one.)
- **A workflow in your package can carry its picture.** A workflow in `workflows` may carry `workflow_data`, the Workflow Builder's layout as the Builder stores it (a list of boxes), with each state's `workflow_builder_id`, so it opens laid out. The checker refuses a layout that is not a list of boxes, one carrying script, and an arrow that names a box no state or step carries. v16's three switches (`enable_action_confirmation`, a step's `send_email_to_creator`, a state's `send_email`) are written only where the site's record type has the field. The accepted manifest sample `20_a_workflow_that_opens_laid_out` (in `contracts/extension_contracts/samples/package_manifest/accepted/`) shows it.
- **A step of your workflow can act (v16).** A transition may carry `tasks`, each one thing: `{"webhook": "<one of your package's webhooks>"}`, told of that step alone after it is saved (the webhook's event is `workflow_transition` on the workflow's record type; a condition on it is refused, because the step never reads it: filter in your own service), or `{"task": "Apply the approved price"}`, which writes the request's `new_rate` for its `item` and `price_list` through the item price's own save, inside the step, so a refused price refuses the step. That task needs the fields `item`, `price_list` and `new_rate` on your request's record type; the new price must be above zero and the item must not be a style (an item with variants), or the step is refused. The price is written with the workflow's authority, so whoever may take the step sets the price, whatever their own Item Price rights: give that step only to the people who may change prices. Any other task name is refused, a script included. Two steps that leave one state by one action carry the same `tasks`. A site on v15 runs none, and a site moved from v15 to v16 does not gain a webhook your step names. The accepted manifest sample `21_a_step_that_acts` (same folder) shows it.
- **An install refuses, before anything is made, a workflow state that submits or cancels a record type that cannot be submitted.** On v16 the site's own check would refuse it partway through.
- **The install reads plainly for the administrator:** the consent says at its top where its tick is, the installed form's to-do (*Before each part works*) is its headline, the App library says *Loading* while it opens, and the install ends with a done message.
- Nothing else new for developers: the other changes in this build are CI and the till's own tests.

## Build 2.1.0.769 · 6 December

- **Your app's own user is made at `<app>@integration.example`.** An app installed from this build on makes its own user there (a fiscal reader's writers at `<key>.<app>@integration.example`), because the engine release that reaches retailers' sites in December refuses a new user at `@integration.invalid`. A user an earlier install made keeps `@integration.invalid`, and the till finds both. Read your app's user from `application_user`, never build the address; code that matches the old ending must accept either.
- **A customer can add your app from its file in one press:** *Add a partner's app from a file* on the App library page opens the package form with the paste box. Tell your customer to press it instead of looking for *Extension Packages*.
- **An installed app that adds a Desk page has an *Open* button** on its record, to the first page in your manifest's `workspaces`.
- **On v16 the App library has its own area on the iVendNext rail**, and your app's Desk page sits under it: a new install puts it there, and the next migrate moves an app installed earlier. The App library's module is now named *iVendNext App Library*. Point people to the App library, not the Admin rail.
- **On v16 a print template in your app cannot read the *Bank* record** through the till's record readers (from v16.62 *Bank* holds a password field); on v15 it still can, and Check warns about a direct read of *Bank* instead of refusing it.

## Build 2.1.0.767 · 5 December

- **An app that found the till by its title should find it by its app name.** The app's title (`app_title`, what Help → About and the app list show) is now *iVendNext POS app*; the app name, `ivendnext_mpos`, and the module name, *iVendNext mPOS*, are unchanged.
- **A return or exchange of an item that is not set *Returnable* and has no sale now raises a narrower refusal**, a kind of the same `ItemNeedsItsSaleError`, so an app that catches that error inside the till keeps catching it, and code that reads the error's name from an API answer should accept `ItemNotReturnableError` as well; its words name a manager and the item's *Returnable* box.
- **The refund chooser refuses a card-terminal payment method** (a *Payment Gateway* type) on its row, with *Refund it on the card machine, then choose Card.*; Payments Core's own refusal at submit is unchanged.
- Nothing else new for developers: the till's password form signs in through its own door (`ivendnext_mpos.api.associate_auth.password_login`), which is the till's, not an API for an app; an app keeps signing in as it did.

## Build 2.1.0.756 · 4 December

- **On an order put on a *Store Pickup* Fulfillment Plan, the plan row's address is now the customer's own** (the store's only when the customer has none), so a Delivery made from it carries her address as ship-to. An app that read a pickup row's address as the store's should read the store from the order's `set_warehouse` instead. On a sale's collect-later line the row carries no address and the Delivery keeps the sale's own ship-to. The till's screens still show the store's street.
- **Two refusal sentences on an order's plan were reworded** (*This plan can't go on this order.* and *A delivery order keeps a delivery plan. Pick another delivery plan.*). An app that matched the old words should match the error type, `OrderPlanModeError`.

## Build 2.1.0.751 · 4 December

- **A payer service's `claim_ref` longer than 30 characters is shortened where a person reads it.** The till's payer line and the receipt show *…* and its last 8 characters; the sale's record, iVendNext Desk and a bill-back keep it whole, so nothing a payer service sends or reads changes. Make the end of a long code the part that tells two claims apart (the payer page says so).
- **A Fulfillment Plan of mode *Store Pickup* that a retailer or your app sets up now also serves orders, not only same-day sales:** an order put on it takes a deposit and its balance at collection, and the seeded receipt reads *Balance at collection*.

## Build 2.1.0.750 · 4 December

Nothing new for developers: no extension page, contract, check or `v1` read changed. A set's capture words and the lot box's *Back to the basket* changed the till's own screens only.

## Build 2.1.0.749 · 4 December

- **A partner check's question can name its own two buttons.** An `ask` answer may carry `buttons`, `{"yes": "…", "no": "…"}`, each plain text of 1 to 30 characters: the till shows your two words in place of *Yes* and *No*; `yes` goes on and `no` goes back to the basket, as before. It rides only `ask`, online and from an offline module. Leave it out and the till asks *Yes* / *No*. A till before this build does not know the field and refuses the whole answer, so your down answer applies: send it only to build 2.1.0.749 and later.
- **A capture service's answer on customer select can carry values for the lines already rung**, named by item: `allow` or `notice` with `line_attributes` rows of `{"item_code", "name", "value"}` (1 to 10, a name once for each item). When the cashier puts the customer on after ringing the items (a dose from the patient's prescription for a medicine rung first), the Sell screen lists the values, and *Add with these details* fills only the rung lines of that item whose value is still empty; one the cashier typed stays. The request carries no lines: name items, never lines.
- **A scan or quantity capture's item field can name any number of items.** The save no longer refuses a field set on more than 2,000 items. Online every item it names is asked about; offline the till carries the first 2,000 by item code, and an item past those goes on offline unasked and unflagged, even under `refuse`.
- **The cashier now reads a payer service's message for a line it leaves uncovered.** A `cover` answer with a line `covered: false`, `payer_share_minor` 0, its `reason` and `message` keeps that line on the sale as the customer's, as before; from this build the split names that line under your leg, with your message (or *Customer pays* when you send none), and the payer page says plainly that you may answer so instead of refusing a line the plan's list does not carry. A plan with `no_partial_refund` now counts only the lines it paid a share of: a return that takes any of them takes all of them, whole, and a line you paid nothing of comes back alone (*"A sale ⟨payer⟩ paid part of is returned whole: return every line it paid for."*).
- **A register count is numbered and names who counted.** A *Retail Register Count* made from this build is named `REG-COUNT-⟨year⟩-⟨number⟩` (counts made before keep their names), its *Kind* field reads *Count type* (the field is still `count_kind`), and a new read-only field, *Counted by* (`counted_by`), names who last saved what it counts.
- Nothing else new for developers: the till's open and sign-in, Setup, *Me* and Home, the lot box's words, the set warning, the deposit order's date and *Change the order* changed the till's own screens and reads only.

## Build 2.1.0.748 · 3 December

- **A receipt print format of your own can print the coupons a sale used and a payment's reference.** Two new print helpers, beside the ones the seeded receipt already uses: `coupons_used(doc)` (a row of `code` and `amount` for each coupon: its code and the money it took off; none on a return) and `payment_reference(p)` (a cheque's number, as *Cheque number*, or a reference such as a mobile-money code, in the store's own words for that box, else *Transaction number*; empty where a payment has none). The stored *mPOS Receipt* is reseeded to print them, and a delivery visit's payment reference; a receipt format of your own is not touched.
- **A register book's app can ship a purchaser's slip:** a print format on POS Invoice named `⟨prefix⟩ ⟨data set⟩ ⟨book⟩ slip till`. The till's receipt screen offers it after an online sale that wrote a line in the book, to anyone who may read the book's lines; a sale taken offline has none at the till.
- **A register book's `required` columns that a till sale detail fills are asked at Pay**, on one sheet naming the book (*Save and pay*, *Pay without them*). A missing detail never stops the sale: a sale paid without them writes its line flagged, as before.
- **A register count's *Register store* is picked from the book's own register stores**, on the count and in the book's *Print book*, *Official book page* and *Erase persons' details* dialogs, and the form shows each row's balance before it is saved. The field's type is now *Autocomplete* (it was *Data*); the value is still the store's name.
- **`receipt_tax_detail` leaves out a rate line that reads 0.00** before it counts the lines, so a sale left with one rate line (an exempt sale's three 0.00 lines, or one taxed rate beside a 0.00 one) gets no list and prints the single *Tax* line; a print format that prints per-rate tax from it needs no change.
- Nothing else new for developers: offline prices, points, on account, Discounts, lots and markdowns, Returns, End of day and Start the day changed the till's own screens and reads only.

## Build 2.1.0.742 · 30 November

- **A sale in another currency than its price list carries converted line prices.** At a store selling in another currency than its price list, each line's price is the list's price converted into the sale's money (the list price × the list's rate ÷ the sale's rate, as the back office converts it), online and in a sale taken offline and sent later. An app that reads a line's price or its base figure reads the converted price, not the list's own number or 0.00.
- **A round-up taken from the basket's quick Cash or Card key is booked as one taken at Pay:** the same *Round-up* journal entry beside the sale, so an app that reads round-ups needs no change.
- Nothing else new for developers: the other changes in this build are on the till's own screens.

## Build 2.1.0.738 · 28 November

- **A split payment can carry the round-up.** A split payment's last cash, card or *Custom* payment may carry the customer's round-up for a charity (a split a third-party payer pays part of takes none): that payment's own amount, sent to the card machine or on the bank's slip, includes it, and it is booked as the same *Round-up* journal entry as at Pay; on a *Custom* payment, such as a room charge, it is booked from that payment's own account. An app that reads a split sale's payments finds the round-up on exactly one of them.
- Nothing else new for developers: editing a saved quote changed the till's own screen only.

## Build 2.1.0.737 · 28 November

- **A sale can carry a round-up for a charity beside its tip**, where the POS Profile ticks *Offer a Round-up at Pay*, at a till selling in the company's currency. The sale stays the bill; the round-up is its own journal entry to the account set on the POS Profile. The sale's round-up figure is the POS Invoice field `custom_mpos_roundup_amount`, which an app can read, and it is never inside the sale's total, tax, promotions or loyalty.
- Nothing else new for developers: the day's close screens now show a payment method's round-ups beside its tips, and at a store selling in another currency than its company's, its count grids and shortfall show the store's own currency sign.

## Build 2.1.0.734 · 28 November

- **A till sale's exchange rates are the ones the engine settles.** A sale the till prices leaves both of its exchange rates to the engine, so an app that reads a till sale's rate reads the one set for the sale's price list and currency, as in Desk, including for a customer on their own price list in another currency.
- **A new site's *iVendNext POS* shortcut opens the till.** On a fresh site, unless it keeps the classic POS interface, the shortcut on the Retail workspace opens the till from the install itself, so cashiers on a partner's sandbox or a new customer's site land on the till on day one.

## Build 2.1.0.732 · 26 November

- **An installed app's own user keeps its API key when it is saved again**, as when a retailer opens a new store or a demo pack refreshes its apps, so an app hosted outside the site keeps calling it. On a site where an app had already stopped, press **Connect again** once on that app's package in Desk, or install it again. The install's own key now leaves that user as Desk's *Generate Keys* does.

## Build 2.1.0.728 · 23 November

- **Check refuses two save rules before the install does.** A `required_when` rule with no condition or more than three, and a `derived` rule that writes a booked sale's standard field, a total of rows or days between into a standard field (or into a field of your own record type), or a field a total is computed from, are refused at Check, in the save's own words for most cases, so you learn at Check what used to surface on the retailer's install day. A label in a manifest that is not text no longer stops Check with a server error.
- **The manifest's published schema names `field_rules`, `scan_sources` and `label_layouts`.** The schema no longer lacks three keys that Check already accepted.
- **An app that follows a feed only to get its own user can mark the feed `"reads_events": false`.** For an app that reads its records itself, the package's connection test (the one the hosting dashboard and `ivn try` read) then answers *Passed* for that feed instead of *Failed*, and `ivn try` ends on *Passed*. The samples that follow a feed only for their user carry the mark.
- **A Desk button's and a document check's consent list names its fields by their Desk labels**, so the retailer approving an install reads the names they know.
- **A document check's answer names the record type as Desk does**, so a partner reading a refused check sees the record type the retailer sees.

## Build 2.1.0.726 · 22 November

- **A refused install or update lists each refusal on its own line.** When an app's install, update, check, finish or connect-again is refused, the popup shows each refusal with where it is in your manifest (*where (name): reason*, the place in bold), the same list the package's *Refused because* shows. A manifest refused on several rows now shows which row each refusal is about. The server's answers are unchanged.
- **A payment method's discount shows on its button.** A store that sets a discount on a payment method sees it on the method's button on the Pay screen before the cashier picks it.

## Build 2.1.0.724 · 21 November

- **A return of the paid item of a buy-one-get-one.** The till no longer refuses it with *Return both together*; the engine's take-back handles it, shown as *Offer discount taken back*, on an engine that carries the take-back (the engine's development line today; the release customers run never raised the refusal and takes nothing back). A screen that caught that refusal by name meets the take-back instead.
- **An update of a payer app asks before it sends more.** The update lists the new information the payer's service will receive and asks the administrator once, so an app can add a field it sends to its service in an update. A payer service that was switched on keeps running under that agreement.
- **A field rule may name a theme.** A till field rule in your manifest may name a theme the same manifest creates; the theme is installed with the rule and removed with it.
- **A notification is listed under Desk.** The App library lists an app's in-app notification under Desk, not as a connection to an outside service.

## Build 2.1.0.721 · 20 November

- **The install list reads an app's own words.** The record types, the Desk page and the roles of an app read by the words its `translations` give them (the reader's language, else English), as Desk will name them once the app is in; its print layouts and event feeds read by the app's words too, while Desk itself shows those two by their stored names. *Show details* keeps the exact names.
- **A two-for-one's `promo_qty_milli` counts both units**, the paid one and the free one: 2000, not 1000.

## Build 2.1.0.718 · 17 November

Nothing new for developers: no extension page, contract, check or `v1` read changed.

No developer changelog was written for these two releases. What the kit's copies of the product's files hold at build 2.1.0.779 is the reference.

## Build 2.1.0.717 · 17 November

- **An app's install and update lists use Desk's own names** for fields and record types, and a Desk button whose service answers an error says so.
- **Removing an app that brought a receipt layout** empties the POS Profile layouts that named it (receipt, gift receipt, park slip, shift count, shift summary, X-report), so the store prints its own again; the install record's log names each store.
- **An app's report with no page size of its own opens at 2500 rows**, so its *Totals* row adds the whole result. The update gives installed reports the same, unless an administrator saved them by hand.
- **A new or updated app's event feed takes the very next sale**, and a removed app's feed stops at once, with no restart.
- **A partner's coupon check is asked when the coupon is applied**, so a coupon it refuses never shows as applied.
- **The customer display's closing push** names the booked sale's own screen (`mpos_screen`) and its receipt QR beside the engine's answer; a display reading only `screen` keeps the engine's behaviour.

## Build 2.1.0.714 · 16 November

- **An update reads in plain words.** The App library's installer writes each update's lines as *What changes, in plain words*, and a field rule's own words change in an update.
- **An app made from several samples keeps every sample's Desk words** when it is updated.
- **A Desk button whose words change in an update changes in place**, keyed by its record type and service; a second button on the same record type and service is kept.
- **A report's page size comes from your manifest:** 20, 100, 500 or 2500 rows. The checker refuses any other size.
- **The App library opens with every app shown**, and a card shows its version's notes from the library's changelog before and after an update.
- **A payer service's clearing account may be a Bank account**, the type the next platform release requires. Set an existing clearing account's type to Bank before that move.
- **A capture service is asked about an item the cashier picks at the sell screen**, as it is for a scanned item, while the till is online.

## Build 2.1.0.711 · 15 November

Nothing new for developers. It changes how the till settles a phone's points-sale return; no extension point, call or check moves.

## Build 2.1.0.709 · 15 November

- **The print checker's served list is shorter by six record types:** Lead Source, Closing Stock Balance, Homepage Section, Print Heading, SMS Log and Bank Account. The next platform release refuses to serve them to a print, so a partner print that reads one is now warned on today's release instead of passing, and would be refused on the next.
- **A partner key keeps working on the next platform release.** The app's own permission checks for the partner feed, the extension point, partner fulfilment and item availability answer the same on today's release and the next; nothing you call changes.

## Build 2.1.0.706 · 14 November

- **`get_item_details` is answered by the app and takes `args` on every release**, as the kit teaches. It hands the call on to iVendNext's own line pricer, whose checks run as before; its whitelist, guest rule and HTTP methods are unchanged. On the next platform release a call that sends `args` keeps working only through this name.
- **Three pages name Desk at `/app` and at `/desk`:** *Installing a manifest*, *Partner page* and *Station ticket*. A release that serves Desk at `/desk` sends `/app/…` on to it with its query; a call that carries a key should use the address it means and never follow a redirect with the key.
- **One patch clears a stamp on older lines.** Lines a sale or order sent from another store, booked before the previous release, no longer carry the selling store's sale type: you find such a line at the store the goods leave from.

## Build 2.1.0.702 · 13 November

- **The stored *mPOS Receipt* print format is reseeded** where prices include tax: the sale's charges and the delivery fee print under SubTotal and above *Tax (incl.)*, before their tax. Where tax is on top the format is unchanged. A format edited at any of the six reseeded places is left as it is (named in the Error Log), and your own copy of the format is never touched: compare it with the new seed if it should read the same.
- **Five of our fields carry *Print Hide*:** on Delivery Note `custom_mpos_pickup_handed_by` and `custom_mpos_pickup_handed_at`, on POS Closing Entry Detail `custom_mpos_counted`, on POS Opening Entry `custom_origin_channel` and `custom_mpos_drawered_open`. A print format that names one directly still prints it; the standard print no longer does.
- **A planned sale line sent from another store** no longer carries a sale type stamped for the selling store: its fulfilment mode, store and ship-to fields are cleared. A partner reading the board or the fulfilment rows finds the line at the store the goods leave from.
- The receipt change needs the engine's next release: the release customers run today does not carry the method it uses yet.

## Build 2.1.0.701 · 12 November

- **A capture service can be installed beside another switched-on capture service that answers the same event.** The install finishes with the new service switched off and consent recorded, and the package's to-do names the other service and says what to do: give each its own POS Profiles in *Only for these POS Profiles*, then tick *Enabled*. Before, the install stopped with *already answers*.

## Build 2.1.0.700 · 11 November

- **A package can be previewed.** `preview` answers as `check` does and keeps no record on the site; then `check` and install as before.

## Build 2.1.0.699 · 10 November

Nothing new for developers. The release changes the till's own screens and our own checks.

## Build 2.1.0.698 · 10 November

- **A price checker reads a weighed label.** `price_check` reads a price-and-weight label the way the till does: it prices the item the label names for one unit and returns the label's own price and weight beside that price, so a kiosk can show them. A plain barcode answers as before.
- **A payer service's to-do line clears.** The line in *Before each part works* goes away once the service is switched on and has its consent, and comes back if either is undone.
- **A partner capture knows the sale it is scanning into.** On a sale's first scan, `scan_context.sale_ref` carries the reference the sale's first line will take; before, it was empty.

## Build 2.1.0.697 · 10 November

- **Many list prices in one call.** A `v1` read returns many items' list prices at once; an item sold in a pack is priced in its pack.
- **A check sees each line's item name.** Each line in a check's context carries `item_name`.
- **App rights reach a Page and a Report.** An app's manifest can give its role a Page or a Report.
