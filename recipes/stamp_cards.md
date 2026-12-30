# Stamp cards: collect over weeks, swap for a reward

A stamp card rewards a customer who keeps coming back. The customer gets a stamp for each 20.00 spent in one sale, and at 6, 8 or 11 stamps swaps them for a reward: half price on a cream, 10 off. A retailer that runs one outside iVendNext keeps paper cards, or a second system that never hears of a return.

This recipe builds one on what the retailer's iVendNext already has. The customer's till sales are the stamps, and the retailer's own coupon is the reward. Your service adds up and answers; it keeps nothing. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s97_stamp_cards/` (*Stamp cards*).

**When to use it.** Customers are named on their sales, a campaign counts what one of them buys over weeks, and the reward is a price the retailer can already give with a coupon. When a retailer has no other loyalty program and any amount may be spent as money, set up iVendNext Loyalty instead: a plan with an end date and a fixed expiry needs no app. When one sale earns a voucher for the next visit, a promotion gives it by set-up.

**It needs release 27.1.0,** because the manifest names the extension point `earn`. A site on 26.12.0 refuses the whole install and keeps nothing.

**Who needs a licence** for *Stamp cards*: the app itself needs none. A Desk user for whoever makes campaigns or opens a card; cashiers need nothing beyond their till; customers need none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Why it keeps no stamps

A ledger of stamps goes wrong in quiet ways: a message read twice, a return that was missed, an order counted again when it was changed. So S97 has none. A card is a sum over the customer's own POS Invoices, worked out when the cashier presses the key, when a reward is entered, after each sale, and when the customer opens their page. One customer in one campaign is tens of documents, a few hundred for a daily shopper.

What it gives up: a count of stamps for the whole chain at any moment. The cards in Desk are as of their last look, and each says when that was.

## The campaign

One record the retailer makes in Desk, *Stamp campaign*: its days, what one stamp takes, which goods count, which tills and customer groups take part, and the steps. Each step links to a **Coupon** the retailer made.

- **A workflow, not a tick.** *Draft*, *Running*, *Paused*. Each state writes one tick, *Giving stamps*, through its **Update Field**, and the service reads the tick. It never reads a state's name, so a state the retailer adds before *Running* gives nothing until they say it does ([approvals](approvals.md)).
- **What a stamp is worth is held while it runs.** Every card is worked out from it back to the first day, so one stray edit would change every customer's stamps. The form shows those fields read only while *Giving stamps* is ticked (`read_only_depends_on`), so nobody types first and is refused after, and a `locked_in_state` save rule holds them on every other door, all but the steps (next line). **Pause**, correct, **Resume** is the way to change it on purpose. The last days, the tills and the groups stay open.
- **Never lock a field the site fills itself.** Each step shows its coupon's code (`fetch_from`), so the steps are held by the form and are not on the save rule: a code changed on the coupon would change the locked table at the next save, and the save that pauses the campaign would be refused. What that gives up: an import or an API call, by someone who may pause the campaign anyway, can change the steps while it runs.
- **Say what comes next where the person is.** After **Save** the form stays where it was scrolled to. The line that says *not running yet* stands at the top and at the end, each with a `depends_on` that reads the tick, so a step the retailer adds shows it too.
- **A line that Tab leaves empty.** Tab in the last box of a table adds a line, and a field marked `reqd` on it then stops the save. The step's fields use `mandatory_depends_on` on each other instead, save rules hold the same for an import, and the service leaves an empty line out. *Start* counts the lines that have a coupon (`count_rows`).
- **The tills decide the company.** Desk fills *Company* with the user's default, in a group often the wrong one. Here it starts blank and is asked for only while no till is listed; with tills listed, the service goes by the till that asks.
- **A coupon can be renamed.** Sales keep the old name. Each step keeps the coupon's first name in a hidden field (`fetch_from` with `fetch_if_empty`), and the service counts it only while no other coupon stands under that name.

## Check campaign, a button in Desk

A [Desk action](../contracts/pages/desk_action.md) with a service of its own, so the check, the key and the line after payment keep their entries, and an update leaves them switched on. It reads and answers in one message; it writes nothing, so it never changes a record under the person who has it open.

