# A gift card for a big spend, spendable after a waiting period

A retailer wants a sale over a set amount to earn the customer a gift card. The card is the retailer's iVendNext gift card, and the customer can spend it only after a waiting period. (24 hours is common, so the customer cannot buy, earn and spend in one visit.) This recipe builds it as **an outside app that reads the event feed** and keeps every change of value in the retailer's gift card records. It is for an iVendNext developer who has made an outside app before ([the event feed](event_feed.md)).

**Reference implementation:** `samples/s25_gift_on_spend/` (*Gift card on spend*).

**When to use it.** Use it for any reward of stored value that the retailer's gift cards can carry: a card for a spend over a threshold, or one card for each full threshold, that the customer can spend after a wait. The card is **not on that sale's receipt**: it is made after the sale books. If the retailer wants the card in the sale itself (a promotion that gives a gift card), that is the retailer's promotion; today iVendNext POS shows such a reward as *earned, complete at the register* rather than issuing it.

**Who needs a licence** for *Gift card on spend*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for the managers who set it up. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Read the sales from the feed** ([recipe](event_feed.md)): iVendNext's feed registration follows **POS Invoice**; your service acts on `sale.booked`, `return.booked` and `sale.cancelled`, reads each sale over the API, and marks the event done. Every other event is marked done unread.
2. **Name each card before you make it.** Your manifest's record type `<PREFIX> Card` takes its name from the sale and the card's position (`"autoname": "field:card_key"`, the key `S1:1`). Write it **first**, with the card's number, value, item and waiting period. iVendNext refuses a second record with that name, so a replayed event or a crash never earns a second card.
3. **Make the gift card at a balance of 0.** Insert the engine's **Gift Card** with your number (16 digits, from a secure random source, never one the retailer already has), the retailer's gift card item, its total = the card's value, and its balance = **0**. The till and the engine refuse a card with nothing on it, so nobody can spend it during the waiting period.
4. **Release it** after the waiting period, with a Gift Card Balance. Submit the engine's **Gift Card Balance** for the card with its value: on submit it sets the card's balance and writes a comment on the card, and the retailer's *Gift Card Ledger* report lists it. ⚠ It **sets** the balance; it does not add. Release only a card that has no submitted Gift Card Balance yet and a balance of exactly 0; anything else goes to iVendNext to decide.
5. **Read the sale again** before every release. If the sale was canceled since, or returned below the amount that earned this card, void the card instead. Decide from the sale and every return booked against it **now**, never from the order the events arrived in: a failed event is retried after later ones.
6. **Void the cards that are no longer earned** after a cancellation or a return. A card still waiting is simply never released. A released card still at its full value, and never used at the till (the till's *redeemed* test, `/api/method/ivendnext_mpos.api.v1.get_gift_card_status`, from POS build 2.0.0.654; before it, `ivendnext_pos.api.pos_invoice.get_gift_card_status`), is set to 0 by a Gift Card Balance of 0. A card already used keeps its balance and goes to iVendNext to decide: never take back what a customer has spent.
7. **Refuse an item that turns into money.** Some gift card items could turn into money. A rechargeable card would let a void take money the customer paid in. A cash-back card pays the promotion out as cash. A store-credit card belongs to returns. Check the item's flags before you issue.
8. **Tell staff.** List each card under the customer and the sale (Connections links in the manifest). On a site at POS build 2.1.0.782 or later, answer the extension point `earn` ([the earn page](../contracts/pages/earn.md)): the till asks once after the sale is booked and prints your line after Pay and on the receipt (*You earned 1 gift card, KES 500.00.*, or *Spend KES 1,200.00 more for one.*). Judge it with the same rule the card is made by, and make nothing in the answer; S25's service does it, once its `earn` row is added (its README, *Say it at the till*). Keep the footer line on a register that prints at once or sells offline: that paper is printed before the answer. On an older site, tell the retailer to add a line with the rule to each register's *Receipt Footer* on its POS Profile (*Spend 5,000 or more in one sale, on your name: a 250 gift card, usable the next day.*). The kit has no way yet to send the number to the customer: an e-mail needs the product to give the framework's e-mail call an iVendNext name, and a message needs a gateway.

### Settings

The settings are one record of your type `<PREFIX> Settings`, named `Default`. The retailer edits it in Desk, and the service reads it at every pass. It has these fields: enabled, the currency, the threshold, each card's value, the gift card item, the cards per sale, the waiting period in hours (*Hold before the card can be spent (hours)*), and the walk-in customers and customer groups that never earn. From POS build 2.0.0.654 a manifest may declare a single settings record (`"issingle": 1`, one record with no list, [chapter 7](../guide/07_manifests.md)); S25 keeps a record named `Default` so that it installs on an older site too.

### Earned gift cards

One record per card, listed under the customer and the sale: its state (*Issuing*, *Held*, *Released*, *Voided*, *Review*), its number and gift card, its value, the threshold and waiting period it was earned under, when it can be spent (the retailer's time), the Gift Card Balance that released it and the one that set it to 0, and a note when the retailer must decide.

## What iVendNext needs from you

- **The role's rights:** read on POS Invoice, Customer and Item; read and create on Gift Card; read, create and submit on Gift Card Balance ([the integration user recipe](integration_user.md)). Tell the retailer so, and say what they reach: the key can make a gift card and set the balance of **any** gift card in the retailer's iVendNext.
- **The order of the setup:** the feed is on from the install, so a sale booked before the retailer switches the app on in its settings earns nothing; for a hosted service, the site hands the service the key of the app's user itself, after the install or an update. (Use *Connect again* only if the site could not reach the app, or a key was lost or changed.) List the service's address in `allowed_urls`: the site connects only to ONE `*.ivendnext.app` address listed there (CitiXsys hosting). The site does not connect a service on your domain: that service takes the retailer's key manually.
- **What each card costs them.** No sale credits the retailer's gift card account when a card is issued, so when it is spent the gift card payment method's account is debited for value the retailer gave away. They book it as a promotion.
- **What leaves the retailer's iVendNext:** your service reads sales, returns, customers and the gift card item, and writes gift cards and their balances. Never write *nothing leaves your iVendNext* on such an app's card.
- **The bounds:** the card is not on that sale's receipt; a return without the receipt names no sale, so it voids nothing; the waiting period runs from the card's issue.

## When your service is down, and when the till is offline

Nothing at the till waits for your service: the sale books as before. The feed keeps the events, so the cards are issued when your service is back, and the waiting period runs from then. A sale rung offline reaches the feed when the till syncs.

## Technical notes

- **Spend** in the sample: the sale's grand total, less its gift card lines (`transaction_mode` *Gift Certificate*, *Gift Certificate Recharge*, *Gift Certificate Cashback*) at what each added to the grand total (its `net_amount`, after a sale discount, plus the tax the sale's tax rows put on it), less what a gift card, store credit, a partner's wallet, loyalty points or the customer's account (*On Account*) paid, and less the goods' share of a tender discount (a write-off; the grand total keeps it; the share on the gift card lines, `custom_tender_discount_apportioned`, is not taken off twice); every other line keeps its sign, so an exchange's *Item Return* line counts against it. A return (its lines are *Sale Return*) takes off what it refunded: its whole value, less its share of a tender discount. A layaway, order or quotation earns nothing (a sale's `transaction_mode` other than *Sale*).
- **Many retailers:** /health counts a pass only when the store that lists the retailers answered and no retailer was stuck, so a hung service is restarted.
- **The waiting period's clock** is your service's clock (UTC), written on the card when it is issued. The card also shows *spendable from* in the retailer's time (its creation time plus the waiting period).

### What was proven where

- **Laptop:** the sample's tests and canaries (`samples/s25_gift_on_spend/tests/`).
- **Our test bench** (the service in its one-retailer form): sales rung at the till, a card refused at the till during its waiting period, released and spent at the till, cards voided by a cancellation and by a return at the till, and the uninstall leaving the schema as found.
