# Coupon rules

This recipe adds three coupon rules: a coupon for a first purchase, a coupon for one customer group, and a coupon that needs a sale of a given size. A retailer's coupons already carry dates, stores, week days and a cap per store. Retailers ask for three rules that are not there:

- a coupon that only a **new customer** may use (a welcome coupon);
- a coupon that only **one group** of customers may use (staff, members of a campaign);
- a coupon that needs a sale of a **given size** for each use (one coupon of 100 for each 1,000 spent).

Your service adds them from outside iVendNext, through the check before payment. The retailer writes one rule per coupon in Desk, and your service refuses a coupon that the rule does not allow when the cashier presses Checkout. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s32_coupon_rules/` (*Coupon rules*).

**When to use it.** Use it when your rule depends on who the customer is or what they bought before, which the coupon itself cannot say. A rule that the coupon already has (dates, stores, week days, an excluded customer group, a cap per store) is configuration: set it on the coupon ([the check recipe's coupon section](rule_guard.md#a-coupon-and-what-the-check-receives-for-it)).

![On a demo site: a rule with Sale needed for each use set to 50.00](../samples/s32_coupon_rules/screenshots/coupon-rules-sale-needed-rule.png)

![On a demo site: the coupon refused at Pay on a sale of USD 42.77](../samples/s32_coupon_rules/screenshots/coupon-rules-sale-needed-refused.png)

**Who needs a licence** for *Coupon rules*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for the managers who set it up. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Declare the rule record and the check in **your manifest** (`samples/s32_coupon_rules/manifest.json`):
   - a record type `<PREFIX> Rule`, one record per coupon, named by it (`"autoname": "field:coupon"`, a **Link** to *Coupon*, unique): *Enabled*, *First purchase only* (a tick), *Only for customers in this group* (a Link to *Customer Group*) and *Sale needed for each use* (a **Currency**, never required: blank is no cap). Give **System Manager** the rights to edit it and your integration role **read only**; name the role `<PREFIX> Integration`, so the install makes it;
   - one `check` subscription at your service's address, and that address alone in `allowed_urls`;
   - a feed registration, one per app, with no user named: from POS version 2.1.0.667 the install makes a separate user for your app, `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it), and names it, and the retailer's site hands that user's key to your hosted service after the install or an update (*Connect again* only if the site could not reach the app, or a key was lost or changed);
   - a help address on the rule record type (a `documentation` property setter).

2. Choose what happens when your service is down. Coupon rules declares `allow_and_flag`: an outage never stops a retailer from selling, and iVendNext flags a coupon sale on *Sales to review*. A retailer who would rather lose the sale than give a restricted coupon unchecked changes their subscription to `refuse`. Every sale then waits on your service, coupon or not.

3. **Check every call with the check's secret** (`<app>:sub:<key>`; the sample's key is `coupons`), and refuse a timestamp more than five minutes from yours.

4. **Answer a sale with no coupon at once.** When `coupon_codes` is empty, allow, and read nothing from iVendNext. Your service answers most sales this way.

5. **Read what the coupon carries.** For each coupon on the sale, `coupon_codes` has the Coupon record's **name** (its `id`), not the code the cashier typed. Look it up among the retailer's switched-on rules: `GET /api/resource/<PREFIX> Rule` with `fields` `["*"]`, `filters` `[["enabled","=",1]]` and `limit_page_length` 0, with your integration user's key, kept a minute. Ask for every field rather than naming them: one hosted service answers retailers on an earlier version of your app too, and a read naming a field their record type lacks fails for them. A coupon with no rule is never refused.

