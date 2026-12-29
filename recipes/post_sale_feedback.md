# Post-sale feedback: ask each customer about the visit

Retailers ask to hear from the customer after a sale. They want:

- a message after the visit, with a few answers to tap;
- one answer per sale, kept by store;
- a way for the customer to say stop.

This recipe adds that from outside, through a Desk button and a page that your service serves:

1. The retailer writes a rule in Desk.
2. A manager presses *Send feedback requests*. Your service makes one request for each recent till sale to ask, with a signed link for that customer.
3. A Notification that the retailer sets up sends each request by SMS, e-mail or WhatsApp.
4. Your page writes the customer's answer on the request, once.

The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s49_post_sale_feedback/` (*Post-sale feedback*).

**When to use it.** Use it when the retailer wants their customers' view of each store inside iVendNext, sent through the retailer's messaging. A survey tool's link in the receipt message keeps the answers outside iVendNext, with no sale or store.

**Who needs a licence** for *Post-sale feedback*: the app itself needs none. Its people: none for customers; a Desk user for the managers who send the requests. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the retailer and the customer see

- The manager, on a rule: *Send feedback requests*; the answer says how many were made and why the others were not (*already asked*, *asked us to stop*, *gave no consent*, *disabled*, *with no mobile number or e-mail*).
- The customer, a message from the retailer with a link: the retailer's name, the sale's date, the question and three answers in the retailer's words, a comment, and *Stop these messages*.
- The manager again: each answer on its request, and the report of answers by store.

![On a demo site: the manager's press makes one request for the day's sale](../samples/s49_post_sale_feedback/screenshots/post-sale-feedback-press.png)

![The customer's page, opened from the text's link](../samples/s49_post_sale_feedback/screenshots/post-sale-feedback-page.png)

![The request with its answer, comment and stop](../samples/s49_post_sale_feedback/screenshots/post-sale-feedback-request.png)

## Rules

1. **Declare four record types**, the button and its service in your manifest (`samples/s49_post_sale_feedback/manifest.json`):
   - `<PREFIX> Rule`, named by its title: *Switched on*, the name customers read, the question and three answers (the retailer's words, in its customers' language), the days back a press reaches (1 to 7), the days a link stays open (1 to 30), a table of POS Profiles (`<PREFIX> Rule Profile`, never required: no row means every POS Profile), and *Asked up to*, which your service writes and a manager may clear to read the rule's days again. Give your manager role the rights to keep it; your integration role reads it and writes *Asked up to*. Whoever keeps the rules needs *Select* on *POS Profile* for the table's lookup;
   - `<PREFIX> Request`, one per sale, named by it (`"autoname": "field:sale"`, so a second write of the same sale is refused as a duplicate): the sale (a **Link** to *POS Invoice*), the rule, the customer, their name, `mobile` (a **Data** field with the option *Phone*, which an SMS or WhatsApp Notification sends to), `email` (the option *Email*), the POS Profile, the store, the sale's date, the last day it is open, the `link`, the status (*Sent* or *Answered*), the answer (a **Select** of the three, stored in English whatever the words shown), the comment, the time answered and *asked to stop* (a **Check**, never a standard filter). Every field read-only. Your integration role reads, writes and creates it; the manager reads it;
   - `<PREFIX> Stop`, a customer who asked to stop: the customer (never *unique*, or two stopped customers could not be merged), fixed once saved (`set_only_once`), the status (*Stopped* or *May be asked again*), and the number and e-mail the stop came from. Name no request on it: a record that another one links to cannot be deleted. Your integration role reads, writes and creates it; the manager too, so staff can record a stop and lift one;
   - name the roles `<PREFIX> Manager` and `<PREFIX> Integration`: the install makes any the site lacks;
   - one `desk_action` subscription at your service's address, and that address alone in `allowed_urls`; one Desk action on the rule, form and list, for the manager role, sending only `name`;
   - a feed registration, one per app, with no user named (its description at most 140 characters). From POS version 2.1.0.667 the install makes a separate user for your app, `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it), and names it, and the retailer's site hands that user's key to your hosted service after the install or an update (*Connect again* only if the site could not reach the app, or a key was lost or changed);
   - a report of the answered requests, and a help address on each record type you make (a `documentation` property setter).

