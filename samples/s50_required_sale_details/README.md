# S50: Required sale details (`pp_rsd`)

This app makes a customer group give some sale details before they pay. The retailer decides which details each group must give: an account customer's purchase order number, an insured patient's policy number, a contractor's project. When the cashier presses **Checkout** and a detail the customer's group needs is empty, the till refuses the sale in the retailer's words. The cashier fills the detail under the sale's details and taps **Checkout** again.

![The sale refused at Checkout in the rule's words](screenshots/required-sale-details-refused.png)

It can also check who buys on account (*Account buyers*). The retailer keeps a list of people for each account customer, and the till leaves **On Account** out when the buyer named on the sale is not on that customer's list. Cash and cards stay.

![At the till: On Account left out, because the buyer typed is not on this account's list](screenshots/required-sale-details-buyers-till.png)

**Industries:** every industry

**When to use it:** a sale detail matters for some customers only. The *Required* switch on a Sale Attribute applies to every customer on every till; this app applies it only to the groups and tills the retailer names.

## Start from it

```bash
ivn new acme_details --from s50
```

## What to change

What a partner usually changes:

- **What is checked:** `missing` and `on_check` in `details.py` (the value and not only its presence; a detail per line, which the check sends as `line_attributes`).
- **The rule's reach:** `deciding` in `details.py` (a rule per customer, from a field you add to Customer, or per terminal, which the check sends as `pos_terminal`).
- **The rule's fields:** `PP RSD Rule`, `PP RSD Rule Detail` and `PP RSD Rule Profile` in `manifest.json`.
- **Who may buy on account:** `judge` in `buyers.py` (a limit for each day, a list for each branch) and the `PP RSD Account Buyer` row in `manifest.json`.
- **Your address:** `allowed_urls` in `manifest.json`.
- **The app's id:** `IVN_LIBRARY_APP` in `app.json`.

More: the [recipe](../../recipes/required_sale_details.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:**

- the sale details themselves: one **Sale Attribute** for each, switched on, with no default value and its *Required* switch left off;
- one *Required sale details rule* (`PP RSD Rule`) for each customer group that needs one;
- who may change a customer's group;
- for account buyers: a sale detail for the buyer, such as *Buyer*, chosen in *Account buyers settings*; the role *Account buyers* for the clerk who keeps the lists; and one *Account buyers* record for each customer that sends a list.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- First, in Desk: if the site has no *Sale Attribute* for the detail, make one (switched on, *Required* off, no default). Then make a *Required sale details rule*: *Customer group*, the detail under *Sale details needed*, your till under *Only at these POS Profiles*, and *Words the cashier reads*. The app installs no rule, so until then every sale goes through.
- Choose a customer in that group and press Checkout; the till stops it with your words.
- Fill the detail in Sale details and press Checkout again.
- For account buyers: make a *Sale Attribute* named *Buyer*, choose it in *Account buyers settings*, and make an *Account buyers* record for a customer with one name on it. Your till needs a payment method of type *On Account*. Wait a minute, then sell to that customer: with another name in *Buyer*, the payment screen dims **On Account** and says why.
- Close the till day when you are done.

## Versions

### 1.2.2

- **A rule and a list of buyers stay with their customer group and their customer when either is renamed in Desk.** iVendNext moves the record's *Customer group* or *Customer* to the new name and leaves the record's own name. A record type named by a field (`"autoname": "field:customer"`) writes its own name back into that field at each save. So the first save after a rename pointed the record at a name that no longer existed: the till stopped applying the rule to that group, and stopped checking who buys on that customer's account, with no word to anyone. Property setters in the manifest now name each new record by a number (`format:RULE-{#####}`, `format:BUYERS-{#####}`), and `title_field` heads it with its group or customer. Records that a site already has keep their names.
- **Put right a record that was lost:** its *Customer group* or *Customer* names one that is gone. After the update, open it, pick the right one and save.
- The manifest alone (manifest 0.3.2): the service is unchanged. In a copy, take the property changes, and never read a record by its name.

### 1.2.1

- **Test connection says when the site refuses the app's key.** It passed with no key, a withdrawn one, or a right taken away, while no sale was judged. The test now reads the rules, the customer groups and the setting, and, where the retailer lists its account buyers, what those lists ask for, with nothing kept from the last minute, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a right. What a sale is answered has not changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.2.0

- *Account buyers*: a list for each customer of who may buy on its account, by name or number, with a last day and a largest sale if wanted. The till leaves the *On Account* methods out for anyone else. New: `buyers.py`, two record types and a setting, two save rules, the role `PP RSD Account Buyers`, and read on Mode of Payment and Warehouse for the app's user. Nothing changes until the retailer chooses the buyer's detail, or on a site that has not updated. Manifest 0.3.0; 0.3.1 gives the app's own left menu its plain heading.
- The app's own refusal ends *then Checkout*, as the till's button reads (it said *then Pay*).

### 1.1.3

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get the app's user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.1.2

- *Try it at the till* starts with what to set in Desk first (the *Sale Attribute*, and a *Required sale details rule* for the customer's group): the app installs no rule, so a first sale went straight through. Words only; no service or manifest changes.

### 1.1.1

- Desk shows plain names (Required sale details rule) through the manifest's `translations` block, so a search for *required sale details* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.1.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.0

- First version in the kit: the details a customer group gives before paying.
- On POS 2.1.0.669 the till asks for the details on the exchange screen and on orders and quotes too, so the work-arounds are for an earlier build only.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
