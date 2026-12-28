# S56: Guest ordering

This app lets guests order for themselves, from a QR code at the table or from a kiosk, to the table's check. At the table, a guest scans the table's QR code, reads the menu on their phone and sends an order. The order goes to that table's check on the till and waits for the server. At a kiosk, a counter-service guest orders on a tablet, sees an order code, and pays at the counter. Staff stay in charge: the app never sends anything to the kitchen, and the guest never pays in the app. The page asks for no name, phone or e-mail.

![The table card: the table's name, its QR code and Scan to order](screenshots/01_table_card.png)

**Industries:** Hospitality

## Start from it

```bash
ivn new acme_guest --from s56
```

## What to change

What a partner usually changes:

- **The page:** its look is the kit's guest-page template (`service/ivn-kit.css` and `service/guest.css`, copied beside the page: the tokens, dark mode by the device's setting, right to left). Your changes go in `service/page.css`, in the kit's tokens. The languages are the `WORDS` table in `service/page.js`; the dishes' names in a guest's language are the store's translations (the till's `item_names`).
- **The menu:** allergens from the retailer's records, in the service's menu read. Ask for each field by name, as `REGISTER_FIELDS` does: a register opened whole brings the sign-in name of everyone assigned to it. A dish's picture (its public file on the retailer's site) and its sizes (an Item for each size, named by its template) already reach the page: the page shows the picture or a plain tile, and a dish's sizes together under the dish.
- **The limits:** the course word, the most lines in an order, and the most of one dish (no limit unless the store sets one), on each row of `PP GOR Store` in `manifest.json`.
- **A new channel:** payment at the kiosk through the retailer's gateway, or a delivery or collection channel.
- **The record types' names:** `GOR_PREFIX` for the service.

Keep the rule that a guest's lines wait unsent. If an app could send them to the kitchen, anyone with a photo of a table card could have food cooked that nobody at the table ordered.

More: the [recipe](../../recipes/guest_ordering.md).

**Who needs a licence:** none for guests; servers need no licence beyond their till; a Desk user for the manager who makes the codes.

**The customer sets:**

- the till (its POS Profile) with **Table Service** ticked, its item groups and price list;
- the tables on the till's floor;
- one `PP GOR Settings` record for the company with a row per store (*Orders from the tables*, *Orders from the kiosk*);
- the role **PP GOR Manager**, for whoever makes the codes;
- one *PP GOR Code* for each table and kiosk, made with **Make code** and printed.