- **A coupon that belongs to another campaign too.** A save rule cannot see it: it compares one record's own fields, or one field across records, never the lines of two. A campaign that is over does not count, so next year may use this year's coupon; nor do two with no till in common, since a reward takes stamps only in a campaign of the till that gave it.
- **A coupon that is not for the store.** Each coupon lists the stores that take it (`table_applicable_source`) and may have a last day of its own (`end_date`, which counts only while `has_valid_date` is ticked). The till refuses it with the customer waiting, so compare both with the campaign before it starts (`not_at`).
- **A store's discount limit.** iVendNext adds a sale's discounts together and compares them, in percent of the sale, with the limit on the POS Profile, or else the stores' own (15% as shipped). A percentage passes it when little else is on the sale. An amount passes it on a sale below amount ÷ limit: 15.00 off at 15% asks for a manager under 100.00.
- **How it goes.** The site adds up what each customer's card says of each till: `sum(...)` over a table's rows takes the table's whole name in the record API (`Site.sums`).
- **The stores' own limit, with no right to the setting.** The site copies it (`fetch_from`) onto each card the app writes, so say of which day it is. ⚠ Put such a copy only on a record type that is **new** in that version. An update fills a new copied field of an existing type with one join, a settings record has no table, and the update stops. And never put a link to a settings record, with a default, on the record itself: Desk follows it when a new form opens, and shows an error.

## How a card is worked out

`stc.card` is the whole of it. For one campaign and one customer, read their submitted **POS Invoice** records from the campaign's first day on, of its company or, with tills listed, at any till (`card` then keeps to those listed), returns included, and those documents' coupon rows.

