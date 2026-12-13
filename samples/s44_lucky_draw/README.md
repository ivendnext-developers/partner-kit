# S44: Lucky draw (`pp_ldw`)

This app runs a lucky draw: customers earn entries by what they spend, and the app draws the winners fairly. A retailer runs a *shop and win* campaign, where, for example, every 200 spent at its tills during the campaign is one entry. After the last day, the app draws the winners. The retailer makes a campaign in Desk: its days, its tills, the spend for one entry, the customer groups that take part, how many winners and reserves, and the prize. A manager presses **Count entries** to see how the campaign is going. After the last day, the manager presses **Draw winners** once. The app then draws the winners and reserves, one prize per customer, with the same chance for each entry, and writes the results on the campaign. A sale counts only when the cashier has added the customer; a till's walk-in customer is never an entry.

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

**The customer sets:** the campaign itself, and who has the role **PP LDW Manager** (whoever runs the campaigns).

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- In Desk, make a campaign that runs today.
- Tell the customer about the rule at every till: on each till's POS Profile, in *Receipt Footer*, add a line with the rule, such as *One entry in this month's draw for every 2,000 spent on your name.* A walk-in sale is never an entry, and the till does not say how many entries a sale earned.
- Sell more than the spend for one entry to a customer in the campaign's group.
- In Desk, press Count entries on the campaign; the sale is counted, and while the campaign runs the answer says from which day to draw.
- Close the till day when you are done.

## Versions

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
