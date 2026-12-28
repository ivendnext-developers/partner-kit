# S36: Duty-free allowance

This sample is a check before payment for an airport store. The store sells only to passengers with a valid boarding pass, and only up to each passenger's customs allowance. The cashier scans the boarding pass into **Sale details** on the sale. When the cashier presses **Checkout**, the app reads the pass and the sale. It refuses these sales, in words that the cashier can act on:

- a sale with no pass;
- a code that is not a boarding pass;
- a flight from another airport, or on another day;
- more of an item group than the allowance, counting what the passenger already bought for the same flight. An order counts once, as it stands now. What an exchange gives back comes off, from release 27.1.0.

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
- the settings record `Default` in *PP DFA Settings*: `airports`, `direction` (departing or arriving), `hours_from_utc`, `count_earlier_sales`. A store that differs has a record of its own, titled as its POS Profile;
- the allowances: *Duty-free allowance per passenger* (`pp_dfa_allowance`) and *Allowance counted in* (`pp_dfa_unit`) on each limited item group, and *Counts toward the duty-free allowance as* (`pp_dfa_counts_as`) on an item whose unit is not that measure;
- how the pass is read and judged: `legs`, `pass_problem`, `same_passenger`, `counted` and `over_allowance` in `dutyfree.py`;
- what happens if the service is down: the sale goes on, and *Sales to review* lists it. A retailer who must never sell past the allowance unchecked sets *When the service is down* to refuse on the check's record. The same setting decides while the app has no key that the site takes: the service answers 403, never a refusal of its own. For an app that CitiXsys hosts, **Test connection** on the check's record then tells the administrator to press **Connect again**. On your own server, correct `IVN_SHOP_KEY`;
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
- Sell a bottle of spirits with no boarding pass; the till stops it at **Checkout**.
- Scan the boarding pass into Sale details and try again.
- Close the till day when you are done.

## An exchange

The till asks about an exchange's new goods before it books the return.

- **From release 27.1.0** the question names what is coming back (`exchange_of`): the original sale and its lines. The service takes those lines off the count, so a passenger with 4 bottles of an allowance of 4 may swap one. It does so only when the original sale is on this passenger's pass for this flight: a bottle from an earlier trip makes no room on this one.
- **On release 26.12.0** the question does not say that goods are coming back. The original sale still counts in full, and a passenger at the allowance is refused a fair swap. The way round there: return the items first, then ring the new ones as a new sale with the same pass.

On both, the pass must be in **Sale details** again, on the exchange. On 26.12.0 the cashier scans it. From 27.1.0 **Sale details** opens with the first sale's values: the cashier saves them, or scans again when the flight changed or the first sale was made at another store. An exchange rung without its original sale takes what comes back off the count whichever flight it was bought for: ask for the receipt.

The same service answers both releases, and the retailer sets nothing.

## Versions

### 1.4.0

- **When the site refuses the app's key, the retailer's own setting decides.** With the key withdrawn, the app's user switched off or a right taken away, the service refused every sale with a boarding pass itself, so *When the service is down* could not let one go on. It now answers 403, before the key arrives too, and the site treats that as the service being down. A sale with no boarding pass is refused as before: that needs no read. ⚠ With the setting that the manifest ships (the sale goes on, flagged), an allowance is then not judged until somebody presses **Connect again**: *Sales to review* lists each sale.
- **Test connection** passes only where a sale could be judged: it reads the settings and the item groups, and asks for no item and for the sales on a pass that nobody holds. Before, it passed with a refused key.
- The service alone: in a copy, take `service/app.py` and `tests/` again, with the app's own `tests/test_app.py`. The manifest is unchanged (0.2.6).

### 1.3.0

- **A fair swap at the allowance goes through, from release 27.1.0.** The check now receives what an exchange gives back (`exchange_of`), and the service takes it off the count when the original sale is on the same pass. An exchange on release 26.12.0 is answered as before.
- **A changed order is judged without a guess, from release 27.1.0.** The check names the order that the change replaces (`changes_order`), and the service leaves out that one. Before, it could not tell which of two open orders was meant, and refused a fair change. It no longer reads the names of the customer's open orders there. On release 26.12.0 it works as in 1.2.0.
- As a container, the service finishes the call in hand before it stops for an update.
- The service alone: take `dutyfree.py` and `service/app.py`. The manifest is unchanged (0.2.6).

### 1.2.2

- **An item's cost, its suppliers and customers' own codes for it stay on the retailer's site.** For each item on the sale that was rung in another unit than its stock unit (a case, a pair), the service read the item's whole record and used two columns of its units table. Now it asks for those two columns by name, for all such items in one read. It kept nothing of what it received, and no answer changes. In a copy of this sample, take `service/app.py` and `tests/` again.
- The app is called *Duty-free allowance*. Manifest 0.2.6: the title, the description and the heading of the app's menu.

### 1.2.1

- **Each read of iVendNext may take 1.3 seconds, not 0.9.** A site that was slow for a moment made the check answer nothing in time, and the sale went on, flagged, without its allowance judged. The reads still fit in the check's 5 seconds.

### 1.2.0

- **An order counts once.** Before this version each till document counted alone (since 1.0.0). Goods paid for or ordered now and handed over later counted at the sale and again at the hand-over. A changed order counted beside the order it replaced, and the change itself was refused, even when only its date changed. A return took off one of the two. Now an order, a layaway plan or a sale paid in full counts once, as it stands now. On our test bench an order of 3 litres, changed to 2 and handed over, counted 7; it now counts 2. `dutyfree.py` `counted`; the recipe's table says what the till books for each.
- **Before a change is saved,** the till asks about the changed order while the old one still stands. The service leaves the old one out: it knows the question by the till's own reference for a change (`foc-…` in `sale_ref`). With two orders on one pass that can still change, the till does not say which one it is about, so the change must fit whichever it is: a fair change can be refused then, even of the date alone. When the customer has an open order that is not on this pass, nothing is left out, since the change may be adding the pass to that one.
- **Another seat is the same passenger.** A pass matches on the name, the booking, the airports, the flight, its day and the check-in number. The cabin, the seat and what follows the number are left out, so a pass printed again after a change of seat, or a phone's pass beside a paper one, no longer starts a new allowance. The check-in number tells apart two passengers of one name on one booking; a passenger checked in again under a new number starts a new allowance, as before.
- **A record for each kind of store.** A settings record titled as a POS Profile answers for its tills; *Default* answers for the rest. A departures store and an arrivals store can be on one site. The allowances on the item groups are for every store.
- **Less leaves the store.** The service reads the lines of the passenger's earlier sales in one call, and no longer the whole record of each, which held the customer and the payments. The pass goes in the body of that call and not in its address, which web servers keep in their logs.
- No new right and no new service: a site on an earlier manifest gets all of this from the service. Manifest 0.2.5 (words only).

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