6. **Judge the quickest rule first.** Group rules read nothing more, so they go first. Then comes the sale needed, which reads nothing either (below). Then a first-purchase rule counts the customer's earlier sales, live, through the retailer's count, `GET /api/method/ivendnext_mpos.api.v1.get_count` (`doctype`, `filters`): POS Invoices with `docstatus` 1 and `is_return` 0, and Sales Invoices with the same and `is_consolidated` 0 (a sale made in the back office; a consolidated invoice is the till's sales a second time). Read both at once, since each read has a separate timeout. Any one means the customer has bought before. The count checks your user's rights **and its User Permissions**, so iVendNext gives your role a plain **read on POS Invoice and Sales Invoice** (not *Only If Creator*) and gives the user no User Permissions; otherwise the count sees only part of a customer's sales and a returning customer can pass as new.

   | The coupon's rule | The sale | Answer |
   |---|---|---|
   | only for customers in *Staff* | the customer's group is not exactly *Staff* | `{"verdict": "refuse", "reason": "Coupon STAFF15 is only for customers in Staff. Remove it, or add a customer in that group."}` |
   | first purchase only | the customer has a submitted sale (before the cashier adds the new customer, the till names its walk-in customer, who usually has) | `{"verdict": "refuse", "reason": "Coupon WELCOME10 is for a first purchase only; this customer has bought before. Remove it, or add the new customer."}` |
   | first purchase only | no customer (the till always names one; a defensive answer) | `{"verdict": "refuse", "reason": "Coupon WELCOME10 is for a first purchase only. Add the customer to the sale first."}` |
   | a sale needed of 1,000 on each of C100A and C100B | a sale (`stage` `sale`) that is less than the two together before its discounts | `{"verdict": "refuse", "reason": "Coupons C100A, C100B need a sale of AED 2,000.00 before discounts; this sale is AED 1,450.00. Remove a coupon, or add to the sale."}` |
   | any, and the sale meets it; or no rule | any | `{"verdict": "allow"}` |

   **The sale needed, worked out.** Add the amounts of every coupon on the sale whose rule names one, each in the sale's currency's minor units (`currency_exponent`, rounded up: it is a minimum), and compare the sum with the sale before its discounts: `totals.grand_minor` (as rounded for payment, tax included) plus each line's `discount_minor`, leaving out a line that a promotion added (`is_free_item` 1 or `promo_qty_milli` above 0), and the sale's `totals.discount_minor`. Count a negative line discount (a price above the list) as 0. That is the till's *Grand Total* plus its *Discount*. A coupon books into its lines' discount beside the promotions' and the cashier's, and the till never sends the check a coupon's amount, so your service adds all of them back. A coupon never counts against its minimum. An exchange's replacement is a separate sale, judged at its total. One amount serves every store, read in each sale's currency. Your service refuses a sale below the amount and allows an equal one. One coupon of 100 for each 1,000 spent is a rule of 1,000 on each such coupon: two need a sale of 2,000, the same as allowing *floor(total ÷ 1,000)* coupons. The check sees each coupon once (`coupon_codes` is a set of names) and never a coupon's amount, so the rule is per coupon, and a coupon repeated on one sale (the Coupon's hidden *Can Repeat In Transaction*) counts once. It is a minimum sale per coupon, never a cap on what a percentage coupon takes off; For one coupon for each amount spent, the retailer gives each coupon a separate record and rule. No coupon reaches a return at the till today: the till clears a return's coupons, and a coupon cannot go with a returned item. As a backstop, refuse a capped coupon on `stage` `return` whatever the total (its total would be paid back). Keep the sentence under 140 characters with its amounts and instruction whole: name the coupons, or, when their names are long, say *These 3 coupons need*.

   **A changed order is not a second purchase.** From release 27.1.0 the check names the order that a change replaces (`changes_order`). Every version of a changed order stays a submitted POS Invoice, and each names the one before it (`custom_pos_recall_reference`), so a plain count finds the customer's own order and refuses the change. Instead of the count, read the customer's oldest sales, the oldest first (`coupons.bought_before`): allow the change when the oldest is the first version of the order named, and no back office sale came before it. A till on an earlier release names no order, and is counted as before.

   Your service judges the group and first-purchase rules on whatever stage the check sends. A return carries no coupon at today's till (the till clears its coupons, and a coupon cannot go with a returned item), so in practice the rules judge sales and an exchange's replacement.

7. **When your service cannot read iVendNext,** answer the right way. For no answer, an error answer other than 401 or 403, or an answer that is not a list of records, answer 503, so the till applies your down answer. When iVendNext refuses your key (401 or 403: a key withdrawn, a user disabled, a right not given), refuse a sale with a coupon in words that say so (*"Coupon rules cannot read your site: it refused the app's user. Remove the coupon, or ask your administrator to check the app's setup."*), so a refused key never gives a restricted coupon unchecked. Never follow a redirect with the key; treat an answer cut short as no answer.

8. **Test it.** The sample's tests: each rule, the check's secret, the rules read and kept, the count asked only when needed and never kept, one retailer and many, every answer against the contract; `canaries.py` breaks each guarded rule and expects its test to fail. Then press Checkout on a sandbox with a coupon on the sale.

### Rules

The retailer's records of `<PREFIX> Rule`, one per coupon: *Enabled* (off: only the product's rules check the coupon), *First purchase only* (refused when the sale has no customer, or the customer already has a submitted sale that is not a return, at the till or in the back office), *Only for customers in this group* (blank: any customer; exactly this group, so a customer in a group under it is refused) and *Sale needed for each use* (blank or 0: no cap; the sale before its discounts, tax included, that each use of the coupon takes). A coupon used at most so many times in each store **is not a rule here**. Set the Coupon's *Maximum Redemption Count Per Store*, which iVendNext enforces when the cashier applies the coupon (and does not apply offline). A change reaches the service within a minute.

**What the cashier does.** The till shows *"This sale can't be paid"* and the app's sentence, then goes back to the transaction. The cashier removes the coupon (or adds the new customer, or the right one) and presses **Checkout** again. Once the check has allowed a coupon, the till keeps the transaction to what was checked. The till refuses another line or another coupon before any money until the cashier taps **Checkout** again, which asks your service again (the till's lock: *"The sale changed after the check. Go back to the basket and tap Checkout again."*).

