# Lucky draw: entries by spend, and a fair draw

A lucky draw is a campaign where customers win prizes by spending. Each fixed amount that a customer spends in one sale at the retailer's tills during the campaign gives one entry. After the last day, the app draws the winners. The retailer wants:

- the entries counted by the retailer's rule, each sale once, with returns taken off;
- sales with no customer on them left out, and those of a customer who is disabled or erased by the day of the draw;
- a fair draw that nobody can repeat or change afterward.

This recipe uses a **campaign** record that the app adds, and two buttons on it. A manager presses **Count entries** during the campaign and **Draw winners** once after it. Your service reads the campaign's till sales, counts each sale's entries, draws the winners and reserves, and writes the results on the campaign. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants a campaign without code inside the retailer's iVendNext.

**Reference implementation:** `samples/s44_lucky_draw/`.

**When to use it.** The retailer's customers are named on their sales (the cashier adds the customer, or a loyalty card does). The campaign's rule is about the spend of each sale: so much spent in one sale, one entry. Small sales do not add up. For a reward that every customer above a threshold gets, not a draw, see S25 (*Gift card on spend*); for a check at the till before payment, S23.

**The four rules, here.** No code runs inside the retailer's iVendNext. One address is called, your service, and only when someone presses a button. The service reads the retailer's sales and writes only the app's campaign record: it changes no sale, price or customer, and never an edit someone saved after it read the campaign. It moves no money: the prize is the retailer's to hand over.

**Who needs a licence** for *Lucky draw*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the manager sees

