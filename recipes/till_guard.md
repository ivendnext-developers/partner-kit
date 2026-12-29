# Several till rules in one app (checkout limits)

This recipe puts several till rules in **one app**: a check before payment for the rules at Pay, a capture on scan for the rule at the scan, and one **settings record** that the retailer edits in Desk and your service reads.

A retailer rarely wants one rule at the till. They want a handful:

- a manager for a large sale, or for a price below an item's lowest price;
- no line at a placeholder price;
- a maximum quantity on a line;
- a maximum number of lines on a sale;
- the most of an item that one customer may buy in so many days;
- a beep on a flagged item.

The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s23_till_guard/` (*Checkout limits*).

**When to use it.** Your rules need numbers or choices that differ from retailer to retailer, and one service answers many retailers. For one rule with fixed settings, the check alone is enough ([recipe](rule_guard.md)); for a value captured at the scan, the capture ([recipe](capture.md)).

**Who needs a licence** for *Checkout limits*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for the managers who set it up. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Declare the services and settings** in your manifest (`samples/s23_till_guard/manifest.json`):
   - a record type `<PREFIX> Settings` (an ordinary record type; the service reads the record named `Default`). Give **System Manager** the rights to edit it, and your integration role **read only**. The install makes that role when iVendNext lacks it: the sample's is `PP TGR Integration`;
   - a **Check** field on Item (*Confirm at the till when scanned*), and the capture's filter on it: `"settings": {"event": "scan", "item_field": "<prefix>_confirm_at_scan"}`. Online, the server reads the tick at each scan and calls you only for a ticked item. Offline, the till does not call you, and applies your down answer to the items ticked at its start of day (at most 2,000);
   - a `check` subscription and a `capture` subscription, each at a separate address;
   - a feed registration (`registered_applications`), one per app, with no user named. The install makes a separate user for your app, `<app>@integration.example`, and names it in the registration. (An install before release 27.1.0 made it as `@integration.invalid`.) After the install or an update, the retailer's site hands that user's key to your hosted service. The retailer presses *Connect again* only if the site could not reach the app, or a key was lost or changed;
   - a help address on the settings record type (a `documentation` property setter), so Desk's help on the record opens your page at its settings.

2. **Plan for an outage.** Choose what happens when your service is down. *Checkout limits* declares `allow_and_flag` for both services: an outage never stops a retailer selling, and iVendNext flags each sale on *Sales to review*. A retailer who wants a rule to apply in an outage changes the subscription to `refuse` (the [check recipe](rule_guard.md) lists the check's three down answers).

3. **Check each route's secret.** Check every call with the secret of its route. The install makes one secret for each service, `<app>:sub:<key>`. The check's address accepts only the check's secret, and the scan's address only the scan's secret (`service/app.py`, `ROUTES`).

4. **Read the settings, keep them a minute.** Read the retailer's settings with your integration user's key: `GET /api/resource/<PREFIX> Settings/Default`. If there is no record yet, every rule is off. If your service cannot read iVendNext, use the last rules you read for a short while. (S23 keeps them ten minutes, in each running copy of the service, so a copy that has just started has none.) Then answer 503, so the till applies your down answer. Never follow a redirect with the key.

5. **Answer.** At Pay, the first refusal wins (`refuse` + `reason`). Then a line below its lowest price, or a large sale, gets `ask` (a yes/no: S23's default, which needs nothing more) or `approve` (a manager who is not the cashier signs in). At the scan, answer `confirm` + `question`: the till beeps and asks.

   The service never judges what a sale or a return takes back. The line rules judge what a return sells (an exchange rung without its sale: lines with a positive quantity). The large-sale rule reads what the customer pays: on an exchange rung without its sale the basket's total is already net of what it takes back; on one made from its receipt, the total less the lines in `exchange_of` (with their tax, where it is added on top: `to_pay` in `guard.py`), which the till sends from release 27.1.0 (before it, the new goods' full total: nothing says that it is an exchange). So an exchange cannot avoid the rule, and a fair swap does not meet it. On a return, the till shows the headline *This refund can't go ahead*. Every sentence is plain text of 1 to 140 characters.

   | Rule | Answer |
   |---|---|
   | a line priced above 0 and at or below the retailer's placeholder price | `{"verdict": "refuse", "reason": "Line 2: Blue pen is priced 0.01 AED. Correct its price before the sale is paid."}` |
   | a line with more than the retailer's maximum (line by line: a promotion may split one item across lines) | `{"verdict": "refuse", "reason": "Line 1: 60 of Water, 24 pack. The most on one line is 50: take 10 off."}` |
   | more lines sold than the retailer's most lines on one sale | `{"verdict": "refuse", "reason": "This sale has 41 lines. The most on one sale is 40. Ring the rest as a second sale."}` |
   | a sale that takes a customer over a *Limit per customer* (after the refusals above, before any approval) | `{"verdict": "refuse", "reason": "Air Fryer 4 L: 1 per customer in 3 days, and this customer has bought 1. Take 1 off."}` |
   | a line priced above 0 and below its lowest price, in the retailer's price list of lowest prices (the line's unit; `approve` chosen) | `{"verdict": "approve", "reason": "Line 2: Cement, 50 kg is 18.00 SAR, below its lowest price of 20.00 SAR. It needs a manager's approval."}` |
   | a sale at or above the approval amount (the retailer's default, `ask`) | `{"verdict": "ask", "question": "This sale is 5,000.00 AED or more. Has a manager agreed to it?"}` |
   | the same, when the retailer chose `approve` | `{"verdict": "approve", "reason": "Sales of 5,000.00 AED or more need a manager's approval."}` |
   | a flagged item scanned | `{"verdict": "confirm", "question": "Blue pen: Check this item before it goes on the sale. Add it?"}` |

6. **Tell iVendNext what to do** (the sample's README, and your card's setup steps). The services are on from the install, so the customer makes the `Default` record and ticks the items. The install added the app's role and gave it to the app's user. The role has its reads from the install and the manifest's `role_rights` (POS Invoice, Item, Item Price, Batch, Warehouse and POS Profile in S23), so the administrator gives none. A right to read a record is no reason to take all of it: S23 asks for one field by name (`read_field`), because a POS Profile opened whole brings the sign-in name of everyone assigned to the till, and a batch its supplier.

   For `approve`, first give each manager *May Approve a Partner's Check* on their Retail Permission, and write access to *Retail Override Request*. (The check refuses the next tick until someone other than the cashier can approve.) Then tick *May ask for a manager's approval* on the check. Without the tick, the till cannot use an `approve` answer and applies your down answer.

7. **Test it.** The sample's tests: each rule, each route's secret, the record read and kept, one retailer and many, every answer against the contracts; `canaries.py` breaks each guarded rule and expects its test to fail. Then press Checkout and scan on a sandbox.

### Settings

The retailer's record `Default` of `<PREFIX> Settings`. Each rule is off until set (0 or blank = off):

- *a line priced at or below this is refused*: a placeholder price such as 0.01. A free line is never refused.
- *lowest prices*: a price list of the retailer's, with one Item Price row for each item and unit, in the sale's currency. A row with a *Packing Unit* counts for whole packs only. Its dates are the store's own day, by *Time Zone* on the store's Warehouse; blank there, the site's own day. The service reads those rows for the sale's items after the refusals, so a list that cannot be read never stops a refusal. The integration role's read on Item Price is in the manifest's `role_rights`.
- *most of one item on a line*, in the unit on the line.
- *most lines on one sale*, as the cashier sees them: one row for each pair that a promotion split (the units it took, `promo_qty_milli` above 0, and the rest of the same item and unit), and none for a pricing rule's free item (`is_free_item`).
- *sales of this amount or more need a manager*.
- *question to ask at Pay for a walk-in sale*, in the retailer's words. At the check, when the customer is the store's walk-in, the store's cash customer or the till's default customer, the service answers `ask` with it. The first button goes on to payment, and the second goes back to the sale.
  - From POS build 2.1.0.749 (every release from 26.12.0), *Yes button* and *No button* (such as *Pay as walk-in* and *Add club number*) come with the `ask` as `buttons`. The question can then say where the member goes: *Walk-in sale. Pay without a club number? To add one, go back and search their phone or name in Scan or search.*
  - With either blank, the till shows *Yes* / *No*, so the question names the answers: *Walk-in sale. Yes: pay as walk-in. No: go back and add the member.*
  - The service never asks for a named customer or a return, nor, from release 27.1.0, for an exchange made from its receipt. On 26.12.0 such an exchange looks like a sale and is asked, and so is one without a receipt where the walk-in pays more, on every release.
  - A walk-in sale that needs a manager (a large sale, or a line below its lowest price) gets that question instead, with one answer for each press of Checkout.
  - If the service cannot read the walk-in, the sale goes on, because the question is a reminder and not a check.
- *how a sale needing a manager is checked*: `ask` or `approve`, for a large sale and a line below its lowest price.
- *the question on a flagged item*.

Amounts are one number for every currency, read in the sale's currency. A change reaches the service within a minute.

![On a demo site: the settings record with the warning ticked](../samples/s23_till_guard/screenshots/till-guard-rules-settings.png)

![On a demo site: the cashier scans a ticked item and the till names the batch to sell first](../samples/s23_till_guard/screenshots/till-guard-rules-notice.png)

![On a demo site: Most lines on one sale set to 2](../samples/s23_till_guard/screenshots/till-guard-rules-most-lines-settings.png)

![On a demo site: a sale of three lines refused at Pay](../samples/s23_till_guard/screenshots/till-guard-rules-most-lines-refused.png)

## Limit per customer

One record for each offer or scarce product (`<PREFIX> Customer Limit`). A weekend offer at one each is four fields: the **Items**, **Most per customer** 1, **From** the Friday and **To** the Sunday. For next weekend, change the items and the dates on the same record.

| Field | What it does |
|---|---|
| **Items** | the items, each with its own count. A style covers all its sizes and colors, counted as one item |
| **Most per customer** | in the item's stock unit: a case of 12 counts as 12. Free units count: on buy one, get one free, set 2 |
| **In how many days** | blank: the whole offer, since *From*; with no *From*, today alone. 1 is today alone; 3 is today and the two days before; 7 is any seven days, not a calendar week |
| **Count all the items together** | the most is for all of them together, not for each |
| **From**, **To** | the offer's own dates. Sales before *From* do not count |

![On a demo site: a limit filled in for a weekend offer, one per customer](../samples/s23_till_guard/screenshots/till-guard-rules-limit.png)

![On a demo site: the customer has bought one already, and the till refuses another](../samples/s23_till_guard/screenshots/till-guard-rules-limit-refused.png)

Whoever types a limit needs a role that sees items as well as the right to write the record: with *System Manager* alone, Desk refuses each item picked.

**When a setting is enough.** For one use of a promotion per customer, with the extra piece at full price, make the promotion for one piece, tick *Apply Once Per Customer*, leave *Can Repeat In Transaction* off, and build nothing. It is once ever for that promotion, so the next offer is a new one. This limit is for the rest: so many units over several sales, many items under one rule, goods that are not on a promotion, and stopping the extra piece at any price.

**How the service judges it** (`limited` in `service/app.py`, `over_limit` in `guard.py`):

1. It reads the limits with the settings and keeps them a minute. If the sale has no listed item, it reads nothing more.
2. It reads who the store's walk-in customer is. A walk-in is judged on the sale alone. If the walk-in cannot be read, the limit is not judged, or all the walk-ins' sales would add up as one person's.
3. It reads the customer's submitted till sales of the listed items since the first day, and the customer's till orders. The customer's name and the items go in the request's **body**: an address is kept in web servers' logs, and one over 4,094 bytes is refused.
4. It counts, and refuses what goes over. It never answers a refusal from half a count: if a read fails or time runs out, a large sale's approval says that the limit was not checked, and any other sale gets 503, so your down answer applies.

**What counts as bought.** Copy `held` (`guard.py`) into any app that limits something for each customer:

| The till's document | Counts |
|---|---|
| a sale | yes |
| an order or a layaway plan | yes, on the day it was first placed. A change is a new document with a day of its own, so follow `custom_pos_recall_reference` back to the first. A plan given up with nothing paid back still counts: the till books no return for it |
| an order that a change replaced, and a line canceled on it | no: the change keeps only what was left |
| a hand-over (mode *Delivery*) | no, its order or sale does; but yes for goods handed over before their order was changed, because the change no longer has them |
| a return | taken off when its sale counts. The till books a return of handed-over goods against the order, not against the hand-over |
| a return with no receipt | taken off. It is a till document with `is_return` 0 and quantities below zero |
| a quotation, a sale on hold, an invoice made in Desk | no |
| an item inside a set (a product bundle) | no: the till sends the set as one line, so list the set too |

**The site's own day.** A sale's date is in the site's time, not the store's or UTC, and an app has no right to the site's time zone. Ask for one till sale with the filter `["posting_date", "Timespan", "today"]`: iVendNext works *today* out on its own clock (`read_day`).

**A site that has not updated.** Your hosted service changes for every site at once, before any of them updates. Asked for a record type it does not have, a site answers 403, the same as for one your user has no right to. So add a hidden field to a record type the site has already, and ask for that field beside it: a site without it answers 417 with `exc_type` *DataError* (`read_updated`). Go by that kind, never by the words, which are in the site's own language.

**On each release.** From 27.1.0 the check says which sale an exchange gives back (`exchange_of`) and which order a change replaces (`changes_order`), so both are judged by what they are. On 26.12.0 neither is there: an exchange that would take the customer over is refused even when it is fair, so tell the store to take the return first and then ring the new sale; a change to an order is not judged. For a customer who is over already, that new sale is refused too: bring the piece back without its receipt in the same basket as the new one, or raise the number first.

**A customer who is over already.** Head office may set or lower a limit after a customer has bought, and a sale rung offline is not checked. Refuse only a sale that would leave the customer with more than they have: they may still exchange a faulty piece for a good one, or change the date of an order (from release 27.1.0, below).

**At the counter.** Nobody can approve the extra piece at the till. When a customer says *I never bought one*, the store looks their sales up with *Find a sale*. To let the piece go, raise the number on the limit or take the item off it. Offline, or if your service does not answer, the sale goes on, flagged for review, and counts from then on.

**One customer record is one customer.** Every sale rung on one record adds up: a company whose staff buy on one account, or a delivery platform's orders on the platform's own record. Give each buyer a record. For a platform, ring its orders on a till whose POS Profile names that customer as its **Customer**: the service reads that one as a walk-in, so each sale is held to the limit alone.

**What the retailer is told.** Your app reads every till sale's record type, so your card says so. S23 asks for the listed items' lines and for the numbers and dates of that customer's till orders: no payment, no price and no other item, and it keeps none of it.

## What iVendNext needs from you

| You give | iVendNext checks |
|---|---|
| an **HTTPS** address its server trusts, per service | the address is consented; a private address is refused on a customer's site |
| a settings record type and a field, by manifest | the installer makes them and removes them at uninstall |
| a signature check per route | nothing: the check is yours to do |
| an answer within the timeout (3 s at Pay, 1.5 s at the scan) | your declared down answer applies otherwise |

## Technical notes

- **Configure before you code a price rule.** iVendNext already refuses a price below cost (Selling Settings, *Validate Selling Price*). It keeps a cashier's price change within a share of the list price unless a manager approves (Retail Permission, *price override lower and upper limit*). It caps a line's discount (the item's *Max Discount (%)*). A lowest price for each item and unit is what those leave open.
- **Offline,** the till does not call you: each service's declared down answer applies, and the sale is flagged when it syncs.
- **Hosting:** the service has the app template's shape, so it serves many retailers through the template's handshake ([Publish your app](../site/pages/publish.md)). Each retailer's site hands over the two secrets when it connects after the install. The site hands over its integration user's key after the install or an update. The service only answers presses, so on CitiXsys hosting it runs as a function, paid for each call (`app.json` `"runs": "function"`). Until a retailer's user key arrives, the service answers 503, so your down answer applies.
