# S25: Gift card on spend

This app gives a customer a gift card when their sale, or their order once it is handed over and paid, reaches the retailer's threshold. Within a minute of the sale, the app gives them one of the retailer's gift cards, made from the retailer's gift card item, for the value that the retailer chose. The customer can spend the card at the till, like any other gift card, after a hold of 24 hours by default. Nothing changes for the cashier, who rings the sale as before. Staff see each card in Desk under the customer or the sale, in *Gift cards*.

**Industries:** Fashion and footwear, Pharmacy

## Start from it

```bash
ivn new acme_gift --from s25
```

## What to change

What a partner usually changes:

- **The rules:** `service/gcs.py` (what a sale earns and when a card is released or voided), `service/sales.py` (what an order's invoices came to) and `service/cards.py` (the card's life).
- **The settings:** the fields of `PP GCS Settings` in `manifest.json` (`threshold`, `card_value`, `card_item`, `max_cards_per_sale`, `hold_hours`, `walk_in_customers`, `excluded_customer_groups`).
- **How the customer learns the number:** nothing sends it yet; add the message in `service/worker.py`.
- **The till's words:** `service/earn.py`.
- **The app's id:** `IVN_LIBRARY_APP` in `app.json`.
- **Your address:** `allowed_urls` in `manifest.json` names `https://gcs.partner.example`, where the site connects your service after the install; write your address. When CitiXsys hosts the app, My apps writes the hosted address for you.

