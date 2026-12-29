# S47: Customers by store (`pp_cbs`)

This app decides at which stores each customer group may buy. The retailer sets the rules. For example, account customers buy only at the store that keeps their account, a trade group only at the trade counters, and staff only at the staff store. When the cashier puts a customer on a sale at any other store, the till takes the customer off the sale and shows the retailer's words. No way of charging or booking a new sale (the card push, a wallet, the payment itself, a layaway or order deposit) takes payment for that customer there. The app never asks about a group with no rule, or about the walk-in customer.

![What the install will change, read before you consent](screenshots/01_install.png)

**Industries:** every industry

**When to use it:** a rule about the customer decides where they may buy, and iVendNext keeps the rule itself, in Desk.

## Start from it

```bash
ivn new acme_stores --from s47
```

## What to change

What a partner usually changes:

- **The rule's reach:** `PP CBS Rule` (one per customer group) and its table `PP CBS Rule Place` in `manifest.json`; the rule that decides is `deciding` in `storerules.py`. A rule per customer, from a field you add to Customer, needs read on Customer for the app's user.
- **A code instead of a refusal:** answer `challenge` in `storerules.py` for a customer from another store.
- **When the service is down:** the capture's down answer in `manifest.json` is `allow_and_flag`; `refuse` stops every pick while the service is down.
- **The record type's name:** `CBS_PREFIX` (default `PP CBS`).
- **Your service's address:** `allowed_urls` in `manifest.json` names the sample's test address; write your service's address there.

More: the [recipe](../../recipes/customers_by_store.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:** the rules, one per customer group, naming the stores or POS Profiles where that group may buy, and the words the cashier reads.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Choose a customer whose group may not buy at this store; the till takes the customer off the sale, with the reason.
- Close the till day when you are done.

## Versions

### 1.1.4

- **A rule stays with its customer group when the group is renamed in Desk.** iVendNext moves the rule's *Customer group* to the new name and leaves the rule's own name. A record type named by a field (`"autoname": "field:customer_group"`) writes its own name back into that field at each save, so the first save after a rename pointed the rule at a group that no longer existed, and the till stopped applying the rule to that group, with no word to anyone. A property setter in the manifest now names each new rule by a number (`format:RULE-{#####}`), and `title_field` heads it with its group. Rules that a site already has keep their names.
- **Put right a rule that was lost:** its *Customer group* names a group that is gone. After the update, open it, pick the group and save.
- The app's own menu in Desk is headed *Customers by store*: the prefix has its plain name in `translations`.
- The manifest alone (manifest 0.2.3): the service is unchanged. In a copy, take the title, the property setter and the menu's word, and never read a rule by its record name.

### 1.1.3

- **Test connection says when the site refuses the app's key.** It passed with no key, a withdrawn one, or a right taken away, while no customer was judged. The test now reads the rules and the customer groups, with nothing kept from the last minute, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a right. What a customer is answered has not changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.1.2

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get the app's user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.1.1

- Desk shows plain names (Customers by store rule) through the manifest's `translations` block, so a search for *customers by store* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.1.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.1

- The description and README stop telling the retailer to lock *Customer Group*: who may move a customer is the customer's choice.

### 1.0.0

- First version in the kit: at which stores each customer group may buy.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say the install makes a separate user for the app (POS 2.1.0.667 or later).
