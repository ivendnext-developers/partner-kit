# One-time code check

This recipe asks for a one-time code before the till uses a customer's account. A till puts any customer on a sale, and with them their loyalty points, store credit and account. Retailers ask for proof that the customer is at the counter: a code texted to the **member's phone** before they spend their points, or an **account customer's** code before they buy on account. Your service adds that check from outside iVendNext, through the capture on customer select:

- the retailer writes one rule per customer group in Desk;
- when the cashier picks a customer of a group that asks, your service writes the code to a record that your app adds;
- the retailer's Notification texts that code to the number on the customer's record;
- your service answers the pick with a code field;
- the retailer's server stops every way of taking payment until the code that the customer reads out is right.

The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s48_customer_code_check/` (*One-time code check*).

**When to use it.** Use it when someone who only knows a customer's name or number must not use the customer's account, and iVendNext sends text messages through the retailer's SMS gateway. A partner wallet that asks for a separate code (`wallet/1`, `otp_required`) covers only that wallet's balance; this recipe covers the customer, whatever they pay with.

**Who needs a licence** for *One-time code check*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the cashier sees

- A customer whose group asks: a code field with *"Ask the customer for the 6-digit code we sent to their phone ending 47."*; the right code keeps them on the sale.
- A wrong code: your sentence and the till's *"⟨n⟩ tries left."*; the third ends the check.
- A customer whose group asks, with no mobile number: off the sale with your sentence, or on, as the rule says.
- Any other customer, and the store's walk-in customer: on the sale, nothing shown.

![On a demo site: the code field, naming the last two digits of the number the code went to](../samples/s48_customer_code_check/screenshots/customer-code-check-code-field.png)

![A wrong code, with the tries left](../samples/s48_customer_code_check/screenshots/customer-code-check-wrong-code.png)

![A member with no mobile number taken off the sale in the rule's words](../samples/s48_customer_code_check/screenshots/customer-code-check-no-mobile.png)

## Rules

1. Declare two record types and the capture in **your manifest** (`samples/s48_customer_code_check/manifest.json`):
   - `<PREFIX> Rule`, one record per customer group (a **Link** to *Customer Group*, unique): *Switched on*, **A code** (a **Select**: *Ask for a code* or *Never ask*, so a group below one that asks can be let off), **Without a mobile number** (a **Select**: *Take them off the sale* or *Let them on*) and the cashier's words (a **Data** field of at most 120 characters). Give **System Manager** the rights to edit it and your integration role **read only**. Whoever keeps the rules needs *Select* on *Customer Group* for the rule's lookup (check that the retailer's System Manager has it: a site can remove it, and iVendNext then refuses the lookup). Number the records and head them with their group (`"title_field": "customer_group"`, and in `property_setters` an `autoname` of `format:RULE-{#####}`; the sample was listed with `field:customer_group` on the type, which an update cannot change, and the setter wins; a new app puts the `format:` on the type itself), and find a rule by its *Customer Group*, never by its name: a record type named by a field writes its own name back into that field at each save, so after a retailer renames a group, the next save would take the rule off it;
   - `<PREFIX> Code`, one record per code, named by the till's code-check id (`"autoname": "field:challenge"`): the customer (a **Link** to *Customer*), their name, `mobile` (a **Data** field with the option *Phone*, which the retailer's Notification texts), `code`, the store, the POS Profile, the cashier, `status` (*Sent* or *Used*), and when it was sent and given. Set `"title_field": "customer_name"`, or people read the till's 32-character id as the title; cut a phone number typed as a name to its last two digits (`title_of`). Keep each time twice: hidden whole seconds (`sent_at`, which your service judges the ten minutes by, and `verified_at`), and a **Datetime** that people read (`sent_on` and `given_on`). `sent_on` has the default `Now`, so iVendNext stamps it on the site's own clock. Give it **one** permission row: your integration role's read, write and create. The install adds a System Manager row, as every record type has: no cashier reads a code;
   - name the role `<PREFIX> Integration`, so the install makes it;
   - one `capture` subscription with `"settings": {"event": "customer_select"}` at your service's address, and that address alone in `allowed_urls`: the pick and the code come to the same address;
   - on that subscription, `"send_customer_contact": 1` and `"send_cashier": 1`: from release 27.1.0 a new install sends the customer's phone and email, and the cashier's sign-in name, only to a service that asks. Without the phone no code is ever sent;
   - a feed registration, one per app, with no user named (its description at most 140 characters, the limit iVendNext's install keeps): from POS version 2.1.0.667 the install makes a separate user for your app, `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it), and names it, and the retailer's site hands that user's key to your hosted service after the install or an update (*Connect again* only if the site could not reach the app, or a key was lost or changed);
   - a help address on each record type (a `documentation` property setter).

2. Choose what happens when your service is down. One-time code check declares `allow_and_flag`: an outage of your service never stops a store from selling. The customer stays on, and iVendNext flags the sale on *Sales to review*. A retailer who must never let a customer on without their code changes their subscription to `refuse`, once the site has handed your service its user's key. Every pick of a customer then waits on your service. A key withdrawn or a user disabled (401 or 403) also means your service cannot read the retailer's iVendNext: log it apart from an outage.

3. Check every call with **the capture's secret** (`<app>:sub:<key>`; the sample's key is `on_select`), and refuse a timestamp more than five minutes from yours, or longer than 12 digits.