1. **One sale of each order.** What the till books for an order, a change, a hand-over and a cancel is in [Lucky draw](lucky_draw.md#an-order-counts-once); `stc.standing` is that table.
2. **What a sale counts for.** With no goods listed, what was paid. With goods listed, their lines' amounts, less their part of a discount on the whole bill: multiply by what is left of the total the discount came off. A share of the total would be wrong where the lines have different taxes. A line at no amount is a free unit and never counts.
3. **Returns come off first,** each worked out the same way. A sale returned whole gives nothing, even where a return fee was kept; count what was sold from the sale's own lines, because its total quantity is less by any empties handed in with it.
4. **Divide, and round down,** at most the campaign's most per sale. Each sale is counted alone.
5. **Take off the rewards.** The till writes a row in `custom_coupons` for **each line** a coupon took money off, with the line's number in `item_row_reference`. A coupon on three lines is one reward. A hand-over copies its order's rows and a changed order has its own, so count over the same documents as step 1.
6. **A reward whose own goods all came back** gives its stamps back. A return's lines name the sale's line in `pos_invoice_item`, and a return of goods handed over later names the order's.

Measured on our test bench, with a coupon on each: a sale of three lines, an order handed over, one changed once and twice, one canceled, a sale paid in full and handed over later, and a return from each.

Say each reward the stamps are *enough for*, joined with *or*. In our walk a cashier read *Reached: 6, 10, 15* as all three at once. Name the next one in the customer's words, not by its code: *2 more stamps for: 30.00 off garden furniture*. The till sends this key no coupon and no price (from release 27.1.0 a key may ask for both, `send_amounts`; S97 does not), so a reward on the sale is known from the note the check left on the card (*If TOOL50 stays on this sale, 7 left*), and what the sale adds is said as a rule.

## The check that lets a reward through

Your service answers the [check before payment](../contracts/pages/partner_check.md). The till asks it when the coupon is entered, when a customer is put on a sale that carries one, and at **Checkout**.

- **No coupon, or a refund:** allow at once and read nothing. That is almost every sale.
- **A coupon no campaign names:** allow. It is not yours to judge.
- **A reward:** work the card out and compare. Say what the customer holds, what the reward needs and what to do: *This customer holds 4 stamps; HALF6 needs 6. Stamps of this sale count once it is paid. Remove the coupon.*
- **An order that is changed** names the order it replaces (`changes_order`), and the till sends the coupons that order took. Leave those out: a change cannot add a coupon, and the change screen has none to remove. Judge them again and a customer cannot move their pickup day once the campaign is over.
- **An exchange** names what is coming back (`exchange_of`): count it as returned, or a faulty reward cannot be swapped for the same one.
- **Two tills at once.** When you let a reward through, note it on the customer's card with the card's `modified` as you read it. Of two tills asking at the same moment one save is refused, reads again and finds the other's note. The note stands for two minutes, never against the same counter (its POS Terminal, or else the POS day it has open; never the cashier, whom release 27.1.0 sends only to an app that asks), and never beside a sale that is already booked (`custom_mpos_sale_ref`).
- **The last day** has no time zone you can know. Let a reward through one day longer, and tell the retailer to give the coupon the same *End Date*, which the site keeps to the minute.
- **Keep the connection open.** The till waits four seconds, and this check makes a dozen reads in five rounds. A new connection costs three or four round trips where a read on an open one costs one: from Virginia to Germany, 0.4 seconds against 0.1. Keep each connection until the answer is given, and open the others beside the first read (`Site._call` in `samples/s97_stamp_cards/service/retailer.py`). When the site has closed one meanwhile, ask once more on a new one, in the time that is left, and only where asking twice changes nothing.
- **When the site cannot be read or refuses your key,** answer 503 so the retailer's own down answer applies. Refusing every coupon would stop other coupons too.

A reward's code works like any coupon's wherever your check is not asked: a till left out of the subscription, or a till while your service is down. Say so, and tell the retailer to give each coupon the campaign's stores and dates.

## Tell the customer

- **At the till** (`earn/1`): *+2 stamps. You hold 9.* after payment and on the receipt. The till asks after a sale, not after an order or a return.
- **A page of their own.** The link carries the card's number and a signature after `#`, and has no end date. It shows the company and its stores, the stamps and what they are worth now, what earns one, what each reward still needs in stamps and in money, and the last days: no name, no purchase and no code, since a code works wherever the check is not asked. It closes when the till stops giving the reward.
- **Messages are the retailer's own.** The app ships none. An administrator adds a **Notification** on *Stamp card*, on *Value Change* of *Stamps held*, by e-mail or by the site's SMS settings: *You hold {{ doc.stamps_held }} stamps. Your card: {{ doc.page_link }}*. The card has the customer's phone and e-mail for that, copied by the site; the message's list of recipients offers a field only where its `options` say `Email`, `Phone` or `Mobile`. Save the card with `bulk_update`, which sends no record back, so your service never receives them.

## Change the steps

The administrator can add a step of the retailer's own, such as a yes from marketing before a campaign starts:

1. In Desk, search for **Workflow** and open *Stamp campaign*.
2. Under **Document States** add the new state, with **Only Allow Edit For** the role that takes it, **Update Field** *giving* and **Update Value** *0*.
3. Under **Transitions** add a row from the new state to *Running* with the action *Approve* and the role that says yes, and a row back to *Draft*. In the row of *Start*, change the next state to the new one.
4. A state in which customers should go on collecting has **Update Value** *1*. Add its name to the save rule that locks the campaign, which names its states.
5. Give the role that says yes **Read** and **Write** on *Stamp campaign* in **Role Permissions Manager**, if it has none.

## Limits

- Till sales only. A sale in the back office or on the web gives no stamps.
- Goods brought back without their sale, a credit note made in Desk, and a layaway plan given up with nothing paid back leave their stamps.
- The customer's own group is judged as it is today, for every sale.
- With goods listed, tax added on top of prices is not counted.
- A coupon on a parent item group misses the groups under it: list each group on the coupon. The campaign's own list takes a group with every group under it.
- **Removing the app** removes its campaigns and cards, and the coupons are plain coupons again: untick *Active* on them first.

## See also

[Coupon rules](coupon_rules.md) · [Lucky draw](lucky_draw.md) · [Gift card on spend](gift_card_on_spend.md) · [Read many records at once](bulk_reads.md) · [Copy one of our apps and adapt it](make_it_your_own.md)
