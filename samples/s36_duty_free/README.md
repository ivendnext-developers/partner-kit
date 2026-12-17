# S36: Duty-free allowance and boarding pass

This sample is a check before payment for an airport store. The store sells only to passengers with a valid boarding pass, and only up to each passenger's customs allowance. The cashier scans the boarding pass into **Sale details** on the sale. At **Pay**, the app reads the pass and the sale. It refuses these sales, in words that the cashier can act on:

- a sale with no pass;
- a code that is not a boarding pass;
- a flight from another airport, or on another day;
- more of an item group than the allowance, counting the passenger's earlier sales on the same pass.

The app allows everything else, and never judges a refund.

![The app's card in the App library](screenshots/01_app_library_card.png)

**Industries:** Travel retail

## Start from it

```bash
ivn new acme_dutyfree --from s36
```

## What to change

What a partner usually changes:

- the service's address: `allowed_urls` and the check's endpoint in `manifest.json` name the sample's test address; write your service's address;
- the settings record `Default` in *PP DFA Settings*: `airports`, `direction` (departing or arriving), `hours_from_utc`, `count_earlier_sales`;
- the allowances: *Duty-free allowance per passenger* (`pp_dfa_allowance`) and *Allowance counted in* (`pp_dfa_unit`) on each limited item group, and *Counts toward the duty-free allowance as* (`pp_dfa_counts_as`) on an item whose unit is not that measure;
- how the pass is read and judged: `legs`, `pass_problem` and `over_allowance` in `dutyfree.py`;
- the record type, field and sale-detail names: the `DFA_PREFIX` setting of the service (default `PP DFA`).

More: the [recipe](../../recipes/duty_free_allowance.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others. Customers: none.

**The customer sets:**

- their airports, and whether they sell to departing or arriving passengers;
- the allowances on their item groups;
- the POS Profiles of the airport stores that the check serves.

The customer sets no User Permissions on the app's user. The role's read rights on Item Group, Item and POS Invoice are in the manifest's `role_rights`.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- First, in iVendNext Desk, make the *Duty-free allowance settings* record `Default` with *Hours from UTC at the airport* (-5 for New York), so today's flights are the airport's today, not UTC's.
- Sell a bottle of spirits with no boarding pass; the till stops it at Pay.
- Scan the boarding pass into Sale details and try again.
- Close the till day when you are done.

## Versions

### 1.1.5

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 1.1.4

- *Try it at the till* starts with the *Duty-free allowance settings* record `Default` and the airport's hours from UTC: without it, the check reads the day in UTC, so in an American evening it refused today's boarding pass as *another day*. The service and the manifest are unchanged.

### 1.1.3

- The till's Sale details row reads *Boarding pass* and the settings read *Duty-free allowance settings*, through the manifest's `translations` block. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.3.

### 1.1.2

- The manifest, its Registered Application line and the refusal *…cannot read your store…* say store where they said shop. Manifest 0.2.2.

### 1.1.1

- The settings fields read *This store's airports* and *This store sells to passengers*. The refusals say *This store sells to passengers…* and, for a sale with no boarding pass, *…then try again* (the till's button is *Checkout*, not *Pay*). Manifest 0.2.1.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.0

- First version in the kit: a check before payment that reads the boarding pass and each passenger's allowance.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
