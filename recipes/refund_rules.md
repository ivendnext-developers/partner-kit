# Refund rules: how the till may pay a refund back

A payment method's *Allowed in Returns* setting applies to every refund in the same way. Retailers ask for more. They want a sale paid by card refunded to the card, never in cash. They want a return without its receipt refunded only to store credit. This recipe adds those rules from outside iVendNext, through the check before payment. The till runs that check before it opens the refund choices, on every refund it pays. The retailer fills one settings record in Desk. Your service then takes the other methods off the refund screen, with the reason, or refuses the refund. It can also refuse a line that was sold at a discount, and ask for a person's approval from an amount the retailer sets. It is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s51_refund_rules/` (*Refund rules*). A retailer installs it, as it is, from the App library: [Refund rules](https://library.ivendnext.app/apps/ivendnext_rfr).

**When to use it.** A refund must follow the sale it refunds. If no refund may ever use a method, that is configuration: untick its *Allowed in Returns*. If each store may refund only the sales it made, that is configuration too, for a return against a sale: leave *Use inter-store transactions* off in Retail Setting (the default).

**Who needs a licence** for *Refund rules*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the cashier sees

- A return against a card sale: the card method and the store credit method offered, the others dimmed with *"Not for this sale: Refunded only by the methods your rules keep for this sale."*
- None of the sale's methods offered at this till: *"This refund can't go ahead"* and the service's sentence.
- A line coming back that was sold at a discount, with that rule on: *"This refund can't go ahead"* and *"Rain jacket was sold at a discount, so it is not refunded. Take it off the return."* From release 27.1.0 a price typed below the list counts, and reads *"Rain jacket was sold below its list price …"*.
- A refund from the first limit: a manager who is not the cashier signs in at the till.
- A refund from the second limit: *"Needs a Refund approval in Desk: sale ACC-PSINV-2026-00042, amount 1,250.00 AED. Ask your manager."* Once the request is approved, the cashier tries again and the refund goes on.
- Every sale: the payment screen as always.

![On a demo site, the refund of a cash sale: the card dimmed with the app's reason, cash and store credit offered](../samples/s51_refund_rules/screenshots/refund-rules-refund-choices.png)

## Rules

1. **Declare the settings and the check** in your manifest (`samples/s51_refund_rules/manifest.json`):
   - a record type `<PREFIX> Settings`, named by its title; the service reads `Default`. Its fields:
     - *Refund by the sale's own methods* (a **Check**);
     - *Store credit method* (a **Link** to *Mode of Payment*, required with the tick: `"mandatory_depends_on": "same_methods"`);
     - *Always allowed* and *Without its sale, only these methods*: each a **Table** of one child type, `<PREFIX> Method`, with a **Link** to *Mode of Payment*. Neither is required.
     - *No refund of a line sold at a discount* (a **Check**), *Manager approves at the till from* and *Refund approval in Desk from* (each a **Currency**, blank for no limit), and *The amounts are in* (a **Link** to *Currency*, required once an amount is set);

     Give **System Manager** the rights to edit it, and your integration role **read only**. Name the role `<PREFIX> Integration`, so the install makes it;
   - two `check` subscriptions at your service's addresses, and those addresses alone in `allowed_urls`. The second is there because an `approve` cannot carry the methods that the first takes off: iVendNext POS merges the two answers;
   - the *Refund approval* record type with its workflow, and *Read* on *POS Invoice* for your integration role (`role_rights`): see [below](#approval-by-the-refunds-amount);
   - a feed registration, one per app, with no user named (its description at most 140 characters). The install makes a separate user for your app, `<app>@integration.example`, and names it in the registration. (An install before release 27.1.0 made it as `@integration.invalid`.) After the install or an update, the retailer's site hands that user's key to your hosted service. The retailer presses *Connect again* only if the site could not reach the app, or a key was lost or changed;
   - a help address on the settings record type (a `documentation` property setter).

2. **Plan for an outage.** Choose what happens when your service is down. The sample declares `allow_and_flag`: an outage never stops a refund, and iVendNext flags the refund on *Sales to review*. A retailer who must never refund outside their rules changes both checks to `refuse`, once the site has handed your service its user's key. A withdrawn key or a disabled user (401 or 403) also means your service cannot read iVendNext: log it apart from an outage.

3. **Check every call with that check's own secret** (`<app>:sub:<key>`; the sample's keys are `refunds` and `approvals`), and refuse a timestamp more than five minutes from yours.

4. **Answer a sale at once.** Judge only `stage: "return"` with `totals.grand_minor` below 0: a sale is allowed without a read. An exchange's returned items are always a return with a negative total (their credit note is checked alone, whatever the replacement costs).

5. **Read the settings, keep them a minute.** Read them with your integration user's key: `GET /api/resource/<PREFIX> Settings/Default` returns the record with both tables. A 404 means there is no record, so every rule is off (log it: a wrong prefix looks the same). For a 200 that has no record, and for any other failure, answer 503, the answer for a service that is down.

6. **Keep the refund to the sale's methods.** `return_of.paid_by` names the Modes of Payment that paid the sale (for an order or a layaway plan, every one that paid into it; from release 27.1.0 also those behind an earlier exchange), in the same names as `offered_tenders`. Keep those methods, the *Always allowed* ones and the store credit method. When `return_of.channel` is `none` (a return without its sale), keep the methods named for that case and the store credit method. If none are named and the methods rule is on, keep the *Always allowed* ones and the store credit method. That way, a return without a receipt cannot get round the rule. `offered_tenders` is the POS Profile's whole payment table, including any method switched off for returns: refuse only when none of those would stay. Answer `{"verdict":"allow","exclude_tenders":[…],"reason":"…"}` with every other offered method, each once. None would stay: `{"verdict":"refuse","reason":"…"}`. More than 20 to take off: refuse (the contract allows 20).

7. **Never take off the store credit method.** An exchange's returned items book store credit whatever the replacement costs: leaving it out refuses every exchange (the check page, section 3). The till books it with a Mode of Payment of type Store Credit (the most recently changed, when several are enabled): have the retailer keep one enabled and name it. Your setup guide also tells the retailer to tick *Allowed in Returns* for it, and for each card method that a refund may go back to. The retailer does this on each POS Profile where the rules apply: the rules only take methods away.

## No refund of a line sold at a discount

A returned line (`qty_milli` below 0) tells you how it was sold:

| Sold with | What the returned line carries |
|---|---|
| a line discount, a coupon, or a discount off the whole sale (each line's share) | `discount_minor` below 0 |
| a promotion | `promo_qty_milli` above 0, on the item bought at its full price too |
| a pricing rule's free row | `is_free_item` 1 |
| a price typed below the list at the till, or a pricing rule that sets a lower price | `discount_minor` is 0. From release 27.1.0 `list_minor`, the item's own list price, is above `rate_minor` |
| a lower price on the price list itself | nothing: that is the item's list price |

- **Compare `list_minor` with `rate_minor` too,** or a line whose price the cashier typed below the list is still refunded (`below_list` in `refunds.py`, since 1.1.2). A site on 26.12.0 sends no `list_minor`, so there such a line is still refunded: a missing key is no discount. An item with no list price reads the price it was sold at, so it is refunded at any typed price. On a line whose price a pricing rule set, the list price is read again at the return, for the day of the sale: if that price record was raised in place since, a line sold at the list reads below it.
- **Name the item in the refusal,** so the cashier knows which line to take off.
- **A return without its sale** has no sold line to read. Leave it to the till's own approval for such returns.
- **An order or a layaway plan canceled before its goods were handed over** arrives as a return too. Pay it back: the customer has nothing to keep. A plan's channel is `layaway`. For `order`, read the sale that `return_of.invoice` names: its `transaction_mode` is *Order* for a cancel, *Delivery* for goods that were handed over.
- **An exchange's returned lines** are judged as any return: the return's call does not say that it belongs to an exchange, at release 26.12.0 or 27.1.0.
- The setting *Refund for promotional Items* (Retail Setting) already refuses a promotion's items when it is off. This rule adds the other discounts.

## Approval by the refund's amount

Two limits, each blank until the retailer sets it:

1. **From the first, a manager signs in at the till.** The second check answers `approve`. The retailer ticks *May ask for a manager's approval* on it in Retail Extension Subscription, and gives the managers *May Approve a Partner's Check* and write access to *Retail Override Request*. Without the tick the till does not use the answer, and the refund goes on, flagged. Before release 27.1.0 an update that changes that check's entry clears the tick.
2. **From the second, the refund waits for an approved request in Desk.** *Refund approval* is your own record type with a workflow (`samples/s51_refund_rules/manifest.json`), because a workflow cannot run on a till sale. One **Approve** step per role, each with a condition on the amount, decides who may approve what. A *User Permission* on *Warehouse* keeps people to their own store's requests: the store is fetched from the sale.

What the sample's service does, and why:

- **It adds up the refunds the sale has had already,** so a large refund in parts meets the same limit: *POS Invoice* with `return_against` the sale, `is_return` 1, `docstatus` 1, each row's `grand_total`. Leave out the row whose `custom_mpos_idempotency_key` is the call's `sale_ref`: that is this refund, asked again after it was booked.
- **A canceled order's credit note carries the goods' whole value.** On a row whose `transaction_mode` is *Order*, what went back is `paid_amount`. Do not read `custom_ar_payment_total`: that is what was held for the canceled goods, with a layaway plan's fee, and any money that Desk did not pay out, still in it.
- **Money paid back on an order that now costs less is a document of its own.** It has no `return_against` and no goods: its `transaction_mode` is *AR-SO*, its `paid_amount` is below 0, and its line in *AR Payment* names the order in `pos_invoice`. Leave out the rows at 0 and above: those are payments the customer made. Ask by that line and by the customer, or the read looks through every payment on an order. A layaway plan's credit is booked the same way.
- **A changed order is a new document each time.** All of them share one Sales Order, in `custom_sale_order_reference_number`, and a pay-back names the document it was made on. Ask for every one, or money paid back before the last change is missed.
- **Goods handed over later are refunded against the order, or the sale they were paid on,** while `return_of` names the delivery, on the channel `pos` too. Read the delivery's `custom_deliver_against`, and ask for both names. A request may name either.
- **It knows an approved request by a mark, not by the state's name.** The workflow writes *Approved* into a hidden field, `finished_as`, so a state that the retailer adds after *Approved* keeps the yes, and one added before it is still waiting. Tell them that a state which takes a yes back needs its own *Update Value*, and that a state of theirs after *Approved* goes on the lock rule too: [your app must still work after the change](approvals.md#your-app-must-still-work-after-the-change).
- **An approved request that covers the refund stands in for the manager's sign-in,** so nobody approves twice.
- **A return without its sale is never refused for its amount.** No request could name its sale. From the lower of the two limits a manager signs in at the till.
- **The refusal says what to type:** the sale and the whole amount, earlier refunds included.
- **The site cannot be read:** a refund that reaches the first limit by itself still asks for the manager. Every other answer is a 503, and the retailer's own setting for the check decides.

## Limits

- Methods, never amounts: the cashier chooses how much goes to each method kept.
- A manager's approval for a refund outside the methods rule is your version: an `approve` carries no methods taken off.
- **Two refunds of one sale open at two tills at the same moment** are each judged without the other.
- **The two limits are in one currency.** The call does not carry the amount in the company's currency, so a refund in another currency is not judged by them.
- **At release 26.12.0** the amount is the total after rounding to the store's coin, from 27.1.0 the total before it: set the limits on round amounts.
- **The amount judged can be more than the money paid back:** the call sends a canceled plan's refund before the plan's fee comes off. A refund near a limit is then asked about, never let through.
- **Goods handed over and a difference paid back in one step,** on the POS screen of iVendNext Desk, is a delivery's document, not a pay-back: that money is not counted. While your check answers for that POS Profile, Desk does not book it.
- The managers who approve at the till are the same for every check on that POS Profile.
- Whole sales only (every line returned) is your version: read the sale's lines with the integration user.
- Offline, the till does not call your service.
- **Where the check runs:** online, every refund the till pays, a layaway plan's and an order's included. A refund parked to a till never reaches your service: that till does not pay it out while the check is on, and the cashier refunds the sale from Returns, where the check runs. The till says *"⟨park⟩ needs a partner's check before it is paid out. Void it and refund the sale from Returns."* A return booked anywhere but the till (the POS screen of iVendNext Desk, the API) is refused. An account collection and a gift card's balance paid out in cash are not checked.
- At a till with a cash drawer, an exchange whose replacement costs less pays its difference in cash: refused at its credit note when your rule leaves cash out. Say so in your guide: return the items, then ring the new ones.
- A layaway plan's refund is payable at any store of the company, whatever *Use inter-store transactions* says.
- The till asks every check at each Pay too: answer a sale at once, but it is still a call, and it carries the sale's details.
- The check does not cover a credit note made in Desk.
- Ten seconds is the most one pass of a POS Profile's checks makes a cashier wait.

## See also

- [Payment method rules](payment_method_rules.md): the same service shape, leaving payment methods out of a sale by customer group.
- [A rule checked before payment](rule_guard.md): the check's answers, and how it locks the sale after an answer.
- The check before payment's page, `contracts/pages/partner_check.md`: `return_of`, `offered_tenders` and the online-refund example.