2. **Check every press** with the subscription's secret (`<app>:sub:<key>`; the sample's key is `send`), and refuse a timestamp more than five minutes from yours. A press names one to 100 rules.

3. **Read on each press** with your integration user's key (the rules first, then the rest at the same time): the pressed rules with their POS Profiles in one list read (`fields` `[…, "profiles.pos_profile"]` gives one row per POS Profile); every POS Profile's customer and store (`["name","customer","warehouse"]`) and every Warehouse's *Cash Customer* (`["custom_cash_customer"]`: the till rings a sale with no customer on it there; [both stand for nobody](customer_segments.md#a-stores-walk-in-customer)); each rule's submitted till sales of its days (`docstatus` 1, `is_return` 0, `transaction_mode` not *Delivery*, *AR-SO*, *AR / Advance Payment* or *Quotation*, `posting_date` from the first day, its POS Profiles), **received since its last press** (`creation` at or after *Asked up to*, `order_by` `creation asc`, at most 500); the requests already made for those days (`["name","customer"]`) and the customers who asked to stop (your `Stop` records, and `asked_to_stop` 1 for a stop that only a request holds); and the customers you may ask (`["name","disabled","mobile_no","email_id","custom_phone_no","custom_email"]`, the names of one read cut to the length of an address: a customer that the till creates has their phone and e-mail in `custom_phone_no` and `custom_email`, never `mobile_no`). Then read the record that an order names in `custom_pos_recall_reference`: when it is an *Order*, this is a change of it, so leave it out; when it is a *Quotation*, keep the order. iVendNext gives your role a plain **read** on POS Invoice, POS Profile, Warehouse and Customer, with no User Permissions.

4. **Choose whom to ask.** Never a store's walk-in customer, a sale with no customer or a return. Never a customer who asked to stop, a customer whose record is *Disabled* (an erased one is, and their sale keeps the number), a sale already asked, or a customer already asked in the rule's days. One request per customer a press, their latest sale, across every rule of the press. Use the till's own fields on the customer first (`custom_phone_no`, `custom_email`), then the sale's contact (`contact_mobile`, `contact_email`: a copy of the customer's Contact, which a cashier's change does not reach), then the customer's `mobile_no` and `email_id`. If there is neither, count it and move on.

