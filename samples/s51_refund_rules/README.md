# S51: Refund rules (`pp_rfr`)

This app decides how the till pays a refund back. The retailer sets the rules. A return against a sale goes back only by the payment methods that paid that sale, plus the retailer's store credit and any method the retailer always allows. A return without its sale goes back only by the methods the retailer names. It can also refuse a line that was sold at a discount, and ask for approval by the refund's amount: from one amount a manager signs in at the till, from another a *Refund approval* is approved in Desk first. When the cashier opens a refund, the till dims the methods the rules leave out and shows the reason, or refuses the refund in the app's words.

![What the install will change, read before you consent](screenshots/refund-rules-install.png)

**Industries:** every industry

**When to use it:** a sale paid by card alone must not be refunded in cash, a no-receipt return must go to store credit, goods sold at a discount are not refunded, or the size of a refund decides who approves it. The *Allowed in Returns* switch on a payment method applies to every refund alike; this app looks at the sale the till refunds. If each store refunds only its sales, you need no app: leave *Use inter-store transactions* off in Retail Setting (the default). A till then opens only the sales of its store for a return against a sale (a layaway plan's refund is payable at any store of the company).

## Start from it

```bash
ivn new acme_refunds --from s51
```

## What to change

What a partner usually changes:

- **Whole sales only:** refuse a return that does not take back every line of its sale (`on_check` in `refunds.py`; read the sale's lines with the app's user).
- **A rule per store or customer group:** the check sends `store`, `pos_profile` and `customer_group`.
- **A refund outside the rules:** answer `approve` to ask a manager. An approval carries no list of methods taken off, so ask from the second check (`on_approval`).
- **Who approves what in Desk:** the workflow in `manifest.json`: one **Approve** step per role, each with its amount. The retailer changes it too.
- **An exchange of a discounted item:** the check cannot tell an exchange from a refund, so both are refused. To send them to store credit instead, take the other methods off rather than refuse.
- **Your service's address:** every `host.docker.internal` address in `manifest.json` is the sample's test address; write your service's address there.
- **The words:** the sentences the cashier reads, in `refunds.py`.
- **When your service is down:** `allow_and_flag` in `manifest.json` lets the refund go on and flags it; `refuse` stops every refund.

More: the [recipe](../../recipes/refund_rules.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:** the settings record *Refund rules settings* (`PP RFR Settings`), named `Default`: *Refund by the sale's own methods*, the *Store credit method* (a Mode of Payment of type Store Credit, kept enabled), any *Always allowed* methods, and the methods for a return *Without its sale*. Each of these is blank until the retailer sets it: *No refund of a line sold at a discount*, *Manager approves at the till from*, *Refund approval in Desk from* and the currency of the two amounts. For either amount, tick *May ask for a manager's approval* on the check *Refund approvals* in Retail Extension Subscription, and give the managers *May Approve a Partner's Check* and write access to *Retail Override Request*: without the tick, a refund that needs a manager goes on, flagged. For the second, give people the roles *Refund requester*, *Refund approver (store)* and *Refund approver (head office)*, and set the amounts in the workflow. Give each requester and store approver a **User Permission** for their store's *Warehouse*, or they see every store's requests; where a store refunds another store's sales, a requester who is not kept to one store raises those. On each POS Profile, tick *Allowed in Returns* for the store credit method and each card method a refund may go back to.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Return an item from a sale paid by card; the refund dims the methods the rules leave out, with the reason.
- Tick *No refund of a line sold at a discount*, sell an item at 10% off and return it: the refund is refused and names the item. On release 27.1.0, do the same with a price typed below the list.
- Set *Refund approval in Desk from* and return an item above it: the refusal names the sale and the amount. Raise the *Refund approval*, approve it as someone else, and try the refund again.
- Close the till day when you are done.

## Versions

### 1.1.2

- **From release 27.1.0 a line sold below its list price counts as sold at a discount.** A cashier types 90 for a jacket that lists at 100: until now the return was sent no discount, so with *No refund of a line sold at a discount* on the jacket was still refunded. From release 27.1.0 the till sends each line's own list price (`list_minor`), and the service compares the two. A pricing rule that sets a lower price counts the same way. A price at the list or above it, and an item with no list price, are refunded as before.
- A site on release 26.12.0 sends no list price, and nothing changes there. From the day it moves to 27.1.0, items it sold before the move are judged this way too: tell the retailer first.
- The service alone: no new right, and the manifest is unchanged. In a copy, take `below_list`, `discounted` and `_discount_answer` in `refunds.py`, with their tests.

### 1.1.1

- **Money paid back on an order that now costs less counts too.** Two cables ordered and paid, 200; one taken off, its 100 paid back at the till; then the other brought back. The sale has had 200 back. Until now the refund was judged at 100, so it passed a limit of 150 with nobody asked. An order changed more than once, and a layaway plan's credit, count the same way.
- **A canceled order or layaway plan counts for the money that went back,** not for all that was held for its goods. A cancel booked outside the till that paid out less than it held made the next refund ask a manager too early.
- The service alone, with two reads more on an order's refund and three on a plan's, all of *POS Invoice*. No new right, and the manifest is unchanged. In a copy, take `went_back` in `refunds.py` and `standing` in `service/app.py`, with their tests.

### 1.1.0

- **No refund of a line sold at a discount** (a setting, off as shipped): a line discount, a coupon, a promotion or a share of a discount off the whole sale. An order or a layaway plan canceled before its goods were handed over is still paid back.
- **Approval by the refund's amount** (two settings, blank as shipped): from one amount a manager who is not the cashier signs in at the till; from another the refund waits for a *Refund approval* in Desk, with a workflow the retailer may change. Earlier refunds of the same sale count.
- A second check, *Refund approvals* (`/rfr/approve`), with its own secret: `IVN_APPROVE_SECRET` if you run the service for one retailer. The first check's entry has not changed, so an update leaves it on. The update switches the second on for every POS Profile: if the first answers only some, choose the same ones on the second.
- New rights: *Read* on *POS Invoice* for the app's user and for the three new roles, which also pick a store (*Select* on *Warehouse*). The service writes nothing.
- One call's reads share one connection and stop in time for the till (`keepopen.py`).
- The app's own menu in Desk is headed *Refund rules*. Manifest 0.2.0.

### 1.0.4

- **Test connection says when the site refuses the app's key.** It passed with no key, a withdrawn one, or a right taken away, while no sale was judged. The test now reads the settings, with nothing kept from the last minute, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a right. What a sale is answered has not changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.0.3

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get the app's user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.0.2

- The tests check that a refusal or a refund gives a reason and names the methods kept, not the sentence. So you can change the words in `refunds.py`, and the tests stay green. The refusal when nothing is set is `NOTHING_SET`. The manifest is unchanged.

### 1.0.1

- Desk shows plain names (Refund rules settings, Refund method) through the manifest's `translations` block, so a search for *refund* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.1.1.

### 1.0.0

- First version in the kit: a refund goes back by the methods that paid its sale.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say the install makes a separate user for the app (POS 2.1.0.667 or later).
