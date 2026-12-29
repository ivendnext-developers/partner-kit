# Payment method rules for each customer group

A till offers every payment method on its POS Profile to every customer. Retailers ask for less. For example:

- customers who order through a delivery platform pay only by that platform's method;
- only account customers buy on account;
- a group that settles in dollars pays only in dollars.

This recipe adds such rules from outside, through the check before payment. The retailer writes one rule per customer group in Desk. Your service answers each Pay with the methods that the sale may not use, and the till shows them dimmed with your reason. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s46_payment_method_rules/` (*Payment method rules*).

**When to use it.** Who the customer is decides how they may pay. A rule about the till alone (this till takes no cheques) is configuration: list the till's methods on its POS Profile.

**Who needs a licence** for *Payment method rules*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the cashier sees

- A sale whose customer's rule leaves methods out: the payment screen, those methods dimmed with *"Not for this sale: ⟨your reason⟩"*.
- A sale the rule leaves nothing to pay with: *"This sale can't be paid"* and your sentence, then back to the sale.
- Any other sale: the payment screen as always. Every refund: the refund choices as always.

![At Pay on a demo site: the card left out for a customer whose group may not pay by card](../samples/s46_payment_method_rules/screenshots/04_card-left-out.png)

![A customer whose group takes its parent's rule, Only these: Cash](../samples/s46_payment_method_rules/screenshots/05_cash-only.png)

![On a demo site: a method left out on a sale below its From a sale of](../samples/s46_payment_method_rules/screenshots/07_from-a-sale-left-out.png)

## Rules

1. **Declare the rule record and the check** in your manifest (`samples/s46_payment_method_rules/manifest.json`):
   - a record type for the rules (the sample's is *Rule*), one record per customer group (a **Link** to *Customer Group*, unique): *Switched on*, the kind (a **Select**: *Only these payment methods* or *Every payment method but these*), the methods (a **Table** of a child type, each a **Link** to *Mode of Payment*, at least one, with an optional **Currency** *From a sale of*) and the cashier's words (a **Data** field of at most 120 characters). Give **System Manager** the rights to edit it and your integration role **read only**. Number the records and head them with their group (`"title_field": "customer_group"`, and in `property_setters` an `autoname` of `format:RULE-{#####}`; in the sample the type still says `field:customer_group`, because an update cannot change what a type was first installed with, and the setter wins), and find a rule by its *Customer Group*, never by its name: a record type named by a field writes its own name back into that field at each save, so after a retailer renames a group, the next save would take the rule off it;
   - one `check` subscription at your service's address, and that address alone in `allowed_urls`;
   - a feed registration, one per app, with no user named. Its description has at most 140 characters, the limit that iVendNext's install keeps. From POS version 2.1.0.667, the install makes a separate user for your app, `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it), and names it. The retailer's site hands that user's key to your hosted service after the install or an update. (Use *Connect again* only if the site could not reach the app, or a key was lost or changed.)

2. **Choose the down answer**, which is what happens when your service is down. Payment method rules declares `allow_and_flag`: an outage never stops a retailer from selling, and the till flags the sale on *Sales to review*. A retailer who must never give on-account credit unchecked changes their subscription to `refuse`. They do this only after the site has handed your service its user's key, because before that every sale waits on a service that cannot read iVendNext. Every sale then waits on your service. A withdrawn key or a disabled user (401 or 403) also leaves iVendNext unreadable. Every sale then takes the down answer until someone switches the user back on or gives it a new key. A hosted service gets the new key at *Connect again*. Log it apart from an outage.

3. **Check every call with the check's secret** (`<app>:sub:<key>`; the sample's key is `methods`), and refuse a timestamp more than five minutes from yours.

4. **Answer a refund at once.** `stage` is `"return"` for every refund, the returned items of an exchange and a return without its sale: allow, and read nothing. An exchange's replacement items come as `stage: "sale"` and pay by store credit, so an *Only these* rule must list the store-credit method, or that group cannot exchange: say so in your guide. Excluding store credit on a return refuses every exchange, so leave refunds to the till.