More: the [recipe](../../recipes/gift_card_on_spend.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the managers who set it up.

**The customer sets:** the threshold, each card's value, the gift card item (not rechargeable, not paid out as cash, not store credit), how many hours a new card waits before it can be spent, and the customer groups that never earn a card.

**The app's role needs:** nothing from the retailer's administrator. The install makes the role *PP GCS Integration* and a user for the app, and gives the role **read on POS Invoice**, the record type the feed follows. The manifest's `role_rights` give the rest: read on Customer, Item, Sales Invoice (an order counts by its invoices) and Warehouse (each store's walk-in customer, who earns nothing), read and create on Gift Card, and read, create and submit on Gift Card Balance. **Needs POS build `2.1.0.691` or later:** on an earlier site, the install warns that `role_rights` is unknown and skips it. It then gives the feed's user no read right, so the events wait. The service's log names the record type that the site refused to let it read (`ivn logs`) ([What goes where](../../guide/07_manifests.md#what-goes-where)).

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- In Desk, open *Gift card on spend settings*, make the record `Default`, tick *Enabled (sales earn cards)*, and set the currency, *Spend that earns a card*, *Value of each card* and *Gift card item*.
- Tell the customer at every till: on the till's POS Profile, in *Receipt Footer*, add a line with the rule, such as *Spend 5,000 or more in one sale, on your name: a 250 gift card, usable the next day.* The till does not say whether a sale earned a card, because the app makes the card from the sale after the sale is booked. So the receipt carries the rule. On a site at release 27.1.0 or later, see *Say it at the till* instead.
- Ring a sale over that spend for a named customer, not the walk-in. Within about a minute the card shows under the sale's *Gift cards* in Desk.
- Close the till day when you are done.

## An order

An order earns nothing while it waits. It earns once, on the order as first booked, when its goods have left and are paid for:

- **handed over at the till:** within about a minute of the hand-over;
- **delivered by the back office or on iVendNext Handheld:** the night after the delivery is billed and paid, in the first pass after 02:00 UTC. The service looks three days back, so if it was down for longer, give those cards by hand.

The till says nothing at a hand-over. Staff find the card in Desk, in the *Gift cards* of the order as first booked: a change at the till books a new order beside it.

It counts by its Sales Invoices: what they come to, less what is still owed on them, less what was paid with a gift card, store credit or loyalty points, on the order, at a hand-over or by a payment of its own. Several visits add up. Goods brought back, at the till or with a credit note in Desk, come off, and a card that the order no longer earns is voided like a sale's. An invoice that bills several orders counts for each by its lines. A layaway is an order that is paid in parts, so it earns when its goods are picked up.

A delivery that nobody bills earns nothing. A held card is judged again when its waiting period ends, so a bill that the back office cancels and corrects meanwhile costs the customer nothing.

## An exchange

An exchange made from its receipt counts as one purchase with the first sale: the cards follow what the customer paid in the end. The till books it as two documents, a return on store credit and a new sale paid with that credit, and nothing on the new sale names the first one. So the service follows the money: the store-credit card that the new sale was paid with, the return that put the money there, and the sale that the return is against (`sales.swapped_from`, `sales.in_the_end`).

| The customer | The card |
|---|---|
| swaps a jacket for another size at the same price | stays, with its number, and no second one is made |
| swaps for something dearer | stays; a sale that was under the threshold and is now over it earns its card |
| swaps for something cheaper | stays while what was paid in the end reaches the threshold, else it is voided |
| brings the new goods back too | is judged again, on the first sale |

- The card belongs to the first sale, and stands in Desk under that sale's *Gift cards*.
- The return may be read before the new sale is booked. It then takes the card, and the new sale gives the same card back (`cards.give_back`).
- The same holds when the cashier returns the goods for store credit and rings the new ones as a sale of their own with it, for the same customer, within 24 hours of the return. Store credit spent later is shopping: it earns nothing, and what is paid beside it counts by itself.
- Goods of two receipts brought back for one new sale: the new sale counts with the receipt that came back last, and the other card is judged on its return alone.
- New goods that are ordered with the store credit, and not handed over, are an order: the return counts, and the part of the order that store credit paid earns nothing.
- Store credit that the cashier puts on a card the customer already had is not followed: its new sale counts as shopping.
- The line at the till (*Say it at the till*, below) says nothing on an exchange, also when a dearer swap has just earned a card.
- A swap never earns what the first sale did not: when the first sale reached the threshold but was rung before the app was switched on, the new sale counts by itself.
- Goods brought back without a receipt, in the same basket as the new ones, count against that sale, as before.

## A sale to nobody

A sale with no customer on it goes to the store's walk-in customer: the *Cash Customer* on the store's Warehouse. The till uses no other. The service reads that field and nothing else of a Warehouse, and makes no card for such a sale, because nobody could claim it. In the settings, name only another customer that stands for nobody (*Other walk-in customers*).

Before 1.3.0 the service knew only the customers named in the settings. A card that it made for an anonymous sale stays as it is.

## What leaves the retailer's iVendNext

The service asks for the fields that its rules use, never for a whole record: of a sale, its amounts, its lines' amounts, how it was paid (with the number of a gift card or store credit it was paid with, and the return that put the money on that card), and the customer's name (which it writes on the gift card) and customer group; of an order's invoice, its amounts and the order it bills, and nothing of the customer; of the gift card item, its gift card settings; of a Warehouse, its *Cash Customer*. A customer's phone, e-mail and address, and an item's cost, suppliers and customers' own codes, never reach it.

## Say it at the till (release 27.1.0 or later)

The service already answers the extension point `earn` ([the earn page](../../contracts/pages/earn.md)): after a sale is booked, the till asks it once and shows the answer on the screen after Pay, under the change due, and in the receipt's footer: *Gift card: You earned 1 gift card, KES 500.00.* and *Gift card: Usable after 24 hours.*, or *Gift card: Spend KES 1,200.00 more for one.*, or, for a sale with no customer, the till's anonymous customer or one of the *Other walk-in customers*, *Gift card: No gift card: no customer on this sale.* It judges the sale by the rule the card is made by, read from the retailer's site, and makes nothing: the card still comes from the feed. If the app is switched off, or the sale is in another currency or an excluded customer group, no line prints.

The manifest does not ask for it yet, because a site before release 27.1.0 refuses the whole install of a manifest that names `earn`. On a site at release 27.1.0 or later, add an `extension_subscriptions` list holding this row, add `https://gcs.partner.example/ivendnext/earn` to `allowed_urls`, change the description's last sentence to say the till now says it, and raise the manifest's version:

```json
{"key": "earn", "point": "earn", "label": "Gift card", "endpoint_url": "https://gcs.partner.example/ivendnext/earn", "timeout_seconds": 5}
```

If you run the service yourself, it checks the call with the secret the install or the update gives that row: set it as `PP_EARN_SECRET`. A hosted copy is handed it at connect. To see it, ring a sale for a named customer: the line shows on the screen after Pay and prints in the receipt footer. With the line at the till the receipt-footer rule is optional; keep it on a register that prints the receipt at once or sells offline, because that paper is printed before the answer and lacks the line (a reprint carries it).

## Versions

### Manifest 0.3.1

- **A box that found nothing is gone from the list of earned cards.** *Sale that earned it* stood above the list as a Link, so it asked for a right on *POS Invoice*. A site made new on release 26.12.0 gives *Sales Manager* none: the box offered no sale, left every card on the list and said nothing. The card is named by its sale, so typing the end of the sale's number in the **ID** box finds it. `in_standard_filter` is written as 0, because an update keeps a property that the new version leaves out.
- The manifest alone: the service is unchanged, and no new right is needed.

### 1.4.0

- **An exchange made from its receipt keeps the card.** A size swap at the same price voided it, because the service took the return off the first sale and did not count what store credit paid on the new one. The first sale, its return and the new sale now count as one purchase (*An exchange*, above). An order's goods are the same.
- **Loyalty points given back on a return are not taken off twice.** What points paid never counted towards the threshold, so the part of a return that goes back as points no longer lowers it.
- Cards that an earlier version voided stay voided, unless the same purchase is exchanged again. To give one back, make a *Gift Card Balance* in Desk with the card's number and its value. The app does not take such a card back again when the goods are returned later.
- The service alone: in a copy, take `service/` and `tests/` again. The manifest is unchanged, and no new right is needed.

### 1.3.1

- **The test call says when the site refuses the app's key.** The till's line after payment was missing, and the test of its service still passed. It now reads the record types that the line reads (`readable` in `service/app.py`), asked for a record that is not there, and answers 403 when the site refuses. On your own server, correct the site's key in your settings. A *Read* on Item taken away does not show. Nothing else the service answers has changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/contracts`. The manifest is unchanged.

### 1.3.0

- **An order earns a gift card.** Until now no order did, whatever it came to, whoever delivered it (since 1.0.0). It now earns once its goods have left and are paid for, by its invoices (*An order*). The first night after the update looks three days back.
- **A customer's phone, e-mail and address, and an item's cost, suppliers and customers' own codes, stay in the retailer's iVendNext.** The service read each sale and the gift card item whole (since 1.0.0). It used a few fields of them and kept none of the rest. It now asks for those fields by name. What a sale earns does not change.
- **One card that iVendNext refuses to save stops no other.** A card whose sale had been deleted could not be saved, and from then on no later card of that retailer was released (since 1.0.0). Each card is now taken alone, the refused one is tried again at each pass, and the service's log says how many were refused.
- **An anonymous sale earns no card, named in the settings or not.** The service reads each store's *Cash Customer* on its Warehouse. Until now such a sale over the threshold made a card that nobody could claim, unless the retailer had typed that customer in the settings (since 1.0.0). Cards already made stay as they are.
- **The app's role reads Sales Invoice and Warehouse.** Both rights are new, so the retailer agrees to them once, at the update. On a site that has not been updated an order earns nothing and the settings' list decides who is a walk-in, as before. Manifest 0.3.0.
- `app.json` gives the function 900 seconds a call, not 120: a chain's night of orders needs them.
- `service/gcs.py` reads a gift card's tax from the sale's own tax table alone, where release 26.12.0 and later keep it.

### 1.2.6

- Answers the extension point `earn` at `/ivendnext/earn` (*Say it at the till*). Manifest unchanged (0.2.3): add the `earn` row on a site at release 27.1.0 or later.

### 1.2.5

- The install text and *Try it at the till* tell the retailer to add a line with the rule to each till's receipt footer. On the Kenyan pharmacy walk, a customer asked *Do I get the gift card?*, and nothing at the till answered. A walk-in customer still earns no card (the retailer's *Walk-in customers* setting). The service is unchanged. Manifest 0.2.3.

### 1.2.4

- *Try it at the till* says what to fill in *Gift card on spend settings* before the first sale earns a card, and where the card shows; *What to change* says that `allowed_urls` names the sample's address, for you to replace with yours. Words only; no service or manifest changes.

### 1.2.3

- Desk shows plain names (Gift card on spend settings, Earned gift card) through the manifest's `translations` block, so a search for *gift card* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.2.

### 1.2.2

- Manifest 0.2.1: the *Spendable from* field says *your site's time*, not *the shop's*. Words only.

### 1.2.1

- When a customer buys a gift card in a sale, the app takes the card out of the sale's spend at what it added to the sale. That is after a sale discount, with the tax on its line, and with its share of a tender discount (the same value of the goods as S22's cash back). Before, a taxed card's tax counted towards the threshold, and it stayed after the goods came back.

### 1.2.0

- The role's rights beyond the feed's read move into the manifest (`role_rights`): the install gives the feed's user its reads, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.1.0

- We host it on a schedule as a function, paid per call, instead of an always-on container.
- The app treats a cut-short answer from a retailer's site as an unknown outcome, like a site that cannot be reached, and does not crash.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 1.0.0

- First version in the kit: a sale over the retailer's threshold earns a gift card, which the customer can spend after a hold.
- The app keeps its notes in a writable /scratch folder on CitiXsys hosting.
