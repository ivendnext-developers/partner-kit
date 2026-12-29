# S46: Payment method rules (`pp_pmr`)

This app decides which payment methods each customer group may use at the till. The retailer sets the rules. For example, customers who order through a delivery platform pay only by that platform's method, only account customers may buy on account, and a group that settles in dollars pays only in dollars. When the cashier presses **Checkout**, the app dims every other method on that sale's payment screen and shows the retailer's reason beside it. A method can also pay only from a minimum sale, for example Loyalty Points from 2,000. The app never checks a refund.

![What the install will change, read before you consent](screenshots/01_install.png)

**Industries:** every industry

**When to use it:** a rule about the sale's customer decides which payment methods the till may take, and iVendNext keeps the rule itself, in Desk.

## Start from it

```bash
ivn new acme_paymethods --from s46
```

## What to change

What a partner usually changes:

- **The report named by the card's title:** `PP PMR Rules` and its word in `translations` (*Payment method rules*) carry the card's title, so Desk's search finds the app by it; change them together with the title.
- the rule's reach: a rule per POS Profile or per terminal (the check sends `pos_profile` and `pos_terminal`), or per customer, from a field you add to Customer, in `payrules.py`;
- amounts: a method from an amount is a method row's *From a sale of* already; cash up to a limit, or on account up to the customer's credit left, are yours to add;
- refunds: a refund only to the methods that paid the sale (the check sends `return_of.paid_by` on a return); keep store credit open, or every exchange is refused;
- the service's address: `allowed_urls` and the check's endpoint in `manifest.json` name the sample's test address; write your service's address there;
- the rule record type's prefix: the `PMR_PREFIX` setting of the service (default `PP PMR`).

More: the [recipe](../../recipes/payment_method_rules.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:** the rules in *Payment method rule* (`PP PMR Rule`), one per customer group that needs one, each with its *Mode of Payment* records. The role **PP PMR Integration** gets its read on Customer Group from the manifest (`role_rights`). Loyalty Points must be one of the till's payment methods for a minimum sale to apply to it.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Choose a customer in a group with a rule and press Checkout; the methods it may not use are dimmed, with the reason.
- Close the till day when you are done.

## Versions

### 1.2.5

- **A rule stays with its customer group when the group is renamed in Desk.** iVendNext moves the rule's *Customer group* to the new name and leaves the rule's own name. A record type named by a field (`"autoname": "field:customer_group"`) writes its own name back into that field at each save, so the first save after a rename pointed the rule at a group that no longer existed, and the till offered that group every payment method again, with no word to anyone. A property setter in the manifest now names each new rule by a number (`format:RULE-{#####}`), and `title_field` heads it with its group. Rules that a site already has keep their names.
- **Put right a rule that was lost:** its *Customer group* names a group that is gone. After the update, open it, pick the group and save.
- The app's own menu in Desk is headed *Payment method rules*: the prefix has its plain name in `translations`.
- The manifest alone (manifest 0.3.4): the service is unchanged. In a copy, take the title, the property setter and the menu's word, and never read a rule by its record name.

### 1.2.4

- **Test connection says when the site refuses the app's key.** It passed with no key, a withdrawn one, or a right taken away, while no sale was judged. The test now reads the rules and the customer groups, with nothing kept from the last minute, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a right. What a sale is answered has not changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.2.3

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get the app's user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.2.2

- A search in Desk for the card's title, *Payment method rules*, now finds the rules: the manifest adds a Report Builder report, *PP PMR Rules*, worded with the title in `translations`. Who sees a rule still depends on the read right on the record. Manifest 0.3.2.

### 1.2.1

- Desk shows plain names (Payment method rule) through the manifest's `translations` block, so a search for *payment method rule* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.3.1.

### 1.2.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.1.0

- A payment method can pay only from a minimum sale (From a sale of); below it the till leaves the method out and says the amount needed.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 1.0.0

- First version in the kit: which payment methods each customer group may use at the till.