The app's user needs nothing: the install makes it (the manifest's `app_user_rights`). The user gets a separate Retail Permission that has only *open a check*, *add to a check* and *see the checks*, **Is Device User**, a row for every store (on the store's Table Service till, if it has one), and a Shift Profile.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- In Desk, press Make code on a table's code and open its link on a phone.
- Send an order from the phone; it waits on the table's check on the till.
- Close the till day when you are done.

The hosted service reserves 10 of the account's concurrent copies, shared by every store that installs it. Each copy keeps a menu read for two minutes, so on a busy evening the guests read the store once a copy rather than once a guest.

## Versions

### 1.3.5

- **A dish no longer loses its choices when a right is gone.** When the app's role loses *Read* on Item, iVendNext gives no error: it lists the dishes without their choices. The guest's page then showed none, the required ones too, and took a latte with no milk chosen. A field that does not come back is now a right that is missing: the page says that ordering is not available and to ask a member of staff, and no order is taken until the right is back.
- **Test connection says when the menu cannot be read.** It answered *Passed* whatever the site refused. It now reads the record types that a guest's menu needs (`readable` in `service/app.py`) and answers 403 when the site refuses one, or the app's key.
- The service alone: in a copy, take `service/`, `app.json`'s `package` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.3.4

- **The people assigned to a till are no longer read.** Up to 1.3.3 each menu read opened the store's register (its POS Profile) whole, and with it the sign-in name of everyone assigned to that till. The service kept none of it. It now asks for the register's currency and its item groups by name, in one read (`REGISTER_FIELDS` in `service/app.py`). The menu, its order and its prices are the same. In a copy of S56, take `service/app.py` again.
- The manifest's description names the roles and records as Desk shows them, and the app's own role has a plain name. Manifest 0.2.8.

### 1.3.3

Manifest 0.2.7.

- The manifest's description says *Is Device User*, the User record's check box for a till or a handheld (*Is POS User* before iVendNext release 26.12.0). No logic changed.

### 1.3.2

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get the app's user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.3.1

Manifest 0.2.5.

- Desk shows plain names (*QR code*, *Guest ordering settings*, *Guest ordering manager*, *Table card*) through the manifest's `translations` block. The stored names are unchanged: an installed site keeps its records.

### 1.3.0

Manifest 0.2.4. Needs POS build `2.1.0.697` or later.

- The page uses the kit's guest-page look (`guest.css` on `ivn-kit.css`): the kit's buttons, size chips and tokens in place of the page's earlier colors. So it follows the device's light or dark setting and reads right to left, and every control is at least 44px. The ordering steps are the same.
- A guest whose phone is set to a language the page has words for (not English) sees the dishes' and choices' names (and the dish a size belongs to) in that language where the store has translated them; the size label, the section heading and a choice group's label stay as written, read with the till's `item_names` (one call for up to 500 items, kept 2 minutes per store and language). A name the store has not translated, or a till that does not answer, shows the name as written. The till, the kitchen ticket and the receipt show the name as written, so a translated dish reads differently on the guest's phone.

### 1.2.3

Manifest 0.2.3. Needs POS build `2.1.0.697` or later.

- The menu's prices are read with the till's `item_prices`: one call for up to 500 items (was one call for each item), so a guest's menu loads faster. A dish the answer leaves out shows no price, a price of 0 shows 0.00 as before, and a busy store leaves the prices to the next read. A till older than build `2.1.0.697` does not know the call: the menu loads with no prices until the retailer updates.

### 1.2.2

Needs POS build 2.1.0.682 or later. Manifest 0.2.2.

- The manifest's `app_user_rights` make the app's user at the install, with a separate Retail Permission that has only *open a check*, *add to a check* and *see the checks*, **Is Device User**, a row for every store (on the store's Table Service till, if it has one), and a Shift Profile. So the administrator sets nothing up manually (a user already set up manually stays as it is).

### 1.2.1

Manifest 0.2.1.

- *Make code* on several records says *Print each card from its form's Print menu*, not *Print its card*.
- `role_rights` give **PP GOR Manager** *Read* and *Select* on *Retail Floor Place* and *Select* on *Warehouse*, so the people who make the codes need no Role Permissions step.

### 1.2.0

- The guest page reads like a menu: each dish has its picture (a plain tile where it has none), a dish sold in sizes shows once with its sizes together, prices carry the store's plain currency sign, and a running total sits beside *Send order* while the order stays in view.
- A menu priced more slowly than the read allows no longer stays blank. The service reads prices in as few calls as it can (1.2.3: one call for up to 500 items) and keeps a late menu only 2 seconds. The page asks again after 3 seconds, up to three times, and takes the prices into the menu the guest has open. For a store that answers *busy* or slowly, the service asks for those prices at the next read.
- The page tells the guest about a dish the till refuses at the add (sold out, or not sold now) in the till's words, naming the dish (*Not available now: Latte (sold out). Take it off to carry on.*).
- Sizes show cheapest first, and the cheapest is picked; a size's line on the order reads *Dish · Size*; the page scrolls an answer to *Send order* into view above the sticky panel.
- The page puts the retailer's words in a `<bdi>` inside a block set to the page's direction, never a guessed one (as S59 does).
- A link whose number is written in non-ASCII digits no longer works.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.1

- Orders from two guests at a free table go to one check with no wait; the limits on an order are blank unless the store sets them; a dish that sold out after the menu loaded says so.

### 1.0.0

- First version in the kit: a QR code at the table and a self-order kiosk, to the table's check.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