1. The manager makes a campaign: its company, its first and last days, the spend for one entry, the most entries a sale may give, the tills and the customer groups that take part (none listed: all), the winners, the reserves, and the prize in the retailer's words. A walk-in sale is never an entry. On a site at release 27.1.0 or later, once the app's `earn` row is added (S44's README, *Say it at the till*), the service answers the extension point `earn` ([the earn page](../contracts/pages/earn.md)) and the till says after Pay and on the receipt how many entries the sale earned, or *No entries: no customer on this sale.* (an order or a layaway plan prints no line, though it counts); keep the footer line on a register that prints at once or sells offline. On an older site the manager adds a line with the rule to each register's *Receipt Footer* on its POS Profile (*One entry in this month's draw for every 2,000 spent in one sale. Ask the cashier to add your name.*).

   <a id="the-campaign"></a>
2. **Count entries**, any time: *"412 sales by 297 customers: 1,036 entries so far."*, and while the campaign runs, *"Draw winners from 1 Jan 2027."* The counts are written on the campaign. Once it is drawn, the button writes nothing: it says whether the sales still give the same entries, and when they do not, to check each winner's sale before the prize is handed over.
3. **Draw winners**, after the last day (by the campaign's *hours from UTC*): *"Drew 3 winners and 2 reserves from 1,036 entries. The results are on the campaign."* The campaign now reads *Drawn*; its results list each winner and reserve with their name, mobile and e-mail from the retailer's customer record, their entries, the entry number drawn and the sale that has it. Its rule can no longer change, and the button is gone. Desk asks *Draw the winners and reserves now? Only after the campaign's last day. …* before the service is asked (a button's conditions cannot read today's date), so a press before the end is answered *The campaign runs until 31 Dec 2026. Nothing was drawn. Draw winners from 1 Jan 2027, …*: write a date as *31 Dec 2026*, which reads the same in every date format.
4. The manager calls the winners, hands over the prizes and ticks *Handed over* on each row.

![A campaign made by its manager on a demo site](../samples/s44_lucky_draw/screenshots/03_campaign.png)

![Count entries on a demo site: 5 sales by 5 customers, 10 entries so far](../samples/s44_lucky_draw/screenshots/04_count.png)

![Draw winners on a demo site: two winners and one reserve from ten entries](../samples/s44_lucky_draw/screenshots/07_drawn.png)

![The results on a demo site: two winners and a reserve with the phone taken at the till, the first prize handed over](../samples/s44_lucky_draw/screenshots/08_handed-over.png)

## Steps

1. **Add the campaign record type** with three tables inside it: the tills (POS Profile), the customer groups (Customer Group), and the results (rank, winner or reserve, customer, the customer's name, mobile and e-mail fetched from the customer on save, entries, the entry number drawn, the sale, *Handed over*). Give the campaign's rule fields `read_only_depends_on: "eval:doc.status=='Drawn'"`, so the rule is locked once drawn, and make the status, the counts and the draw's record read-only: only the service writes them. See the sample's `manifest.json`.

2. **Add the two buttons** to the campaign's form, for the app's manager role. Each button sends only the campaign's name, and each has a separate service that answers it ([Desk action recipe](desk_action.md)). *Draw winners* shows only while the campaign is not drawn:

   ```json
   "extension_subscriptions": [
     {"key": "count", "point": "desk_action", "label": "Lucky draw count",
      "endpoint_url": "https://your-service.example/press/count", "timeout_seconds": 10},
     {"key": "draw", "point": "desk_action", "label": "Lucky draw",
      "endpoint_url": "https://your-service.example/press/draw", "timeout_seconds": 10}],
   "desk_actions": [
     {"record_type": "PP LDW Campaign", "label": "Count entries", "placement": "form", "service": "count",
      "roles": ["PP LDW Manager"], "on_draft": 1, "on_submitted": 0, "send_fields": "name"},
     {"record_type": "PP LDW Campaign", "label": "Draw winners", "placement": "form", "service": "draw",
      "roles": ["PP LDW Manager"], "on_draft": 1, "on_submitted": 0, "send_fields": "name",
      "conditions": [{"field": "status", "operator": "!=", "value": "Drawn"}],
      "confirm_text": "Draw the winners and reserves now? Only after the campaign's last day. A draw is never repeated, and the campaign's rule is then fixed."}]
   ```

3. **Add a feed registration** for the app's user. Its description has at most 140 characters, the limit of the retailer's site. Name no user: from POS version 2.1.0.667 the install makes a separate user for the app and names it. A hosted service that serves many retailers gets that user's key from the retailer's site after the install or an update. (Use *Connect again* only if the site could not reach the app, or a key was lost or changed.)

4. **Write the service** (`samples/s44_lucky_draw/draw.py` and `service/app.py`, standard library). For each press:
   - check the signature (that button's subscription's secret);
   - read the campaign (`GET /api/resource/PP LDW Campaign/<name>`); on *Draw winners*, answer *Already drawn* when it reads *Drawn*, and refuse before the campaign's last day has ended at the retailer's iVendNext;
   - read, with the app's user, one list read each (`GET /api/resource/<type>?fields=…&filters=…&limit_page_length=0`): the submitted till sales of the campaign's company and days (and tills), the submitted returns since its first day, the orders since then that replace another ([below](#an-order-counts-once)), every POS Profile's `customer`, every Warehouse's `custom_cash_customer` (the till rings a sale with no customer on it there; [both stand for nobody](customer_segments.md#a-stores-walk-in-customer)), the campaign's sales whose customer is disabled ([below](#a-customer-who-is-disabled)), and, when the campaign lists groups, the Customer Group tree (`lft`, `rgt`);
   - make one sale of each order ([below](#an-order-counts-once)), then count each sale's entries: its total (`base_rounded_total`, or `base_grand_total` when iVendNext does not round) less its returns, divided by the spend, rounded down, capped; leave out the walk-in customers and the groups not taking part; number the entries through the sales in order of date, time and number;
   - on *Count entries*, write the counts and the list's fingerprint (on a drawn campaign write nothing: compare the fingerprints and say so; when a new version counts otherwise, open the fingerprint with the count's name and check an old draw by its own count); on *Draw winners*, draw with a cryptographic random source, one place per customer, winners then reserves, and write the results, the draw's record and *Drawn* (`PUT` with the campaign's `modified` as read);
   - answer with a message and `refresh` (the extension point's vocabulary).

5. **Rights.** The manager role needs *Select* on **POS Profile** and **Customer Group** for the campaign form's lookups (the role alone gets no answer), and *Read* on **Company**: the form fills the campaign's currency from the company (`fetch_from`), and a fetch needs read (*"You need Read permission to fetch values from Company"*). The app's user has the app's integration role alone, with read on **POS Invoice**, **POS Profile**, **Warehouse** and **Customer Group** and *Select* on **Customer** (measured on our test bench: iVendNext refused each until it was given; a right of *select* alone answers the names only). The manifest gives the role read and write on the campaign.
6. **Plain names in Desk:** the manifest's `translations` block, language `en`, gives each record type, workflow state and action, and report a plain name (*Lucky draw campaign*), so Desk never shows the app's code. Your prefix stays the record types' real names.

## An order counts once

An order at the till is more than one document, and each has real prices and a total of its own. A service that adds up every submitted **POS Invoice** counts the same goods again. What the till books, as measured on our test bench (`transaction_mode` is the document's kind):

| At the till | What is booked | What to count |
|---|---|---|
| A sale taken away | *Sale* | the sale |
| A sale paid in full, handed over later | *Sale*, then a *Delivery* for each visit | the sale |
| An order, with a deposit or without | *Order* at its whole total, then a *Delivery* for each visit | the order, on the day it is placed |
| A changed order | a new *Order* that names the one it replaces in `custom_pos_recall_reference`; the old one stays submitted | the last version, on the day of the first |
| An order made from a quote | *Order*, which names the quote in that same field (the quote is a draft in mode *Quotation*) | the order: check that the document it names is an order |
| A layaway plan | *Order*, then a *Delivery*; a payment taken between the two is an *AR-SO* with no total | the order |
| An order or a plan canceled | a return in mode *Order* against its last version, at the whole total | nothing: it nets to zero |
| Goods brought back after the hand-over | a return against the order or the sale, never against the *Delivery* | taken off it |
| An order the back office delivers | no till document | the order: nothing more to do |

`draw.py` `orders_once` is that table. It leaves out *Delivery* and *Quotation*, and follows each changed order back to its first version. A return needs nothing more: the till books it against the version that stands. An order first placed before the campaign is not in it, however it is changed later. The orders that replace another need a read of their own (any till, no last day), because a change can come after the campaign or at another till.

## A customer who is disabled

A retailer marks a customer **Disabled**, and **Erase personal data** disables the customer it erases. Nobody can call such a winner. The sale does not say it, so ask for the campaign's sales by a field of their customer: a filter `["customer.disabled", "=", 1]` on **POS Invoice**, with `customer` as the only field. It needs *Select* on **Customer** and nothing more, and answers names alone. Without the right iVendNext answers 403: count as before, or the button stops on every site that has not updated.

Leave these customers out of the pool, never out of the list. The list of entries, its numbers and its fingerprint are of the sales. So a customer who is disabled after the draw changes nothing in it (an erased winner's name and contacts go when somebody next saves the campaign, as the results copy them from the customer), and a number names the same sale at every count (`draw` in `draw.py`). Say in the answer how many were left out, on *Count entries* too: a manager who presses it before the draw can look for a customer who was disabled by mistake.

## Tell the winners

The app writes the winners, and the retailer calls them. A Notification that the retailer sets up reads only the campaign's fields, so it cannot send to each result's mobile. To message each winner, a partner sends the message from their service after the draw.

## Limits

- **Each sale is counted alone.** What is left over is not carried to the customer's next sale: with 200 for one entry, two sales of 150 give none. To add up a customer's sales, add them by customer in `draw.py` `entries_of` before the division, and change the campaign's words, the sale each result names and the till's line, which counts one sale.
- **An order counts at its whole total**, a deposit paid or all of it, until it is canceled at the till. A layaway plan that is given up with nothing paid back leaves no cancel document at the till, so it keeps its entries: check a winner's plan before the prize is handed over. The till refuses to change an order once part of it is handed over; one changed in that state at a Desk register counts at its new version alone, without the part already handed over.
- **Till sales only**: a Desk sale (Sales Invoice) or a web order does not count.
- **Draw once every till has sent its sales**: a sale that reaches the retailer's iVendNext after the draw is not in it.
- **One press reads the whole campaign.** On our test bench iVendNext answered 12,157 sales (2.7 MB) in under a fifth of a second to a service beside it. A press stops reading after 7 seconds and then writes nothing: split a campaign that large by till.
- **Returns** count only from the till, and only against their sale: goods brought back without the receipt take no entries off. A credit note made in Desk against the day's closing invoice takes no entries off.
- **The app never draws twice**; the manager role cannot delete a campaign. A person with write on campaigns can still add or remove a result row in the form, or change a drawn campaign through the API, and a System Manager can delete one and draw again; the campaign's history (its version log) shows every such change. Give the manager role only to people you trust.
- **A customer's entries** are not shown at the till or on the receipt before release 27.1.0 (step 1), nor for an order or a layaway plan.
- **Removing the app removes its campaigns.**
- **Blank hours from UTC** reads as UTC: a retailer west of UTC sets it.
- **The law.** A draw for customers may need a permit where you sell (a promotion permit in the UAE, for example), and some countries require a free way to enter; both are the retailer's. The app counts sales only.

## See also

[Desk action](desk_action.md) · [Gift card on spend](gift_card_on_spend.md) · [Copy one of our apps and adapt it](make_it_your_own.md) · guide chapter 9 (the extension points)
