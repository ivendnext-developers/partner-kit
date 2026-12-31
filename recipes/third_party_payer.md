# Third-party payer

A third-party payer pays part of a sale for the customer. An insurer pays part of a pharmacy sale, and the patient pays the rest. An optical plan does the same for glasses, and a company pays for what its staff buy. In each case, the retailer sells to their customer and takes only the customer's share at the till. The retailer then **claims** the rest from the payer. This recipe keeps the payer's terms outside the retailer's iVendNext, in a payer service that answers the POS app's **payer** extension point. It keeps everything the retailer must see (payers, plans, members, claims, remittances) as records in the retailer's iVendNext. It is for an iVendNext Partner, or the CitiXsys Consulting Team.

**The door:** the payer extension point (`payer/1`), in the POS app ([the payer page](../contracts/pages/payer.md)).
The page is the contract; this recipe is the order to build it in.

**Reference implementation:** [`samples/s43_third_party_payer/`](../samples/s43_third_party_payer/README.md), *Third-party payer* 0.10.0. It has:

- the payer service on the door, with both calls answered in the shipped contract: whole minor units, the stored fields' names, and a subscription with no clearing mode;
- the records;
- the claims, built from booked payer sales;
- the claims file, in each payer's own columns, the remittance match and *Bill to the customer*;
- a question to the insurer at the till, for a plan that names an insurer link ([Write your insurer's link](insurer_link.md)).

**When to use it.** Use it when a third party pays part of a sale and the retailer must claim it. To ask an insurer for its approval while the patient waits, write that insurer's link: [one page](insurer_link.md). For a payer that pays the whole sale on account, use the till's *On Account* tender instead: there is nothing to split.

**Who needs a licence** for *Third-party payer*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the store sees

| Who | Where | What |
|---|---|---|
| cashier | the payment screen, on a sale to a named customer | **Payer**: the customer's covers (the till takes the only one); the split, where the payer's share is one payment line that the cashier cannot type or change; the customer pays the rest with the store's other tenders |
| customer | the receipt | *Billed to ⟨payer⟩* for the payer's share, *Paid by you* for theirs; the member number with at most four digits showing |
| cashier | Returns | the payer's share given back to the payer; the customer paid back only their share |
| claims clerk | Desk | the claims, the claims file, the remittance matched; a rejected claim billed back to the customer |
| accounts | the books | the payer's share owed by the payer's Customer record from the moment of the sale |

## Steps

1. **Declare, in your manifest** (`samples/s43_third_party_payer/manifest.json`):
   - **the records the retailer fills:**
     - `<PREFIX> Payer`, each linked to the payer's Customer record: the door books what the payer owes against it;
     - `<PREFIX> Plan`: the co-pay rules, a price list, a formulary, a monthly allowance per customer, a patient program;
     - `<PREFIX> Formulary`: rows by item or item group (covered, a co-pay of its own, extra-item pay a unit, most units on a sale: count the item over all the sale's lines, because the till makes a line for each lot);
     - `<PREFIX> Member`: a customer's policy, member number and card serial. To let an administrator load a list of hundreds with Data Import, add a property setter `allow_import` = 1 on it, and in `role_rights` a role of its own with `read`, `write`, `create` and `import` on it and `select` on Customer. Do not write `allow_import` and `import` on the record type itself: a fresh install takes that, but on release 26.12.0 a site's update leaves `allow_import` out and then stops at the right. Once all your customers run 27.1.0, an update takes both. A `unique_across` save rule on the customer, within the plan, the member number and *Valid from*, keeps a list loaded twice from enrolling anyone twice. Give the rule's field `search_index`: the site refuses such a rule on a list of more than 10,000 records with no index;
   - **the records your service writes:** `<PREFIX> Claim`, named by its claim reference (`autoname:
     field:claim_ref`), so a sale is never claimed twice; `<PREFIX> Claim Batch` (the claims file);
     `<PREFIX> Remittance`, entered by the clerk and matched by your service;
   - **permission rows for health data**, which keep it off the till. Only your clerk's role and your integration role read members and claims. Your clerk's role gets *Select* on Customer (`role_rights`), so the clerk can pick the customer when enrolling a member, without opening the customer's record. (The list shows each customer's group, territory, mobile number and main address.)
   - **a tick on Customer**, *Barred from sales a third party pays*;
   - **Desk buttons** (`desk_actions` with `extension_subscriptions` of point `desk_action`): build claims, make
     the claims file, match a remittance, bill a rejected claim back;
   - **the feed registration** (`registered_applications`) on POS Invoice and Sales Invoice.
2. **Declare the payer service** in `extension_subscriptions`:

   ```json
   {"key": "payer", "point": "payer", "label": "Insurer co-pay", "endpoint_url": "https://your.server/payer",
    "timeout_seconds": 5,
    "down_answer": "no_cover",
    "settings": {"prescription": {"reference": "ACME RXC Rx Number", "prescriber": "ACME RXC Prescriber",
                                  "prescriber_licence": "ACME RXC Prescriber Licence"},
                 "bill_back_role": "ACME ICP Integration", "line_net": true}}
   ```

   - list the address in `allowed_urls`; `timeout_seconds` is at most 5 (3 when left out); the only down answer is
     `no_cover`.
   - `prescription` names up to three of the sale's details, sent with `coverage`. Each must exist on the site (a pharmacy counter app's sale details, for example), so leave it out where none is installed. Changing it changes the consent text. If someone edits the settings manually in Desk, the calls stop until the administrator ticks consent again. An update from the App library carries the consent over.
   - `line_net: true` asks for each line's net (`net_minor`) with every `coverage` ask. Ask for it. On prices without tax, it lets the service put a discount on the whole sale on the amount's basis, so the service bills the payer to the cent (S43 does: `door_coverage`). Without it, the service can only guess the discount's tax.
   - `bill_back_role` is the role that may bill a claim back (empty: the retailer's accounts role).
   - ⛔ **No `clearing_mode`.** The customer chooses it. The service stays off until the customer names it, and the kit's checker refuses it in a manifest
     (*"the clearing mode is the shop's to pick"*).
3. **The customer's setup.** This setup switches the payer on (tell the retailer's administrator, payer page §2):
   - an enabled **Custom** mode of payment, with no tender discount, minimum, maximum, over-tender, counting at the close or rounding;
   - its account in each company is a separate open balance-sheet account in the company's currency. It is not a receivable, payable, cash, stock or temporary account. From POS build `2.1.0.714`, use an account of type **Bank** kept for this mode alone, which no one reconciles: the payer's share never stays on it past the day's close. An older build refuses a bank account;
   - that mode on each of the service's POS Profiles' payment methods, with **Allow in Returns** ticked, and never as the default.

   Name it for what it is, such as *Billed to payer*: the posted invoice lists it among its payments. Then the customer names that mode as the subscription's clearing mode, and the payer is on. There is one payer service for each POS Profile.
4. **Answer `covers`** (a signed POST, `{"point": "payer/1", "context": …}`, payer page §3.1). List every cover the customer has today, each with:
   - your `member` reference;
   - the payer's `payer_customer`: its Customer record on the retailer's site. It must exist, be in use, and never be the sale's customer;
   - a `member_label` showing at most four digits;
   - the plan's `price_list` and `promotions_apply`.

   While the payer is on the sale, the till prices every line that the plan's list carries on that list. To refuse the customer today, answer no covers and a `refused` sentence that the cashier sees.
5. **Answer `coverage`** (payer page §3.2): money in **whole minor units**, never a decimal.
   - Answer every `line_id` asked exactly once. Each line's two shares add up to its `amount_minor`, and the totals add up to `total_minor`. Your share is never more than the sale's rounded total.
   - Keep `claim_ref` the same on every ask for one `sale_ref`.
   - Answer one of three: `cover`; `refuse` (a line not sellable on this cover, with its reason and message); or `no_cover`.
   - **Split the sale, never re-price it** (`copay.py`): spread your share over the covered lines to the minor unit. When rounding leaves a unit over, give it to a line that has room: one unit more than a line costs, and the till refuses the whole answer.
   - A line that your plan's list does not carry, or carries at zero, is the customer's in full, on the same sale. The door takes either answer for such a line: `refuse`, or `cover` with the line `covered: false`, its reason (`not_on_list`, `zero_on_list`) and a payer share of 0. This sample answers the second, so one prescription stays one sale. (A sale with no line on the list pays nothing: answer `no_cover`.)
   - On a `cover`, the till shows totals. The plan's payment line shows your share. The rest (the co-pay and any line off the list) stays as the customer's balance on the same sale. From POS build 2.1.0.749, the cashier reads your `message` for a line you leave uncovered, under your payment line on the split. Before that build, no screen names the line.
   - Judge coverage by **reading your list itself**, never from `rate_minor`. For a line that the list does not carry, the till keeps the price it would otherwise give: the customer's default list, else the store's.
   - Read only the list's prices for everyone and for this sale's own customer: filter `["customer", "in", ["", customer]]`, `["supplier", "is", "not set"]` and `["batch_no", "is", "not set"]` (`service/app.py`, `list_prices`), then check the dates and the unit in your service. A row that your service reads and drops has already left the retailer's site, with another customer's name and price. When several prices are in force, take the one the till takes: a price in the line's own unit before one in the stock unit, this customer's own first, then the newest *Valid From*, and never a price in the line's own unit whose *Packing Unit* the quantity does not fit (a stock-unit price used because the line's unit has none is taken as it is). From release 27.1.0, this customer's own price in the stock unit also comes before everyone's in the line's unit. So where the two releases would decide a line differently (one price above 0, the other not), ask iVendNext for its own price of the line: `get_item_details` with the plan's list, the customer, the unit and the quantity (`list_prices`, `picks`). Your integration user may call it, as it reads the sales the feed names. Send `doctype` *POS Invoice*, a placeholder for `company` and no store: with a real company, the item's default store resolves, and stock quantities and lots answer too. Compare the answer with the price you expect, not with 0: a store can fall back to its default list. A retailer whose payer stops paying for an item adds a price of 0 from that day and leaves the old one open. Choose in your service, not with `order_by`: an empty *Customer* is stored in two ways, which the site's order tells apart.
   - **A limit over many sales** (a monthly allowance) is your service's to count: the door carries none. Count from the customer's own booked sales, never from a balance you keep, and never from the payer records alone (`service/app.py`, `used`). List the submitted POS Invoices and Sales Invoices of the sale's customer from the first of the month whose `custom_mpos_payer_record` is set, then those records by name. A canceled sale is not submitted, so it drops out, although its record can keep its journal's number. A sale whose record has no `journal` had its day's closing canceled: do not count it. A return gives its record's `back` to its own sale, by the claim reference both carry. A return with no `journal` gives only its `back_billed`: either its whole share had been billed back to the customer, or its own closing was canceled. When a read fails, answer nothing: the till says that the payer cannot be reached. Never pay on a guess. Two sales open at once are each answered before the other is booked, so together they can pass the limit once.
   - **Free units after so many bought** (a patient program) are counted the same way, and two things differ. The packs that the patient pays in full are on no payer record, because the door refuses a cover that pays nothing: count the customer's ordinary sales of the item too, from the day they joined. And keep which units were free: the answer's `code` is yours, the door stores your answer on the payer record, and the terms may change later (`service/app.py`, `held`; `copay.py`, `free_of`). Leave out a Sales Invoice that is a till sale's own posting (`is_consolidated`, or lines that name a `pos_invoice`), or each pack counts twice.
   - **More than one co-pay on a sale:** work out each line's share by itself, and round only the total. Spread one total over lines with different co-pays, and a free pack can cost the patient a cent (`copay.py`, `coverage`).
   - When you cut your share to such a limit, say why in the cover's `message`. The till keeps it on the sale's payer record; no screen shows it yet.
   - **A field your update adds to a record type** is refused (417, `exc_type` *DataError*) by a site that has not taken the update. Read it apart from the other fields, and take that one answer as *not set* (`allowance`, `NoSuchField`). Tell it by `exc_type`, never by the message, which is in the site's language.
   - With `no_partial_refund`, from POS build 2.1.0.749, the till returns only the lines you paid a share of together and whole. The line off the list comes back separately. (Before that build, a return took it back too.)
   - **Ask the insurer inside the call** (`service/app.py`, `approve`). The till waits five seconds, and your own reads come out of them, so give the insurer what is left and answer *no cover* when it says nothing. Write down that you asked before you ask: an answer lost on the way may still be an approval that someone must cancel. Use an approval again while the lines, the member and the prescription stay the same, since the till asks at every change and again at **Pay** after ten minutes. A sale taken up from hold, or sent to another till, comes with a new `sale_ref`: find the customer's approval for the very same lines that no booked sale used, and go on with it (`taken_over`), or the insurer has two for one sale. Another basket of that customer is another question.
   - **Nothing tells your service that a sale was never finished.** The feed names booked, canceled and returned sales only. Look on a timer for approvals with no booked sale (`tell`). Wait well over ten minutes, because the till may still book on an answer that old, and mark the approval as closing before you cancel it, so that the till cannot use it meanwhile.
   - The door refuses an answer that breaks any of these rules, whole, and treats it as a service that is down.
