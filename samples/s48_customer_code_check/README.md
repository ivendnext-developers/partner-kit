# S48: One-time code check (`pp_ccc`)

This app asks for a one-time code before a sale can use a customer's account. The retailer decides which customer groups must prove they are at the counter: loyalty members before they spend their points, and account customers before they buy on account. When the cashier puts such a customer on a sale, iVendNext texts a one-time code to the mobile number on the customer's record. The cashier types the code the customer reads out. Until the code is right, nothing that charges or books the sale (the card push, a wallet, the payment itself, a layaway or order deposit) takes that customer. Three wrong codes end the check, and the customer is off the sale.

![The code field, naming the last two digits of the number the code went to](screenshots/customer-code-check-code-field.png)

**Industries:** Beauty and cosmetics

**When to use it:** only the customer may use their points, store credit or account, not someone who only knows their name or number, and iVendNext sends text messages through the retailer's SMS gateway.

## Start from it

```bash
ivn new acme_codecheck --from s48
```

## What to change

What a partner usually changes:

- **Who is asked:** `on_select` and `deciding` in `codecheck.py` (a code only for customers with a balance to spend, or only at some POS Profiles).
- **The code:** `new_code` in `codecheck.py` (its length, 4 to 8 letters and digits, and its life).
- **The rule's fields:** `PP CCC Rule` in `manifest.json` (`customer_group`, `ask`, `without_mobile`, `words`).
- **The channel:** a different Notification on `PP CCC Code`, or your gateway, called by the service.
- **Your address:** `allowed_urls` in `manifest.json`.
- **The app's id:** `IVN_LIBRARY_APP` in `app.json`.

More: the [recipe](../../recipes/customer_code_check.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:**

- the retailer's SMS gateway in *SMS Settings*;
- one **Notification** on *One-time code* (`PP CCC Code`): *Send Alert On* New, *Channel* SMS, the receiver the field `mobile`, and a message that has `{{ doc.code }}` in it;
- one *One-time code rule* (`PP CCC Rule`) for each customer group that needs one;
- who may change a customer's group and phone number.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- First, in Desk, make a *One-time code rule*: *Customer group*, *A code* set to *Ask for a code*, and *Words the cashier reads*; give a customer in that group a mobile number. The app installs no rule, so until then no code is asked.
- Choose that customer; the till asks for the code texted to their mobile.
- Type the code the customer reads out, then sell as usual. On a site with no text gateway (a demo or sandbox site), read the code in Desk instead: *One-time code*, the newest row.
- Close the till day when you are done.

## Versions

### 1.2.3

- **A rule stays with its customer group when the group is renamed in Desk.** iVendNext moves the rule's *Customer group* to the new name and leaves the rule's own name. A record type named by a field (`"autoname": "field:customer_group"`) writes its own name back into that field at each save, so the first save after a rename pointed the rule at a group that no longer existed, and the till stopped asking that group for a code, with no word to anyone. A property setter in the manifest now names each new rule by a number (`format:RULE-{#####}`), and `title_field` heads it with its group. Rules that a site already has keep their names.
- **Put right a rule that was lost:** its *Customer group* names a group that is gone. After the update, open it, pick the group and save.
- The manifest alone (manifest 0.3.2): the service is unchanged. In a copy, take the title and the property setter, and never read a rule by its record name.

### 1.2.2

- **Test connection says when the site refuses the app's key.** It passed with no key, a withdrawn one, or a right taken away, while no customer was judged. The test now reads the rules, the customer groups and a code that nobody was sent (no code record is made), with nothing kept from the last minute, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a right. What a customer is answered has not changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.2.1

- **The manifest asks for the customer's phone and email, and for the cashier's sign-in name** (0.3.1: `send_customer_contact` and `send_cashier` on `on_select`). From release 27.1.0 a new install sends them only to a service whose manifest asks. Without the phone no code is ever sent: the customer is taken off the sale, or let on unasked, as the rule says. Release 26.12.0 takes the keys and sends what it sent before.
- **In a copy, add both keys, in one version, before you publish for release 27.1.0.**
- The service did not change.

### 1.2.0

- The app is called *One-time code check*, on the till's code field too; Desk says *One-time code rule* and *One-time code*. An update keeps the check on, with the POS Profiles, the down answer and the time that the retailer chose.
- A code's record is titled with the customer's name; until now the title was the 32 characters of the till's own id. A phone number typed as a customer's name shows its last two digits only; a code sent before the update keeps the name as it was typed.
- *Sent at* and *Given at* are times on the site's own clock, where they were seconds since 1970. iVendNext stamps the first as it saves the record; the service adds the seconds since then for the second. A code sent before the update has no *Sent at*: its *Created On* says when.
- No check and no right changed.

### 1.1.5

- From the cold re-walks of 14 Dec: The shop's own *Words the cashier reads* with no full stop get one before the Cancel sentence, so the two never run together. The service changed.

### 1.1.4

- The words with the code field say what the till's *Cancel* does: *No code: Cancel takes ⟨the customer⟩ off the sale.*, naming the customer where it fits the till's 140 characters, else *them*. Cancel takes the customer off with no word, so a cashier whose buyer has no code to hand knows why the company is gone before she presses it. A retailer's own *Words the cashier reads* keep theirs, and gain the sentence where it fits and they do not already speak of Cancel. The service changed; the manifest's description says so, and nothing else in it changed.

### 1.1.3

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get the app's user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.1.2

- *Try it at the till* starts with the *Customer code rule* to make first (the app installs none, so a first try asked for no code), and says where to read the code on a site with no text gateway: *Customer check code* in Desk, the newest row. Words only; no service or manifest changes.

### 1.1.1

- Desk shows plain names (Customer code rule, Customer check code) through the manifest's `translations` block, so a search for *customer code* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.1.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.0

- First version in the kit: a one-time code to the customer's phone before their account is used.
- Pictures from the demo-site walk, and two measured corrections.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