## What iVendNext needs from you

| You give | iVendNext checks |
|---|---|
| an **HTTPS** address its server trusts | the address is consented; a private address is refused on a customer's site |
| a rule record type, by manifest | the installer makes it and removes it at uninstall |
| a signature check on every call | nothing: the check is yours to do |
| an answer within 3 s | your declared down answer applies otherwise |

## Technical notes

- **Offline,** the till does not call you: the coupon applies, and iVendNext flags the sale when it syncs.
- **The count is taken at the check:** a sale for the same customer booked after the check and before the money, at this till or another, is not seen, so the coupon can be given twice that way. A count, not a lock.
- **What counts as a purchase:** an order or layaway placement the till booked as a submitted POS Invoice counts (read in the till's code, not run); a customer whose only document is an exchange's return does not; a sale in another company on the same site counts; an offline sale not yet synced does not.
- **Where the check runs:** online, every sale the till takes payment for: a parked sale when a till pays it, and a layaway plan or an order at placement, before its deposit, and again when an order's change is saved. An account collection and a gift card's balance paid out in cash are not checked. With the check on, a sale booked anywhere but the till (the POS screen of iVendNext Desk, the API) is refused (the check page, section 7); a Sales Invoice made in Desk is not checked.
- **iVendNext's build:** the count calls `ivendnext_mpos.api.v1.get_count`, which iVendNext POS has since 2026-10-15 (every kit sample uses the same names); on an older build the count answers 404, which the service treats as iVendNext down, so the coupon passes, flagged.
- **A cold start:** on CitiXsys hosting the first Pay after a quiet spell starts the function, which takes longer; past the check's 3 s the down answer applies, flagged.
- **What the product does already:** the product enforces a Coupon's *Apply Once Per Customer*, but hides its field on the Coupon form (a retailer shows it with *Customize Form*). It counts every coupon row for the customer, drafts and canceled sales included. A Coupon's *Minimum Bill Amount* is hidden and not enforced; a *Sale needed for each use* on a coupon's rule is that minimum, at Pay. The hidden *Apply Once Per Customer* is not this app's.
- **Hosting:** the service is the app template's shape, so it serves many retailers through the template's handshake; each retailer's site hands over the check's secret, and the key of the app's user, when it connects after the install or an update (*Connect again* only if the site could not reach the app, or a key was lost or changed). It only answers presses, so on CitiXsys hosting it runs as a function, free once listed because it runs only when called (`app.json` `"runs": "function"`). Until a retailer's user key arrives the service answers 503, so your down answer applies.

### What was proven where

- **On the laptop:** the sample's tests and canaries (its README says how to run them).
- **On our test bench, version 1.1.0** (2026-10-28, the iVendNext POS app at `60147699`, the engine at `12f182446`; the service in its one-retailer form, its user with the app's role alone): the new service against the listed 0.1.0 install answered the eight cases above as before; the update to 0.2.0 kept the check on and consented and the rules as they were, the new field blank; with *Sale needed for each use* 150.00 on a 10% coupon, one unit (90.00 after the coupon) refused in the app's words with nothing booked, two units (180.00) allowed and booked with the coupon, the total the service received equal to the booked one. The library copy's update from the listed 1.0.1 on a rehearsal site kept a rule, the field blank, and the check enabled, consented and called by the till. **Laptop tests only:** two capped coupons on one sale; the return-stage backstop. **Version 1.2.3, laptop tests only:** the sale judged before its discounts, on the transaction of a demo walk (33.63 on the shelf, a 5.00 coupon, 28.65 left to pay, a minimum of 30.00: allowed).
- **On our test bench** (2026-10-18, the iVendNext POS app at `4c3f11b5`, the engine at `b26351df`; the service in its one-retailer form, reading iVendNext with a user who has only the app's role and a read on POS Invoice and Sales Invoice; two of the retailer's coupons, 10% and 15% off), **8 of 8**, through the calls the till makes inside one day that was closed after: a sale with no coupon allowed and booked · a first-purchase coupon for the walk-in customer refused in the app's words, the card push refused, no sale booked · the same coupon for a new customer allowed, booked at 90.00 of 100.00 with the coupon on the sale · that customer's next sale with it refused (the sale just booked counted live) · a group coupon for a customer outside the group refused, nothing booked · for a customer in it allowed, booked at 85.00 · after an allowed check, a second unit, another customer or another coupon each refused before any money, and Checkout again asked the service again · the service received each coupon by its record's name, never the code typed. The install, the uninstall (the schema as found) and the rights put back were checked too, and no POS day was left open. **Not run on the bench:** a cash booking of a refused transaction (the bench's day has no drawer, so the till refuses cash before the check runs; read in the till's code, the check refuses it), many retailers (the laptop tests), offline.