6. **Make claims from the feed** (`claims.py`). The door books your share as a payment row on the retailer's clearing mode. In the same transaction, it books a journal that moves the share to `payer_customer`. The sale's payer record stores your answer and each line's shares (payer page §4b). For each booked sale that the feed names, read the POS Invoice (never the posted Sales Invoice, which may merge several sales). Then read the `Retail Payer Record` it names in `custom_mpos_payer_record`, with your integration user, and make its claim. Ask for the sale's fields by name (`service/app.py`, `sale`), its items in one list read and its line details in another: reading the whole record also takes the customer's phone, e-mail and address off the site.

   The record names your payer, plan and member **as text**, and someone may have deleted, renamed or merged one since. iVendNext refuses a claim that links a record that is not there, and the payer is then never billed. Read the member and the plan first, and leave the link empty when the record is gone; `member_label` helps to find a renamed member (`service/app.py`, `same_cover`). Without that refusal, nothing stops you from claiming **another payer service's sale**, so make sure that the sale is yours: its member is, or its record's `subscription` is the one on your own claims' sales. Only then look for a payer whose code was changed, by `payer_customer` (`our_payer`).

   A submitted sale whose record has an empty `journal` is not a claim. Its day's closing was canceled after the sale was booked, on a site that posts each sale at once. (iVendNext refuses to cancel a posted sale while its Sales Invoice stands, and canceling that invoice cancels the sale with it.)
