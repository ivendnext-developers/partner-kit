# S49: Post-sale feedback (`pp_psf`)

This app asks each customer how their visit was after a till sale. The retailer's message goes to the customer with a link to a one-page answer: three answers in the retailer's words, an optional comment, and *Stop these messages*. A manager presses *Send feedback requests* on a rule, and the app makes one request for each customer to ask. The app does not ask a customer again within the rule's *Days back a press reaches*; the press's answer counts those sales. The app saves each answer once, on the retailer's record of that request, and a report lists the answers by store. The app never asks a store's walk-in customer (the *Cash Customer* of its Warehouse, or the customer a POS Profile names), and never asks about a return or a sale with no customer. It never asks a customer whose record is disabled, or one who asked to stop: each stop has a record of its own (*Stopped customer*), so it outlives the request it was made on. A rule can name a purpose of the Consent app ([S69](../s69_consent/README.md)) and a channel; it then asks only customers who gave that consent.

![What the install will change, read before you consent](screenshots/post-sale-feedback-install.png)

**Industries:** every industry

**When to use it:** the retailer wants answers kept in iVendNext, by sale and store, and sent through their SMS gateway, e-mail account or WhatsApp app.

## Start from it

```bash
ivn new acme_feedback --from s49
```

## What to change

What a partner usually changes:

- **The answers:** a score out of five or ten, or a second question (the answer field's options and `ANSWERS` in `feedback.py`).
- **Who is asked:** only sales above an amount, or some customer groups (`choose` in `feedback.py`; the app's user then needs read on the record that has them).
- **The page:** `service/page.html`, `page.js` and `page.css`.
- **Your service's address:** every `host.docker.internal` address in `manifest.json` is the sample's test address; write your service's address there, and in `PSF_PAGE_URL` for the links.
- **The channel:** WhatsApp's reply buttons through one provider's API, called by your service.

More: the [recipe](../../recipes/post_sale_feedback.md).

**Who needs a licence:** none for customers; a Desk user for the managers who send the requests.

**The customer sets:** the message: its SMS gateway in **SMS Settings** and one **Notification** on *PP PSF Request* (channel SMS, e-mail or WhatsApp, the link in the text); and a rule in *PP PSF Rule*: the name customers read, the question and three answers, the days back and days open, the POS Profiles and, to ask only customers who agreed, the consent purpose and its channel (then give **PP PSF Integration**, *Post-sale feedback service*, Read on **Consent** and **Consent purpose** in Role Permissions Manager; `PSF_CONSENT_PREFIX` names the Consent app, `IVENDNEXT CNS` unless you set it: `PP CNS` for the kit's S69). A manager who records a stop told to staff also needs a role that sees customers, such as Sales User. Give **PP PSF Manager** to the managers.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Sell to a customer who has a mobile number.
- In Desk, press Send feedback requests on a rule; the customer is sent the question.
- We measured SMS on our bench; we did not measure e-mail or WhatsApp.
- Close the till day when you are done.

To erase a customer, see [the recipe](../../recipes/post_sale_feedback.md#erase-a-customer): their requests, then their *Stopped customer* record.

## Versions

### 1.3.0

Manifest 0.4.0. **A customer who said no is not asked.**

- **A stop outlives its request.** The stop was a tick on the request, so deleting old requests asked the customer again. *Stopped customer* (`PP PSF Stop`) now keeps it: the page writes it, a press makes one for each stop that only an old request holds (some at each press: until their customers are listed there, keep the requests that have *Asked us to stop* ticked), and staff can record one for a customer who tells them, or set it to *May be asked again*. The app's role gets rights on this record type of the app's own, so the retailer agrees once at the update. A site not updated goes on with the request's tick.
- **A disabled customer is never asked**, an erased one included: the till's sale keeps the number, so a press soon after the erase asked them once more.
- **The till's own phone and e-mail come first** (`custom_phone_no`, `custom_email`), then the sale's, then the contact's where the sale has neither. The sale's are a copy of the customer's Contact, which a cashier's change does not reach, so the message went to the old number. A request can now have a number and an e-mail where it had one: a retailer with an SMS and an e-mail Notification adds `doc.email and not doc.mobile` to the second.
- **Consent, where a rule names a purpose** (`consent_purpose`, `consent_channel`). Only customers whose newest consent for that purpose and channel is *Given* are asked, and the request then holds only that channel's address. With no purpose nothing changes. If Consent cannot be read, the rule asks nobody, says so and keeps its place.
- **A stop holds for one number typed two ways** (`number_key`: the last eight digits), and on another customer record with it.
- **Many rules in one press share the customers looked up** (`BUYERS_MAX`), so a press over twenty rules still ends in time; the answer says that more sales wait.
- The customers are read by names cut to an address's length (`parts`): fifty long or non-Latin names were more than a site takes.

The rows on disabled customers, on the till's phone and on many rules need the service alone. For the rest, take `manifest.json`, `feedback.py` and `service/app.py` together.

### 1.2.0

Manifest 0.3.0.

- **A store's own walk-in customer is never asked.** Up to 1.1.6 only the customer named on a POS Profile was left out, but the till rings a sale with no customer on it on the *Cash Customer* of the store's Warehouse. Where the two differ and that customer carries a phone number, often the store's own, each press sent a request to it. Without a number, it was counted among the customers with no mobile number or e-mail.
- **The app's role reads Warehouse** (that one field, asked for by name). That is a new right, so the retailer agrees to it once, at the update. On a site not updated, a press works as before. In a copy, take `service/app.py` again and add the right to your manifest.

### 1.1.6

Manifest 0.2.5: the app's side menu in Desk is headed *Post-sale feedback*, not by its prefix, and the description names no code.

- **An order is asked about once, when it is placed.** The till books an order's hand-over, a payment on it and a change of it as documents of their own, and a press could ask the customer again about any of them made more days after the last request than the rule's *Days back a press reaches*. A sale paid in full and collected later was asked about twice the same way (`NOT_A_SALE` and `changes` in `feedback.py`).

### 1.1.5

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get the app's user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.1.4

Manifest 0.2.2 (unchanged: the words are the hosted service's).

- The press's answer says why a member's new sale was not asked: *Not asked: 2 whose customer was already asked in the rule's days back.* A press with nothing new since the last one says *No new feedback requests: no new customer sale to ask about.*

### 1.1.3

Manifest 0.2.2.

- Desk shows plain names (*Feedback rule*, *Feedback request*, *Feedback answers*, *Feedback manager*) through the manifest's `translations` block. The stored names are unchanged: an installed site keeps its records.

### 1.1.2

Manifest 0.2.1 (unchanged: the page is served by the hosted service).

- The page puts the retailer's words (their name, the question, each answer) in a `<bdi>` inside a block set to the page's direction, as the kitchen screen does. Each one then reads in the order of its language and keeps one edge on an Arabic page. The guest's comment keeps `dir="auto"`.

### 1.1.1

Manifest 0.2.1.

- `role_rights` give **PP PSF Manager** *Select* on *POS Profile*, so a manager picks a rule's POS Profiles with no Role Permissions step.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.3

- On a phone set to Arabic, each line of the page aligns by the direction of its language.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 1.0.2

- The page keeps the retailer's words in the direction of their language; pictures from the demo-site walk.

### 1.0.1

- Fixes from a review: the app keeps each stop by number and by e-mail, sends no closed link, and corrects the link key's words.

### 1.0.0

- First version in the kit: ask each recent till sale's customer how the visit was.
