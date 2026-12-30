# S28: Merge counts and a customer's history

This app has two doors. A door is one of the ways that an app reaches the retailer's iVendNext, such as a Desk action or a till key. In Desk, a stock user ticks several draft stock counts and presses **Merge counts**. The app makes one new draft count with every item of the ticked counts, for the user to check and submit. A cashier presses **Customer history** with a customer on the sale, or a back-office user opens the page at an address that names a customer. Either one sees that customer's last sales: the date, the store, who served, and each discount.

**Industries:** every industry

## Start from it

```bash
ivn new acme_merge --from s28
```

## What to change

What a partner usually changes:

- **How the same item merges:** `Sum` or `Last` in the settings record *PP MHS Settings* (`merge.py` has the rule).
- **How many sales the page shows:** a number in the settings (10 by default, at most 50), which `history.py` reads.
- **What the page shows:** `service/history.html`, built with the design kit.
- **The words and refusals:** `merge.py` and `history.py`.
- **The roles:** **PP MHS Counts**, **PP MHS History** and **PP MHS Integration** in `manifest.json`.

More: the [recipe for merging](../../recipes/merge_documents.md) and the [recipe for the history page](../../recipes/customer_history_page.md).

**The customer sets:** the settings record named `Default` (*Sum* or *Last*, and the number of sales); who gets **PP MHS Counts** (those who merge) and **PP MHS History** (those who open the page). The **PP MHS Integration** role's rights are in the manifest (`role_rights`); the administrator gives none.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- On release 26.12.0, or when the app was installed there, switch Customer history on in POS Studio, under Apps. Add an item and a customer to the sale and press it; the till shows their last sales and who served.
- In Desk, tick two draft stock counts and press Merge counts; one new draft count has the items of both.
- We have not yet pressed the button on the Desk list and its dialog, or the till's Customer history key. We drove both only through the same server calls.
- Close the till day when you are done.

## Versions

### 0.3.6

- Opened in Desk with no customer, as from its row in the *Retail* menu (release 27.1.0), the history page says how to open it on the till. Before, it said to open the page from a customer, where nothing opens it. The manifest is unchanged: in a copy, take `service/history.html` again.

### 0.3.5

- **An opening invoice is no visit on the history page.** A customer's balance brought from the retailer's old system is a Sales Invoice with *Is Opening Entry* Yes, and the page showed it as a sale of its day. The manifest is unchanged: in a copy, take `history.py` and `service/app.py` again.

### 0.3.4

- **A request to count is not merged.** A draft that asks a store to count (*Cycle count planner* makes them) has made-up quantities at a rate of 0, and a merge would add them. If one is ticked, the press is refused and says which draft and row. Goods of no value keep their *Allow Zero Valuation Rate* in the merged draft. The manifest is unchanged.

### 0.3.3

- **An order is one visit on the history page.** The page showed an order, each change of it, a payment on it, its hand-over and the invoice that bills it as separate visits. It now shows the order as it was last changed. The app reads the lines of the back office's invoices to find the ones that bill a till order, with the Read the role already has. The manifest is unchanged.

### 0.3.2

- The page's copy of the design kit script is the kit's current one: a dialog that closes no longer takes the cursor back from a field the page has focused. No logic changed.

### 0.3.1

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 0.3.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later. The app drops write on Stock Reconciliation, because the service only creates drafts.

### 0.2.2

- The Merge counts button asks for no confirmation.

### 0.2.1

- The page no longer refuses a context it has seen: it may open again until the context expires.

### 0.2.0

- New app makes it into an app we host, for many sites (`Hosted` in `service/app.py`, `app.json`); the install makes a user for the app.

### 0.1.0

- First version in the kit: merged stock counts, and a customer's history on the till.
- The app treats a cut-short answer from a retailer's site as an unknown outcome, like a site that cannot be reached, and does not crash.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
