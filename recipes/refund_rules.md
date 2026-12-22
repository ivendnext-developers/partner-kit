# Refund rules: how the till may pay a refund back

A payment method's *Allowed in Returns* setting applies to every refund in the same way. Retailers ask for more. They want a sale paid by card refunded to the card, never in cash. They want a return without its receipt refunded only to store credit. This recipe adds those rules from outside iVendNext, through the check before payment. The till runs that check before it opens the refund choices, on every refund it pays. The retailer fills one settings record in Desk. Your service then takes the other methods off the refund screen, with the reason, or refuses the refund. It is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s51_refund_rules/` (*Refund rules*). A retailer installs it, as it is, from the App library: [Refund rules](https://library.ivendnext.app/apps/ivendnext_rfr).

**When to use it.** A refund must follow the sale it refunds. If no refund may ever use a method, that is configuration: untick its *Allowed in Returns*. If each store may refund only the sales it made, that is configuration too, for a return against a sale: leave *Use inter-store transactions* off in Retail Setting (the default).

**Who needs a licence** for *Refund rules*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the cashier sees

- A return against a card sale: the card method and the store credit method offered, the others dimmed with *"Not for this sale: Refunded only by the methods your rules keep for this sale."*
- None of the sale's methods offered at this till: *"This refund can't go ahead"* and the service's sentence.
- Every sale: the payment screen as always.

![On a demo site, the refund of a cash sale: the card dimmed with the app's reason, cash and store credit offered](../samples/s51_refund_rules/screenshots/refund-rules-refund-choices.png)

## Rules

1. **Declare the settings and the check** in your manifest (`samples/s51_refund_rules/manifest.json`):
   - a record type `<PREFIX> Settings`, named by its title; the service reads `Default`. Its fields:
     - *Refund by the sale's own methods* (a **Check**);
     - *Store credit method* (a **Link** to *Mode of Payment*, required with the tick: `"mandatory_depends_on": "same_methods"`);
     - *Always allowed* and *Without its sale, only these methods*: each a **Table** of one child type, `<PREFIX> Method`, with a **Link** to *Mode of Payment*. Neither is required.

     Give **System Manager** the rights to edit it, and your integration role **read only**. Name the role `<PREFIX> Integration`, so the install makes it;
   - one `check` subscription at your service's address, and that address alone in `allowed_urls`;
   - a feed registration, one per app, with no user named (its description at most 140 characters). The install makes a separate user for your app, `<app>@integration.example`, and names it in the registration. (An install before release 27.1.0 made it as `@integration.invalid`.) After the install or an update, the retailer's site hands that user's key to your hosted service. The retailer presses *Connect again* only if the site could not reach the app, or a key was lost or changed;
   - a help address on the settings record type (a `documentation` property setter).

2. **Plan for an outage.** Choose what happens when your service is down. The sample declares `allow_and_flag`: an outage never stops a refund, and iVendNext flags the refund on *Sales to review*. A retailer who must never refund outside their rules changes the subscription to `refuse`, once the site has handed your service its user's key. A withdrawn key or a disabled user (401 or 403) also means your service cannot read iVendNext: log it apart from an outage.

3. **Check every call with the check's secret** (`<app>:sub:<key>`; the sample's key is `refunds`), and refuse a timestamp more than five minutes from yours.

4. **Answer a sale at once.** Judge only `stage: "return"` with `totals.grand_minor` below 0: a sale is allowed without a read. An exchange's returned items are always a return with a negative total (their credit note is checked alone, whatever the replacement costs).

5. **Read the settings, keep them a minute.** Read them with your integration user's key: `GET /api/resource/<PREFIX> Settings/Default` returns the record with both tables. A 404 means there is no record, so every rule is off (log it: a wrong prefix looks the same). For a 200 that has no record, and for any other failure, answer 503, the answer for a service that is down.

6. **Keep the refund to the sale's methods.** `return_of.paid_by` names the Modes of Payment that paid the sale (for an order or a layaway plan, every one that paid into it), in the same names as `offered_tenders`. Keep those methods, the *Always allowed* ones and the store credit method. When `return_of.channel` is `none` (a return without its sale), keep the methods named for that case and the store credit method. If none are named and the methods rule is on, keep the *Always allowed* ones and the store credit method. That way, a return without a receipt cannot get round the rule. `offered_tenders` is the POS Profile's whole payment table, including any method switched off for returns: refuse only when none of those would stay. Answer `{"verdict":"allow","exclude_tenders":[…],"reason":"…"}` with every other offered method, each once. None would stay: `{"verdict":"refuse","reason":"…"}`. More than 20 to take off: refuse (the contract allows 20).

7. **Never take off the store credit method.** An exchange's returned items book store credit whatever the replacement costs: leaving it out refuses every exchange (the check page, section 3). The till books it with a Mode of Payment of type Store Credit (the most recently changed, when several are enabled): have the retailer keep one enabled and name it. Your setup guide also tells the retailer to tick *Allowed in Returns* for it, and for each card method that a refund may go back to. The retailer does this on each POS Profile where the rules apply: the rules only take methods away.

## Limits

- Methods, never amounts: the cashier chooses how much goes to each method kept.
- A manager's approval for a refund outside the rules is your version: an `approve` carries no methods taken off.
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