5. **Read side by side, then write** the requests, several at once, within the press's time. The button waits 10 seconds at most and a function's cold start comes first: the sample makes the reads that need only the rules at the same time, reads for at most 7 seconds, starts no new request after 4.5 and gives each 2. When iVendNext refuses a request as a duplicate, another press made it: count it as made. When it refuses a request for its values (`InvalidPhoneNumberError`, `InvalidEmailAddressError`, `LinkValidationError`): count it and never try it again. Any other refusal refuses every request (a Notification's condition that fails, say), and one with no answer may be made: the next press tries both again. Then move each rule's *Asked up to* to the first sale it did not make, else to the last sale it read; the next press finds the requests already made as asked.

6. **Sign the link**, and check the signature before any read. The link is your page's address with `#s=<the retailer's site>&t=<the sale>.<signature>`, the signature HMAC-SHA256 of the site and the sale with the press's secret, cut to 22 base64url characters. The part after `#` never reaches a server in the address. Your page sends `s` and `t` in the body of its calls; check the signature first, against the current secret and the one before, and answer a bad one, or a retailer you do not know, in the same words, so a guessed link never reaches the retailer's iVendNext.

7. **Answer once.** On the page's answer, read the request and its rule; while it is open and unanswered, write the answer, the comment (at most 280 characters), the time in UTC and *Answered*, with the request's `modified` as read, so a second tap never writes over the first. *Stop these messages* is written whatever the state, on the request and on the customer's own `Stop` record. Past its last day, a link takes no answer.

8. **Show nothing personal on the page:** the name the rule gives, the sale's date, the question and the three answers. Serve it with a strict content policy (no inline script, no outside source) and no referrer.

## The message

The request reaches the customer through iVendNext, never through your service:

- The retailer makes one **Notification** in iVendNext: *Document Type* `<PREFIX> Request`, *Send Alert On* **New**, and a message that has `{{ doc.link }}`. *Channel* is **SMS** with a recipient *Receiver By Document Field* **mobile** (and SMS Settings for the retailer's gateway), **Email** to the field **email**, or WhatsApp where the WhatsApp app is installed. (The partner program's bench measured the SMS; e-mail and WhatsApp are not measured.) A notification in a manifest goes only to the retailer's users, so this one is the retailer's: tell the retailer in your app's description.
- iVendNext sends a Notification inside the record's save and never fails the save for it: a gateway that refuses is written to the retailer's *Error Log*. The request is made; the customer gets no message. Your setup's last step is a test press; tell the retailer to watch their Error Log.

## A customer who asks to stop

The stop must outlive the request, or tidying up old requests asks the customer again. Keep it on a record of the customer's own:

- **On the page:** write the request's tick, then the `Stop` record: make it, or set one that staff had lifted back to *Stopped*. If that write fails, say so on the page, so the customer tries again.
- **Told to staff:** a manager who may also see customers (a **Sales User**) opens **Stopped customer**, adds the customer and saves. To lift a stop, set **Status** to *May be asked again*; do not delete the record.
- **Who decides:** a customer's `Stop` record where there is one, else the tick on a request. Hold the stop for the same number or e-mail on another customer record too, and compare numbers by their last eight digits, as one number is typed with and without its country code.
- **An update of an app that had only the tick:** at each press, make the record for each stop that only a request holds: a round before the requests are written, as a full press leaves no time after. A press keeps only some of them, so tell the retailer to keep the requests that have *Asked us to stop* ticked until their customers are listed under **Stopped customer**. Until a site is updated it has no such record type, and answers a read of it with a 403.

## Consent

A rule may name a **purpose** of the retailer's [Consent app](consent.md) and the **channel** its Notification sends on. Then ask only customers whose newest consent for that purpose and channel is *Given* (a purpose marked *Needs no consent* reaches everyone), and put only that channel's address on the request: the number for SMS and WhatsApp, the e-mail for Email. SMS and WhatsApp share the number, so a retailer who sends by both writes a rule for each, and gives each Notification its rule as a condition (`doc.rule == "Stores by SMS"`). No purpose: ask as before, and leave the choice to the retailer. The retailer gives your app's role Read on Consent's two record types in **Role Permissions Manager**; a grant in your manifest would be refused on a site without Consent. If Consent cannot be read, or has no such purpose, ask nobody for that rule, say why, and leave *Asked up to* where it is.

## Erase a customer

*Erase personal data* on the customer does not reach your records, and each one keeps the name, the number and the e-mail. After the erase (it disables the customer, so no press asks them again), a System Manager deletes, filtering on the customer's ID: their requests first, then their *Stopped customer* record (a request still ticked would make it again at the next press), then the rows of both in *Deleted Document*. Do the same for a customer who was erased before.

## Limits

- A press, not a schedule: the manager presses once a day (for example at closing), and the messages go then. A message at the moment of the sale is not this recipe.
- One press makes what fits its time; more sales wait for the next press, which says so.
- A customer is asked at most once in a rule's days, whichever rule asked.
- Links are signed with the button's signing key. When it changes (a System Manager ticking the consent again can change it), links signed with the key before keep working until it changes once more; older ones stop. A retailer's manager role reads every request's link.
- The manager role and the retailer's System Manager read every request and answer; each request has a customer's mobile number and e-mail.
- Your service asks about offline sales once they reach iVendNext, while their date is within the rule's days back: the press reads by when a sale arrived, not when it was rung.