5. **Read the rules and the group tree** at the same time, with your integration user's key, and keep them for a minute. A changed rule or a new group reaches you within that minute; until then, a new group's customers keep every method. Read: `GET /api/resource/<your rule type>` with `fields` `["name","customer_group","kind","words","methods.mode_of_payment","methods.min_sale"]` (iVendNext answers one row per method; a site still on an earlier version of your manifest answers HTTP 417 to a field its rows lack, so read again without it), `filters` `[["enabled","=",1]]` and `limit_page_length` 0; and `GET /api/resource/Customer Group` with `["name","lft","rgt"]`. Each read has a separate timeout, so two in a row could take longer than the check's 3 seconds. iVendNext gives your role a plain **read on Customer Group**; your role already reads the rule records. If either read fails, answer 503 (the down answer applies), never a decision on half the rules.

6. **Find the rule that decides.** Take the rule of the customer's group. If it has none, take the nearest group above it with a rule: the groups whose span contains the group's span (`lft` below and `rgt` above), the innermost first. If no group up the tree has a rule, allow. One rule decides, whole: a group's rule replaces the rules above it, so say so to iVendNext.

7. **Leave methods out, never put them in.** `offered_tenders` are the methods this till offers. Under *Only these*, leave out every offered method not listed; under *Every method but these*, the listed ones offered. A listed method with a *From a sale of* is left out, under either kind, only while the sale's `totals.grand_minor` is below that amount (in the minor units `currency_exponent` gives, rounded up); from the amount it is offered. Loyalty points pay through the method named *Loyalty Points*. So a minimum sale before points pay is one row on the top customer group's rule. It works only where *Loyalty Points* is one of the till's methods (on the POS Profile's Payment Template if it has one, else on the POS Profile). The till's loyalty form shows whatever the check answers. So say in your guide that the till refuses a redemption below the amount when the payment completes. It books and flags the redemption instead once a card on the bank's machine, a wallet or an earlier part of a split payment has taken money. A method on several rows takes the strictest. Answer `{"verdict":"allow","exclude_tenders":[…],"reason":"…"}` with 1 to 20 of the offered methods and a plain reason of 1 to 140 characters. When every offered method is left out, or more than 20, answer `refuse` with a sentence that says what to do: a partial list would let a method through.

8. **Mind the first card method.** A card terminal cannot tell a credit card from a debit card before it charges: leaving out the store's first card method stops card payments at the till. Say so in your guide.

## Limits

- A sale only: refunds and an exchange's returned items are not judged; its new items are, as a sale.
- Methods within one sale together are not judged: the check answers before a method is picked.
- The check judges a minimum sale at Pay on the sale's whole total (rounded, after discounts, tax included, before a payment method's discount), in the sale's currency. Once a card on the bank's machine, a wallet or an earlier part of a split payment has taken money, a redemption below the amount books and is flagged, never refused.
- One rule per customer group. To give one customer a rule, put that customer in a group alone.
- Offline, the till does not call your service: the down answer applies and the sale is flagged when it syncs.
- **Where the check runs:** online, every sale the till takes payment for: a parked sale when a till pays it, and a layaway plan or an order at placement, before its deposit, and again when an order's change is saved. An account collection and a gift card's balance paid out in cash are not checked. With the check on, a sale booked anywhere but the till (the POS screen of iVendNext Desk, the API) is refused (the check page, section 7); a Sales Invoice made in Desk is not checked.
- Ten seconds is the most one pass of a POS Profile's checks makes a cashier wait.

## See also

- [A rule checked before payment](rule_guard.md): the check's answers and how it locks the sale.
- [Coupon rules](coupon_rules.md): the same service shape, refusing a coupon.
- The check before payment's page, `contracts/pages/partner_check.md`: `exclude_tenders`, the reasons and the down answers.