7. **Give your share back on a return**, never the customer's (payer page §4c): the till's Returns works out each
   returned line's share and books a `Return` journal. Read the return from the feed, then its payer record, and
   reduce the claim's lines by each record line's `back`, once.
8. **Bill a rejected claim** back to the customer. Before you work out the amount, read the claim's remittance lines as they are saved and the sale's returns as they are booked (`service/app.py`, `as_it_stands`): a clerk corrects a line and goes straight to the claim, and goods come back after the last *Build claims*. When something changed, bill nothing and say what to press first. Then call `/api/method/ivendnext_mpos.api.v1.payer_bill_back` (`sale`, `claim_ref`, `amount` in the company's currency, `reason`). Call it as a user who has `bill_back_role`, or the retailer's accounts role. It answers `{"journal": …}`. The same sale, claim, reason and amount answer the same journal. iVendNext bills a till sale back only once the sale is posted (at the day's close, where the retailer posts then). The customer then owes it, and the till's *Take a payment* lists that invoice for them.
9. **File and follow:**
   - the claims file: one row for each claim line. Each claim is named by its sale's number, and each line by its position on the sale, with the line's dose and frequency from the till's line details *Dose* and *Frequency* where the store has them. A payer that wants its own columns has them as rows on its *Payer* record (`claims.py`, `SHOWS`). Keep the names of a file's claims beside it: a payer's own columns may not say which sale a row is;
   - the remittance, matched line by line (paid, short paid, rejected, unmatched). The clerk types or scans the sale's number in the line's *Claim* box and picks the claim. Desk's search skips a *Dynamic Link* (a plain *Link* it reads), so the manifest shows the claim's *Sale* as text (`property_setters`: `fieldtype`, *Read Only*; both types are stored alike). Count each remittance once on a claim: keep what it paid on the claim, in the same save as what the claim has received (`claims.py`, `count`), because a clerk presses **Match** again after a slow press or a corrected line;
   - the marking of a file's claims as sent, which a slow store can cut off: the next press finds the claims the last file already holds, marks them and makes no second file of them (`service/app.py`, `make_file`);
   - a claim's moves, refused in words when its flow does not allow them.
10. **Send claims through a payer's link** (a partner's work, for each market), where the payer takes no file: read the same claims, and send them in the payer's
   format (NPHIES' FHIR, eClaimLink, Shafafiya, NHIA's form). The payer's data set says what a claim needs (GTIN,
   dose and frequency, member number, card serial).

## Limits

- **One payer per sale.** The door carries no deductible or limit across sales; your service counts one (step 5; the sample counts a calendar month, and units over a customer's purchases). There is no price negotiated for each member. An approval that takes longer than the till waits is asked for again by the cashier.
- **Never offline**: the till does not offer a payer offline, never queues a sale with a payer, and takes its return online only.
- **A charge on the whole sale.** If a sale's total carries a charge that no line carries (such as a service mode's charge), the till never asks the payer about it: it tells the cashier to take the charge off. An item's surcharge counts on its line.
- **A slow or failed answer is no cover:** the customer can pay it all, or hold the sale. The till never books your share on a guess.
- **The sale screen and the customer display** show the price without the payer until the cashier picks it; the split and the receipt show the plan's prices.
- **Loyalty on the whole sale.** The customer earns loyalty points on the whole sale, your share included.
- **A Desk Sales Invoice** can take a payer too (*Ask the payer*, payer page §4d), priced by the invoice's list.
- **Health data**: run the service in the retailer's country where its law requires it.
