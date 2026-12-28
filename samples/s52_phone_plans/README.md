# S52: Phone plans (`pp_tel`)

This app lets a phone retailer sell mobile plans from a telecom company at its tills, with the phone. Each retailer has a separate account with the telecom company. The cashier scans the phone and presses **Plans** to see the plans that fit it, with their prices. The cashier adds the chosen plan as a separate item, priced from the retailer's price list, which your service keeps in sync with the telecom company's prices. At Pay, the check confirms the plan with the telecom company. After payment, the app activates the plan and writes its number back to a row under the sale. A plan on an order, or paid for now and collected later, is activated once, when the till hands it over, and its row is under the hand-over's invoice, not the order.

**Industries:** Electronics and phones

**When to use it:** any link between the till and an outside system that prices something per retailer account and must hear about the sale afterwards, with the outside system confirming each customer at Pay. Examples are a telecom company's plans, an insurer's device cover and a utility's connection. Chapter 1c of the guide follows this sample step by step, from one system to the next ([How the data travels](../../guide/01c_how_the_data_travels.md)).

## Start from it

```bash
ivn new acme_plans --from s52
```

## What to change

What a partner usually changes:

- **The telecom company's calls:** `service/telecom.py`, the file you change for a real telecom company (plans, offers, activations).
- **The rules:** `service/plans.py` (the Plans message, the check's verdict, the activation work and the price changes).
- **The settings record:** `PP TEL Settings` in `manifest.json` (`telecom_account`, `telecom_key`, `plan_item_group`, `price_list`, `walk_in_customers`).
- **The activation record:** `PP TEL Activation` in `manifest.json`.
- **The stand-in telecom company:** `standin/telecom_api.py` and `standin/accounts.json`, to run the whole flow with no network.
- **The app's id:** `IVN_LIBRARY_APP` in `app.json`.

More: the [recipe](../../recipes/point_handler.md).

**The customer sets:**

- the retailer's telecom account and key, in the `Default` record of *PP TEL Settings*;
- the item group the plans are in: one item for each plan, with the telecom company's plan code as its item code;
- the price list the plans are sold from.

**The app's role needs:** nothing from the retailer's administrator. The install makes the role *PP TEL Integration* and a separate user for the app. It gives the role **read on POS Invoice**, the record type the feed follows. The manifest's `role_rights` give the rest: read on Item and Price List, and read, create and write on Item Price. **Needs POS build `2.1.0.691` or later:** on an earlier site, the install warns that `role_rights` is unknown and skips it, and gives the feed's user no read, so the events wait. The service's log says which record type the site refused (`ivn logs`) ([What goes where](../../guide/07_manifests.md#what-goes-where)).

## Run it

```bash
ivn check
ivn try
```

To run the whole flow with no network, start the stand-in telecom company:

```bash
python3 standin/telecom_api.py
```

## Try it at the till

- Scan a phone and press Plans; the till lists its plans.
- Add a plan as a separate line and press Checkout; the till confirms it with the telecom company.
- Close the till day when you are done.

## Limits to tell the customer

- An order that the back office delivers with a delivery note, with no hand-over at a till, activates nothing: the store activates that plan with the telecom company itself.
- A plan rung as taken now, on a phone collected later, is activated at the sale, without the phone's serial number. A plan handed over on another visit than its phone reads *Failed*.
- The check at Pay knows a plan by the settings' item group. While that group is blank or wrong, a plan is sold without being confirmed, and still activated after payment.

## Versions

### 0.3.1

- **Test connection says when the site refuses the app's key.** It passed with no key, a withdrawn one, or a right taken away, while no sale was judged. The test now reads the settings (the telecom company is not asked), with nothing kept from the last minute, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a right. What a sale is answered has not changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 0.3.0

- **An order activates its plan once.** Before, the plan was activated when the order was placed, again for each change of it, and again at the hand-over; the telecom company may bill each one. Now it is activated with the document the customer takes the goods on (`handed_over` in `service/plans.py`). A plan that 0.2.0 already activated on the order is not activated again.
- **A plan sold while the settings name no item group, or another one, is activated.** Before, it was sold and never activated, and nothing said so. The service now knows a plan by the telecom company's own list too, which it asks for once at the start of each pass; while the telecom company does not answer, the sales wait in the feed.
- The price sync leaves a price made for one customer, one supplier or one batch alone. It also leaves alone a price by the pack, one that has ended and one that has not started. Before, it could take such a price for the list's own and change it.

### 0.2.0

- The role's rights beyond the feed's read move into the manifest (`role_rights`), so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 0.1.0

- First version in the kit: a telecom company's plans sold with the phone, priced, checked at Pay and activated after payment.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The app treats a cut-short answer from a retailer's site as an unknown outcome, like a site it cannot reach, and never crashes.
