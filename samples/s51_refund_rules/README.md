# S51: Refund rules (`pp_rfr`)

This app decides how the till pays a refund back. The retailer sets the rules. A return against a sale goes back only by the payment methods that paid that sale, plus the retailer's store credit and any method the retailer always allows. A return without its sale goes back only by the methods the retailer names. When the cashier opens a refund, the till dims the methods the rules leave out and shows the reason, or refuses the refund in the app's words.

![What the install will change, read before you consent](screenshots/refund-rules-install.png)

**Industries:** every industry

**When to use it:** a sale paid by card alone must not be refunded in cash, or a no-receipt return must go to store credit. The *Allowed in Returns* switch on a payment method applies to every refund alike; this app looks at the sale the till refunds. If each store refunds only its sales, you need no app: leave *Use inter-store transactions* off in Retail Setting (the default). A till then opens only the sales of its store for a return against a sale (a layaway plan's refund is payable at any store of the company).

## Start from it

```bash
ivn new acme_refunds --from s51
```

## What to change

What a partner usually changes:

- **Whole sales only:** refuse a return that does not take back every line of its sale (`on_check` in `refunds.py`; read the sale's lines with the app's user).
- **A rule per store or customer group:** the check sends `store`, `pos_profile` and `customer_group`.
- **A refund outside the rules:** answer `approve` to ask a manager. An approval carries no list of methods taken off.
- **Your service's address:** every `host.docker.internal` address in `manifest.json` is the sample's test address; write your service's address there.
- **The words:** the sentences the cashier reads, in `refunds.py`.
- **When your service is down:** `allow_and_flag` in `manifest.json` lets the refund go on and flags it; `refuse` stops every refund.

More: the [recipe](../../recipes/refund_rules.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:** the settings record *Refund rules settings* (`PP RFR Settings`), named `Default`: *Refund by the sale's own methods*, the *Store credit method* (a Mode of Payment of type Store Credit, kept enabled), any *Always allowed* methods, and the methods for a return *Without its sale*. On each POS Profile, tick *Allowed in Returns* for the store credit method and each card method a refund may go back to.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Return an item from a sale paid by card; the refund dims the methods the rules leave out, with the reason.
- Close the till day when you are done.

## Versions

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
