# S44: Lucky draw (`pp_ldw`)

This app runs a lucky draw: customers earn entries by what they spend, and the app draws the winners fairly. A retailer runs a *spend and win* campaign, where, for example, every 200 spent in one sale at its tills during the campaign is one entry. Each sale is counted alone: small sales do not add up. An order counts once, on the day it is placed; handing its goods over gives no entry. After the last day, the app draws the winners. The retailer makes a campaign in Desk: its days, its tills, the spend for one entry, the customer groups that take part, how many winners and reserves, and the prize. A manager presses **Count entries** to see how the campaign is going. After the last day, the manager presses **Draw winners** once. The app then draws the winners and reserves, one prize per customer, with the same chance for each entry, and writes the results on the campaign. A sale counts only when the cashier has added the customer; a store's walk-in customer (the *Cash Customer* of its Warehouse, or the customer a till's POS Profile names) is never an entry.

![What the install will change, read before you consent](screenshots/01_install.png)

**Industries:** Fashion and footwear, Thrift and resale

**When to use it:** a rule the retailer keeps decides something from many of its records (here, a campaign's sales), a person decides when, and the answer belongs on one record the retailer can keep and show.

## Start from it

```bash
ivn new acme_draw --from s44
```

## What to change

What a partner usually changes:

- **The rule:** `draw.py`, the pure core: how a sale earns entries (per item bought, double days, one entry per customer per day) and how the winners are drawn.
- **The campaign's fields and the results:** `PP LDW Campaign` and `PP LDW Result` in `manifest.json`.
- **The prize:** what a winner gets, written on the results by `service/app.py` (a gift card or loyalty points instead of a prize handed over).
- **The prefix:** `LDW_PREFIX` for the service, and the prefix your copy is made under.
- **Your address:** `allowed_urls` in `manifest.json`.
- **The app's id:** `IVN_LIBRARY_APP` in `app.json`.

More: the [recipe](../../recipes/lucky_draw.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others. Customers: none.

**The customer sets:** the campaign itself, and who has the role **PP LDW Manager** (whoever runs the campaigns).

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- In Desk, make a campaign that runs today.
- Tell the customer about the rule at every till: on each till's POS Profile, in *Receipt Footer*, add a line with the rule, such as *One entry in this month's draw for every 2,000 spent in one sale. Ask the cashier to add your name.* A walk-in sale is never an entry, and the till does not say how many entries a sale earned. On a site at release 27.1.0 or later, see *Say it at the till* instead.
- Sell more than the spend for one entry to a customer in the campaign's group.
- In Desk, press Count entries on the campaign; the sale is counted, and while the campaign runs the answer says from which day to draw.
- Take an order for the same customer, hand it over, and press Count entries again: the order is counted once.
- Close the till day when you are done.

## Say it at the till (release 27.1.0 or later)

The service already answers the extension point `earn` ([the earn page](../../contracts/pages/earn.md)): after a sale is booked, the till asks it once and shows on the screen after Pay, under the change due, and in the receipt's footer, how many entries the sale earned in each running campaign (*Prize draw: 3 entries in Summer draw 2026.*, one line a campaign, at most three), or *Prize draw: Spend AED 50.00 more for an entry.*, or, for a walk-in sale on a till a running campaign takes, *Prize draw: No entries: no customer on this sale.* It counts as *Count entries* does, for this one sale, and writes nothing; a walk-in is the till's own anonymous customer. A named customer's sale outside a campaign's tills, groups or days prints nothing for that campaign. An order or a layaway plan prints no line, because the till does not ask for one, though it counts.

The manifest does not ask for it yet, because a site before release 27.1.0 refuses the whole install of a manifest that names `earn`. On a site at release 27.1.0 or later, append this row to `extension_subscriptions`, add its address to `allowed_urls`, change the description's last sentence to say the till now says it, and raise the manifest's version:

```json
{"key": "earn", "point": "earn", "label": "Prize draw", "endpoint_url": "https://host.docker.internal:8125/ivendnext/earn", "timeout_seconds": 5}
```

If you run the service yourself, it checks the call with the secret the install or the update gives that row: set it as `PP_EARN_SECRET`. A hosted copy is handed it at connect. To see it, ring a sale for a named customer in a running campaign: the line shows on the screen after Pay and prints in the receipt footer. With the line at the till the receipt-footer rule is optional; keep it on a register that prints the receipt at once or sells offline, because that paper is printed before the answer and lacks the line (a reprint carries it).

## Versions

### 1.4.0

- **A disabled customer has no entry and cannot win.** The service counted every named customer, one the retailer had switched off (**Disabled** on the customer) or erased included, and drew them: an erased winner reads *Erased* and nobody can call them. Now the customers who are disabled when the button is pressed are left out, and the answer says so: *"Drew 3 winners from 9 entries. Left out: 10 entries of 3 customers marked Disabled."* The campaign keeps how many in **Customers left out**.
- **A draw already made is not touched,** and **Count entries** still finds the same sales in it when a customer is disabled later. The fingerprint is of every sale's entries, and an entry keeps its number, so a drawn number can be higher than the entries drawn from: only the pool of the draw is smaller (`taking_part` and `draw` in `draw.py`). The results still copy a winner's name and contacts at each save, so a winner who is erased later reads *Erased* there, as before.
- **One new right, *Select* on Customer,** so the retailer agrees once, at the update. The service asks for the campaign's sales by a field of their customer (`["customer.disabled", "=", 1]`, `disabled` in `service/app.py`): only names come back, no phone and no e-mail. On a site not updated the count is as before.
- Manifest 0.5.0. In a copy, take `draw.py` and `service/app.py` again, and add the field and the right to your manifest.

### 1.3.1

- **Test connection says when the site refuses the app's key.** With no key, a withdrawn one, or a *Read* right taken away, **Count entries** and **Draw winners** say that the app is not set up yet, or may not read the sales, and the till's line after payment stays empty; the test still said *Passed*. It now reads the record types that a call there reads (`readable` in `service/app.py`), asked for a record that is not there, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a *Read* right. The test writes nothing, so a lost right to write does not show. A site not updated to 1.3.0 passes without *Read* on Warehouse, as it counts without it. Nothing else the service answers has changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.3.0

- **A sale to nobody no longer gives entries, and nobody can win.** Up to 1.2.0 only the customer named on a till's POS Profile was left out, but the till rings a sale with no customer on it on the *Cash Customer* of the store's Warehouse. Where the two differ, every anonymous sale gave its entries to that one customer, who could win a prize. Both are now left out.
- **A campaign still open** loses those entries at its next press. **A campaign already drawn stays as it is,** and **Count entries** still checks it by the count it was drawn from (`NAMED`, `ONCE` and `ALONE` in `draw.py`). If a result names a store's walk-in customer, give that prize to the first reserve yourself.
- **The app's role reads Warehouse** (that one field, asked for by name). That is a new right, so the retailer agrees to it once, at the update. On a site not updated, the count is as before.
- The install text and the left menu use plain names. Manifest 0.4.0. In a copy, take `draw.py` and `service/app.py` again and add the right to your manifest.

### 1.2.0

- **An order counts once.** Before this version each till document counted alone, so goods paid for now and handed over later gave entries at the sale and again at the hand-over (also when they were bought before the campaign), a changed order counted again at each change, and a return took off one set only (since 1.0.0). Now an order, a layaway plan or a sale paid in full counts once, on the day it was placed, at its total as it stands now; its hand-over gives no entry, a changed order counts as it was last changed (also after the last day), and a canceled one for nothing. A layaway plan given up with nothing paid back leaves no cancel document, so it keeps its entries. On our test bench an order of 650 changed to 850 and handed over gave 11 entries at 200 for one; it now gives 4. `draw.py` `orders_once`; the recipe's table says what the till books for each.
- **A campaign still open** is counted by the new rule at its next press, so its entries can go down.
- **A campaign already drawn stays as it is.** **Count entries** on it now writes nothing: it says whether its sales still give the entries it was drawn from, and to check each winner's sale when they do not. A campaign an earlier version drew is checked by that version's own count.
- The campaign's words, the install text and the receipt line say that each sale is counted alone. **Phone taken at the till** is a column of the results. A duplicated campaign starts empty: *Open*, with no counts and no results. *Hours from UTC at the shop* reads *at the store*.
- The reads are made side by side, and a long list of tills is cut to a site's 4,094-byte request line (a campaign that listed some 100 tills could not be counted). No new right and no new service: a site on an earlier manifest gets the count from the service. Manifest 0.3.0.

### 1.1.5

- Answers the extension point `earn` at `/ivendnext/earn` (*Say it at the till*). Manifest unchanged (0.2.4): add the `earn` row on a site at release 27.1.0 or later.

### 1.1.4

- The confirm of *Draw winners* says the draw runs only after the campaign's last day. A press before then says *Nothing was drawn* and the day to draw from, written *1 Jan 2027* (it read *2026-12-31*). *Count entries* names that day too while the campaign runs. In a test at a Kenyan pharmacy, the manager confirmed *Draw now?* and was refused after *Yes*: Desk opens the confirm before it asks the service, and no button condition reads today's date.
- The install text tells the retailer to add a line with the rule to each till's receipt footer. Manifest 0.2.4.

### 1.1.3

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get the app's user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.1.2

- Each result also shows the phone and e-mail the till took (*Phone taken at the till*, *E-mail taken at the till*): a customer added at the till keeps them there and has no mobile, so a winner made at the till had no contact on the result. Manifest 0.2.2. The service is unchanged.

### 1.1.1

- Desk shows plain names (Lucky draw campaign, Lucky draw result) through the manifest's `translations` block, so a search for *lucky draw* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.1.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later. The manager's lookups are the same rights, now in the manifest (read, not select, on Company: the form fetches the currency from it).

### 1.0.1

- Winners and reserves have no upper limit.

### 1.0.0

- First version in the kit: entries by spend from the retailer's till sales, and a fair draw of the winners and reserves, once.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say the install makes a separate user for the app (POS 2.1.0.667 or later).
