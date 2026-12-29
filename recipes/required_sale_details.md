# Required sale details for a customer group

This recipe makes some customer groups give sale details before they pay. A Sale Attribute's *Required* switch applies to every customer on every till. Retailers ask for less. They want an account customer's purchase order number on every sale, an insured patient's policy number, or a contractor's project at the trade counter, and nothing asked of anyone else. This recipe adds that from outside iVendNext, through the check before payment. In Desk, the retailer writes one rule for each customer group, naming the sale details that group must give. While one of them is empty, your service refuses the sale, in the retailer's words. The cashier fills the detail under the sale's details and taps **Checkout** again. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s50_required_sale_details/` (*Required sale details*). A retailer installs it, as it is, from the App library: [Required sale details](https://library.ivendnext.app/apps/ivendnext_rsd).

**When to use it.** A detail matters for some customers or some tills only. If every sale needs a detail, that is configuration: tick *Required* on its Sale Attribute.

**Who needs a licence** for *Required sale details*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the cashier sees

- A sale whose customer's group needs a detail left empty: *"This sale can't be paid"* and the retailer's sentence, or *"Customers in ⟨group⟩ need ⟨details⟩. Fill in the sale's details, then Checkout."*
- The detail filled, and Checkout again: the payment screen as always.
- Any other sale: the payment screen as always. Every refund: the refund choices as always.

![On a demo site: the sale refused at Checkout in the rule's words](../samples/s50_required_sale_details/screenshots/required-sale-details-refused.png)

![The cashier fills the detail under the sale's details, then taps Checkout again](../samples/s50_required_sale_details/screenshots/required-sale-details-sale-details.png)

## Rules

1. **Declare the rule and the check** in your manifest (`samples/s50_required_sale_details/manifest.json`):
   - a record type `<PREFIX> Rule`, one record for each customer group (a **Link** to *Customer Group*, unique). Number the records and head them with their group (`"title_field": "customer_group"`, and in `property_setters` an `autoname` of `format:RULE-{#####}`; in the sample the type still says `field:customer_group`, because an update cannot change what a type was first installed with, and the setter wins), and find a rule by its *Customer Group*, never by its name: a record type named by a field writes its own name back into that field at each save, so after a retailer renames a group, the next save would take the rule off it. Its fields:
     - *Switched on*;
     - the sale details needed (a **Table** of `<PREFIX> Rule Detail`, each a **Link** to *Sale Attribute*);
     - the POS Profiles where it applies (a **Table** of `<PREFIX> Rule Profile`, each a **Link** to *POS Profile*);
     - the cashier's words (a **Data** field of at most 140 characters).

     Neither table is required. A rule with no detail frees a group from the rule above it. A rule with no POS Profile applies at every till. Give **System Manager** the rights to edit it and your integration role **read only**; name the role `<PREFIX> Integration`, so the install makes it;
   - one `check` subscription at your service's address, and that address alone in `allowed_urls`;
   - a feed registration, one per app, with no user named (its description at most 140 characters). The install makes a separate user for your app, `<app>@integration.example`, and names it in the registration. (An install before release 27.1.0 made it as `@integration.invalid`.) After the install or an update, the retailer's site hands that user's key to your hosted service. The retailer presses *Connect again* only if the site could not reach the app, or a key was lost or changed;
   - ⛔ Never declare the sale details themselves as *required* in a manifest: the install refuses it, because it would stop every sale on every till. The retailer makes them in **Sale Attribute**, with *Required* off.

2. **Plan for an outage.** Choose what happens when your service is down. The sample declares `allow_and_flag`: an outage never stops a retailer selling, and iVendNext flags the sale on *Sales to review*. A retailer who must never take such a sale changes the subscription to `refuse`, once the site has handed your service its user's key. A withdrawn key or a disabled user (401 or 403) also means your service cannot read iVendNext: log it apart from an outage.

3. **Check every call with the check's secret** (`<app>:sub:<key>`; the sample's key is `details`), and refuse a timestamp more than five minutes from yours.

4. **Answer a refund at once.** `stage` is `"return"` for every refund, the returned items of an exchange and a return without its sale: allow, and read nothing. The new items of an exchange come as `stage: "sale"`, and your service judges them. One exception: an exchange rung without its sale, when nothing is owed, comes as `"return"` with its sold lines (positive `qty_milli`). The sample allows it. To judge those lines, answer with a sentence for the refund screen, never *then Checkout*.