4. On a pick, read the rules and the group tree **at the same time**, with your integration user's key: the switched-on rules (`GET /api/resource/<PREFIX> Rule`, `fields` `["name","customer_group","ask","without_mobile","words"]`, `filters` `[["enabled","=",1]]`, `limit_page_length` 0) and the group tree (`GET /api/resource/Customer Group` with `["name","lft","rgt"]`). Keep them a minute. Each read has a separate timeout, so reads in a row could take longer than the capture's time to answer (the sample declares 5 seconds; the select allows 10). iVendNext gives your role a plain **read on Customer Group**; the role already has the two record types that your app adds. If either read fails, answer 503 (the down answer applies). You never need the customer record: the call carries `customer.customer_group` and `customer.phone`, which the retailer's server reads from the record.

5. **Find the rule that decides.** Use the rule of the customer's group. If it has none, use the nearest group above it with a rule: the groups whose span contains the group's (`lft` below and `rgt` above), the innermost first. With no rule up the tree, or *Never ask*, allow. One rule decides, whole: a group's rule replaces the rules above it. If the tree you kept does not know the customer's group while the retailer has rules, answer 503 and drop what you kept.

6. **Ask, or let on.** Ask on every pick. The till uses up a right code's pass when the sale books, so the next sale asks again, and a pass that your service keeps would undo that. With no mobile number (the first number in the record's phone has fewer than six digits), refuse in words, or allow, as the rule says. Otherwise make a code from a secure source (six digits), **write the code record first**, and only then answer `{"verdict":"challenge","prompt":"…","length":6}`. If iVendNext refuses the write, or the write never reached iVendNext, answer 503. If your service sent it whole and no answer came in time, still answer the challenge. If the write was saved, the code works. If not, every code fails until the check ends. Name the last two digits of the number in your prompt, so the customer can say *that is not my number*.

7. **On a code** (`event: "verify"`, the `challenge_id` and the code): read the record the id names. If the record is not there (404), not *Sent*, empty, or older than ten minutes, refuse in words. The till usually tells the cashier first: its check ends at ten minutes and shows *"This code check has ended."* The wrong code: refuse in words (the retailer's server counts the tries; three end the check). The right code, compared in constant time: write the record *Used* with the code cleared, `verified_at`, and `given_on` (the record's `sent_on` plus the seconds since `sent_at`, so your service needs no time zone), then answer `{"verdict":"ok"}`; if that write fails, answer 503.

8. **The retailer decides** who may change the phone. You text the number that the customer record has, and the till's edit sheet lets a cashier change it. If a cashier changes it to their number, the code goes there.

9. **Check the tills it asks at.** The capture asks only at the POS Profiles its subscription answers: with none chosen, every one.

## The text message

The code reaches the customer through iVendNext, never through your service:

- The retailer sets their **SMS Settings** once, for their SMS gateway (the gateway's address and parameters; the receiver's parameter takes the number).
- iVendNext makes one **Notification**: *Document Type* `<PREFIX> Code`, *Send Alert On* **New**, *Channel* **SMS**, a recipient *Receiver By Document Field* **mobile**, and a message with `{{ doc.code }}`. A manifest's notification is e-mail or the in-app bell only, so this SMS one is the retailer's: tell the retailer to make it.
- iVendFramework sends a Notification's text inside the save of the record, and never fails the save for it. A gateway that answers an error or cannot be reached goes to the retailer's *Error Log* (*Failed to send Notification*). A Notification switched off sends nothing, and SMS Settings with no gateway address only print a message. In each case, the customer gets no code, and the cashier cannot put the customer on the sale. A gateway fault keeps the customer off, never lets them on. Your setup's last step is a test pick; tell the retailer to watch their Error Log.
- Reading iVendNext's SMS log to learn whether a text went would give your role every text iVendNext sends: do not.
- A retailer with the WhatsApp app can likely send the same record by their WhatsApp notification (not measured).

## Limits

- The code comes at the pick, not at the payment: the till asks a customer of a group that asks, whether or not they spend from their account.
- *Cancel* on the code field takes the customer off the sale; a pick whose call fails leaves the customer on the screen, and payment says *"This customer has not been checked. Pick them again, or sell without a customer."*
- The till asks on every route a customer reaches a sale by: picked, scanned, matched by phone, a resumed sale, a quote turned into a sale or an order, an exchange. Not asked: a customer this cashier added in the last ten minutes while a customer-add app is on.
- The number on the record is the number that gets the code: a cashier who may change it can send the code elsewhere.
- Only the till asks: nobody asks for a code on a sales order or invoice made in iVendNext Desk.
- What the customer already has is not a new pick, and the till does not stop it: a layaway plan's later payment, an order's balance, a payment on their account.
- A customer already let on stays on.
- While your service does not answer, a code typed at the code field counts as checked under `allow_and_flag`, flagged.
- iVendFramework's gateway call has no time limit. Give your write a wait inside the capture's time to answer (the sample: at most 2.5 s, its waits ending by 3 s from the call's start (a connection's set-up is outside it), of a 5 s time to answer). Answer the code field when a write sent whole has no answer in time (saved, the code works; not saved, the check ends), never a 503.
- One app answers each capture event on a POS Profile: this one takes *customer select* there.
- Offline, the till does not call your service: the down answer applies, and a sale paid offline books when it syncs and is flagged.
- iVendNext's SMS log keeps each text, the code in it.

## See also

- [Capture: a value at the scan, a code for a customer](capture.md): the capture's events, its answers and its code check.
- [Customers by store](customers_by_store.md): the same rule records and group tree, on the same event.
- The capture's page, `contracts/pages/partner_capture.md`: the select's context, the challenge, the verify and the pass.