5. **Read the rules and the group tree** at the same time, with your integration user's key, and keep them a minute: `GET /api/resource/<PREFIX> Rule` with `fields` `["name","customer_group","words","details.sale_attribute","profiles.pos_profile"]` (iVendNext answers one row per detail and POS Profile, a left join: count each detail once), `filters` `[["enabled","=",1]]` and `limit_page_length` 0; and `GET /api/resource/Customer Group` with `["name","lft","rgt"]`. iVendNext gives your role a plain **read on Customer Group**, and your manifest gives it read on the rule records. If either read fails, answer 503, so that the till applies your down answer. Never decide on half the rules.

6. **Find the rule that decides.** Use the rule for the customer's group. If it has none, use the nearest group above it with a rule. The groups above are those whose span contains the group's span (`lft` below and `rgt` above); take the innermost first. If no group up the tree has a rule, allow. A rule that names POS Profiles applies only at the `pos_profile` that the check sends; at any other till, allow.

7. **Refuse while a needed detail is empty.** `sale_attributes` has the sale's details as the cashier filled them, `[{"name", "value"}]`, by the Sale Attribute's name. A detail that the rule needs is missing if it is absent, empty or only spaces. Answer `{"verdict":"refuse","reason":"…"}` with the rule's words, or with a sentence that names the missing details and what to do. Use plain text of 1 to 140 characters: cut the list, never the instruction. Nothing missing: `{"verdict":"allow"}`.

## Account buyers

An account customer gives the retailer a list of the people who may buy on its account. At Checkout the till leaves **On Account** out unless the buyer named on the sale is on that customer's list; cash and cards stay. The buyer is a sale detail like any other, so the sale keeps the name or number that the cashier typed.

**What the retailer keeps:**
- one *Account buyers* record (`<PREFIX> Account Buyers`) for each customer that sends a list, with a row for each person: *Name*, and if wanted *Number*, *Until* (the last day) and *Largest sale*. The clerk pastes the rows from Excel (the people only, not the heading row). A customer with no record buys as before. A record with no rows means that nobody may buy;
- *Account buyers settings* (`<PREFIX> Account Buyers Settings`), one field: the sale detail that the buyer is typed in. Empty after the install, and while it is empty nothing is checked.

**What the cashier sees**, when a customer with a list is on the sale (`buyers.py`, `judge`):

| What is in the detail | The till |
|---|---|
| A name on the list | The payment screen, as always |
| A number on the list | Asks *"1042 is Joana Perez on this account. Is that the name on their card?"* **No** goes back to the basket |
| Nothing | **On Account** is dimmed: *"This account lists who may buy on it. Go back, fill Buyer in Sale details, and tap Checkout again."* |
| Anyone else | **On Account** is dimmed: *"Jo Perez is not on this account's list. Check the name or type their number, or take another payment."* |
| A name on two rows, such as *Twin Lee* and *TWIN LEE* | **On Account** is dimmed: *"Two rows on this account's list match Twin Lee. Take another payment, and ask your office to correct the list."* |
| A buyer past their last day, or over their largest sale | **On Account** is dimmed, with the date or the amounts |

If the till offers nothing but **On Account**, the sale is refused with the same sentence.

![The list of one customer in Desk: a name, a number, a last day and a largest sale](../samples/s50_required_sale_details/screenshots/required-sale-details-buyers-list.png)

![At the till: On Account left out, because the buyer typed is not on this account's list](../samples/s50_required_sale_details/screenshots/required-sale-details-buyers-till.png)

**Build it like this:**

1. **Leave out only methods that this till offers.** Read every *Mode of Payment* of type *On Account*, and name those in the call's `offered_tenders`. One name the till does not offer voids your whole answer, and the down answer leaves **On Account** open.
2. **Read the list by its *Customer* field,** never by the record's name: a renamed customer's record keeps its own name. Number and head these records as you do the rules (`format:BUYERS-{#####}`, `"title_field": "customer"`), or the next save after a rename takes the list off the customer. Give your prefix a plain name in `translations` too: it is the heading of your app's own left menu. Use no row that names another customer.
3. **Compare whole texts,** tidied the same way on both sides: spaces, capitals and invisible marks do not count; an accent does, and *0042* is not *42*. Accept nothing near. Two rows that match stop the sale on account: your service cannot tell which person it is.
4. **Count the last day on the store's own calendar:** the **Time Zone** on its Warehouse, else the site's. *System Settings* is read whole or not at all, so do not ask for a right on it: give your own settings record a hidden **Link** to it with that default, and a read-only field with `fetch_from` `site.time_zone`. iVendNext fills the field each time the record is saved. Compare the largest sale with `totals.grand_minor`.
5. **Read the list at each such sale and never keep it,** so a person taken off it cannot buy at the next Checkout. Keep for a minute only which customers have a list: a customer's first list takes up to a minute to count. Measured on our bench: a list of 1,000 people, ten tills at once, answered in 0.1 s at the median and 1.6 s at the slowest, of the 3 s the till waits.
6. **A read that fails is no answer (503), never *no list*.**
7. **Serve the sites that have not updated.** Your service changes for every retailer at once, their manifest only when they update. Give a record type that you already read a new hidden field (the sample's `with_buyers` on the rule) and ask for it in a small read of its own, side by side with the others: a site without it answers 417 with `exc_type` *DataError*. Answer that site as before. No other error means *not updated*. A retailer who does not use the lists must not wait longer for them. Do not change the check's address or name in the manifest: on release 26.12.0 an update that changes a check clears the retailer's *May ask for a manager's approval* (from 27.1.0 it stays).
8. **Refuse doubles as the clerk saves,** with two save rules of kind `unique_in_rows`, on the name and on the number (iVendNext's own words name the value). They compare as written, so two names that differ only in capitals save, and stop at the till.
9. **Give the clerk's role *Select* on Customer** (`role_rights`), or the form cannot find one.

**What it does not do:**
- It checks the name on the sale. The cashier still checks that the person is that buyer, also when a quote or a held sale already carries a name.
- If your service does not answer, the sale goes on with every payment method and is flagged, unless the retailer sets the check to refuse, which stops cash sales too.
- Refunds, a Sales Invoice made in Desk, and an order that head office bills later are not checked.
- The till's own box *Verify the buyer* on the On account screen keeps nothing: leave it empty.
- A deleted row stays in the record's change history, and a deleted record in *Deleted Document*, until an administrator clears them. Never ask for a national ID number.

## Limits

- Sales only. Your service does not judge refunds or an exchange's returned items. It judges an exchange's new items as a sale, except for an exchange rung without its sale when nothing is owed.
- A detail switched off, or hidden by a field rule, cannot be filled at the till: take it off the rules first.
- After a refusal, four screens each show a *Sale details* row: the exchange screen, a sale made from a quote, an order made from a quote, and an order's change screen. The cashier fills the detail there and presses that screen's own button again. On an exchange, from release 27.1.0, the row opens with the first sale's values, to save or change (not those of a sale made at another store). (A quote converted while the till is offline shows none.) The till also checks an order and a layaway plan when they are placed, as a sale (`stage: "sale"`): your rule applies there too.
- The sale's details, not a line's (`line_attributes`): a line rule is your version.
- The rule checks that a value is present, not that it is right (Account buyers compares one detail with a list, for **On Account** alone). The Sale Attribute's *Regex Pattern* checks the value's shape.
- One rule for each customer group. To give one customer a rule, put that customer in a separate group.
- Offline, the till does not call your service: iVendNext flags the sale when it syncs, and never refuses it.
- **Where the check runs:** online, every sale the till takes payment for: a parked sale when a till pays it, and a layaway plan or an order at placement, before its deposit, and again when an order's change is saved. An account collection and a gift card's balance paid out in cash are not checked. With the check on, a sale booked anywhere but the till (the POS screen of iVendNext Desk, the API) is refused (the check page, section 7); a Sales Invoice made in Desk is not checked.
- Ten seconds is the most one pass of a POS Profile's checks makes a cashier wait.

## See also

- [Payment method rules](payment_method_rules.md): the same service shape and group tree, leaving payment methods out.
- [A rule checked before payment](rule_guard.md): the check's answers, and how it locks the sale after an answer.
- The fields page, `contracts/pages/fields.md` §7b: a sale detail required on some tills only.
- The check before payment's page, `contracts/pages/partner_check.md`: `sale_attributes`, the reasons and the down answers.
