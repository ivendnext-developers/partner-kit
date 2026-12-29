# Consent

A consent is a customer's yes to messages for one purpose, on one channel. A retailer who sends offers, feedback requests or loyalty messages, or shares customers' details with partners, must be able to show each customer's consent:

- for what, and on which channel;
- since when;
- where it came from;
- the evidence.

This recipe gives the retailer that record in iVendNext Desk, and gives every sender one way to ask before it sends. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who builds a sender or the chain's app, or sets a retailer up for a data-protection law.

**Reference implementation:** `samples/s69_consent/`.

**When to use it.** Messages to customers go out today from more than one place (the till's feedback request, a WhatsApp app, loyalty statements, a partner's campaign tool), and nothing records who consented to what. Under the data-protection laws of Kenya, the EU, South Africa, the Gulf and others, a message for a purpose that the customer did not consent to is the retailer's problem.

**The four rules, here.** No code runs inside the retailer's iVendNext. The app calls no address: it is a manifest of two record types, three save rules, a report, a role and a section on the customer. A sender asks by **reading** the consent records with its key; nothing answers on the app's behalf. It moves no money and no stock.

**Who needs a licence** for *Consent*: the app itself needs none. Its people: a Desk user for each person who uses it. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the care team sees

- **On the customer:** the customer's form lists their consents under **Consent**. Press **+** there to add one: the customer is filled in; choose the purpose, the channel, the status and the source, and attach the evidence. A sign-up form that covers several channels is one consent each: save the first, then **Duplicate** it and change the channel.
- **The customer changes their mind:** open the consent, set **Status** to *Withdrawn* and **Withdrawn on** to the day (Desk asks for it), and **Save**. When they give it again, set *Given*, **Given on** to that day, and clear **Withdrawn on**.

![A consent recorded from the customer's form, the signed form attached privately](../samples/s69_consent/screenshots/01_consent.png)

- **Anyone who asks:** search Desk for **Consent** or **Consent given**, and filter on the customer, the purpose or the channel.

## Consent

One **Consent** for each customer, purpose and channel:

| Field | What it has |
|---|---|
| Customer | The customer who gave the consent. iVendNext copies the customer's name beside it, read only. |
| Purpose | One of the retailer's purposes (below). |
| Channel | Email, SMS, WhatsApp, Phone call, Post, App notification, or Data sharing (for a purpose that shares the customer's details, not a message). |
| Status | **Given** or **Withdrawn**. It starts empty: choose what the customer said. A customer with no record has not given it. |
| Given on · Withdrawn on | The date of each. *Given on* starts as today: change it to the day the customer gave it, and on a record of a customer who never gave it, clear it after the first save, which fills it. A withdrawal asks for its date. |
| Source | In store, App, Website, Phone call, Email, Paper form, Import, Other. |
| Evidence | The signed form, a screenshot, a recording's reference: an attachment, kept private. |
| What the customer saw and did | For example *ticked Offers by SMS on the loyalty sign-up form, version 3*. |

**A customer changes their mind:** open their consent and change its status, with the date. Never add a second one: the site refuses it (*This customer already has a consent for this purpose and channel. Open it and change its status instead.*). The consent's history (**Activity**, at the bottom of its form) keeps every earlier value, with who changed it and when. A customer's consents are listed on the customer, under **Consent**. The report **Consent given** lists who may be contacted; filter it on a purpose and a channel (after merging two customers, delete the older consent first: the report lists every given record).

The record is named `CNS-0000001`, never after the customer, so its name and its web address carry no personal data (its title and its history show the customer's name and notes, as any record of the customer does).

## Purposes

**Consent purpose** lists what a customer may be contacted for. Four to start, which the retailer keeps or adds to (a purpose's name is fixed once saved, as senders ask by it; to change what the customer reads, edit what the customer is told): *Offers and news*, *Feedback requests*, *Sharing with partners*, and *Service messages*. Each says what the customer is told, the words on the sign-up form or in the app.

**Needs no consent** is for a message every customer gets whatever they chose: a receipt, an order or delivery update, a product recall. Every sender may contact any customer for such a purpose. It is ticked on *Service messages* only.

## Asking before you send

A sender reads two things, with its user's key (a user who has *Consent reader* alone):

The record types are `PP CNS Consent` and `PP CNS Purpose` in the sample, and `IVENDNEXT CNS Consent` and `IVENDNEXT CNS Purpose` on a site that installed the App library's copy (`ask.py` reads the prefix from `CNS_PREFIX`).

1. **The purpose:** `GET /api/resource/PP CNS Purpose?filters=[["name","=","Offers and news"]]&fields=["name","needs_no_consent"]`. None: **no** (*no such purpose*). *Needs no consent*: **yes**.
2. **The consent:** `GET /api/resource/PP CNS Consent?filters=[["customer","=","CUST-0042"],["purpose","=","Offers and news"],["channel","=","SMS"]]&fields=["name","status"]&order_by=modified desc&limit_page_length=1`. *Given*: **yes**. *Withdrawn*: **no**. None: **no** (*no record*).

A campaign reads its whole audience in one list read, a page at a time, just before it sends: `filters=[["purpose","=",…],["channel","=",…]]`, `fields=["customer","status"]`, `order_by=customer asc, modified desc`, and each customer's first row decides (for a customer who has two records, as a merge of two customers leaves, the newer record decides, as above). A read the site refuses (a wrong key, a lost connection) is **no answer**: do not send. A purpose the site does not list stops the campaign. `samples/s69_consent/ask.py` does exactly this; copy it as it is (on the command line it exits 0 only on yes).

## The chain's app

The chain's app writes the customer's choices over the record API, with its user (Sales User):

- **Given:** read the customer's consent for that purpose and channel first. None: `POST /api/resource/PP CNS Consent` with `customer`, `purpose`, `channel`, `status: "Given"` (always send it: since 0.5.0 a write without a status is refused), `source: "App"` and what the customer did (*Given on* is today unless sent). One already there (the customer gives it again): `PUT` it with `status: "Given"`, `given_on` and `withdrawn_on: null`; a second `POST` is refused.
- **The evidence:** `POST /api/resource/File` with the file's `content` (base64, `decode: 1`), `is_private: 1`, `attached_to_doctype: "PP CNS Consent"`, `attached_to_name` and `attached_to_field: "evidence"`; then `PUT` the consent's `evidence` with the returned `file_url`. iVendNext refuses a private file to a caller with no key.
- **Withdrawn:** `PUT /api/resource/PP CNS Consent/<name>` with `status: "Withdrawn"` and `withdrawn_on`. Without the date the site answers 417 *Fill in Withdrawn on, the date the customer withdrew this consent.*

## Steps

1. Install from the App library. Nothing to switch on: the three save rules are on from the install.
2. Open **Consent purpose**: keep or add the purposes your sign-up form and app mention; tick *Needs no consent* only on service messages.
3. A **System Manager** imports the consents you have today with **Data Import** on Consent: customer, purpose, channel, status, given on, withdrawn on, source, what the customer saw and did. Import **one row** per customer, purpose and channel, with the latest status (an old system that keeps one row per event exports the latest event only). Leave out a customer who never answered: no record means no. A row with an empty **Status** is refused (*Value missing for Consent: Status*), and so is a second row for the same customer, purpose and channel, so read the import's log for refused rows. Fill **Given on** on every row too: an empty one becomes the day of the import. Do this before any sender asks: until then, every answer is no. Once you have checked the import, delete the **Data Import** record from the *Data Import* list (tick it, then **Actions** → **Delete**: the import's own screen has no Delete). Its file has every imported customer's choices, and the file goes with the record.
4. Give the care team and the sign-up desk **Sales User**, and a care manager **Sales Manager** (deletes a customer's consents on a deletion request).
5. For each system that sends (a WhatsApp app, a feedback or loyalty app, a partner's campaign tool), give its user **Consent reader** (`PP CNS Reader`) beside what it already reads to send, and switch the sender to ask before it sends.

### Consents imported before 0.5.0

Until 0.5.0 an imported row with an empty *Status* was kept as *Given*. To find those of one import, open the **Consent** list and filter on **Status** is *Given* and **Created On** is the day of the import (not on **Source**: it says what the file said). Compare them with the file you imported: one whose Status was empty there is no yes, so delete it (no record means no). If the file is gone, look first at those whose **Given on** is the day of the import: an empty date became that day too.

## Data requests

A customer may ask to see the data you hold about them, to correct it, to erase it, or to stop every message. *Data request* (sample version 0.2.0; its refusals' words 0.3.0) follows each request to its close:

1. **Store staff or care** (Sales User) record the request when it arrives, from the customer's form (its **Connections** tab, **+** beside *Data request* under *Consent*, the customer filled in): what they asked, how it arrived, the date, and *Answer by* (the date the law you work under gives you, counted from that day). Store staff are offered no step.

   ![A new data request: the customer, the request, how it arrived, the date received and the date to answer by](../samples/s69_consent/screenshots/03_data_request.png)
2. **A Sales Manager** (who also holds Sales User: a request is edited by store staff until its identity is checked) checks who is asking, writes how (an ID card in store, a code sent to the phone on the customer's record; never the document's number), **saves**, then under **Actions** presses **Check identity**. The site refuses the step without the note: *Write how the identity was checked, then save. If you pressed Check identity, choose it again under Actions.*
3. The manager does what was asked, writes what was done (no personal data in it), **saves**, then presses **Answer** (refused without it: *Write what was done, then save. If you pressed Answer, choose it again under Actions.*). For *See my data*, collect the customer's record, sales and consents in Desk, send them, and attach the copy you sent under *What was sent*, leaving *Private* ticked; name the file by the request's number, never the customer's name, as the request's history keeps the file's name after the file is deleted. For *Correct my data*, correct the customer's record and write which fields. For *Stop all messages*, set each of the customer's consents to *Withdrawn*, and add one at *Withdrawn* on **Phone call** where your staff ring customers from a list and there is none. With *Post-sale feedback*, also add the customer under *Stopped customer*: a feedback rule that names no purpose does not read Consent. (A purpose marked *Needs no consent*, such as *Service messages*, still reaches them: receipts and order notices.) For *Erase my data*, follow *Erasing a customer's consents* below (it ends with the erase), then press **Answer**.
4. A request the manager cannot answer (the identity not proven, for example) is **Refused**, with the reason; **Reopen** takes it back to *Received* when the customer returns.

![An answered request to see the data: how the identity was checked, what was done, Closed ticked](../samples/s69_consent/screenshots/04_answered.png)

To be reminded, add a **Notification** in Desk (the engine's own): document type *Data request*, send alert on *Days Before*, date field *Answer by*, days 3, condition `doc.closed == 0`, recipients the role Sales Manager. Without it, open *Open data requests* each week.

*Open data requests* lists the requests still open, the soonest *Answer by* first.

![Open data requests: the open requests, the soonest date to answer by first](../samples/s69_consent/screenshots/05_open_requests.png)

A request names the customer by ID only, as their kept sales do (on a site that names customers by their name, that ID is the name), and the senders' *Consent reader* cannot read requests at all.

A customer already erased may ask again (a returning customer who asks to be erased, or what you hold now). Open their record by its ID, from one of their kept sales or the **Customer** list (it reads *Erased* and *Disabled*; the *Customer* field of a new request does not offer a disabled customer) and add the request from its **Connections** tab: it keeps the customer's ID only, as the kept sales do, and brings none of the erased data back. Answer it with the date of the erasure, which the customer's **Activity** shows (*Personal data erased by …*).

## Erasing a customer's consents

On a customer's deletion request, a care manager (Sales Manager):

1. Opens **Consent**, filtered on the customer, selects all and presses **Delete**. Their evidence files are deleted with them, and the site's background worker drops their history shortly after.
2. Asks a **System Manager** to open **Deleted Document**, filtered on *Deleted DocType* = `PP CNS Consent` (`IVENDNEXT CNS Consent` for the App library's copy) and *Data* containing the customer's ID, and delete those rows. The site keeps a full copy of every deleted record there, with the customer's ID and name. A deleted evidence file leaves a row there too (*Deleted DocType* = *File*), with its file name, not its content.
3. Then someone who may delete a customer (a Sales Master Manager or a System Manager) presses **Erase personal data** on the customer (version 16 sites). It refuses while a sale is not closed, an order or balance is open, or on a walk-in customer: settle it, then press again. It empties the customer's personal fields, contacts, addresses, history and messages and disables the customer, and keeps every sale, order and loyalty point, as the law needs. The consents go first because each holds a copy of the customer's name, which the erase does not reach. The customer then reads *Erased* and *Disabled*, keeping its ID; a later cancel of one of their payments is refused while the customer is disabled: enable the customer for the cancel, then disable it again.

   ![The customer after Erase personal data: named Erased, disabled, the ID kept](../samples/s69_consent/screenshots/06_erased.png)
4. Clears the customer's records in the other apps, which the erase does not reach. A System Manager deletes them, and their *Deleted Document* rows, filtering each list on the customer's ID: in *Post-sale feedback* the requests, then the *Stopped customer* ([its recipe](post_sale_feedback.md#erase-a-customer)); in *Refill reminders* the due records and reminders. After the erase, not before: the customer is disabled from then on, so neither app makes a record again.
5. Answers the customer's *Data request*, if there is one. On release 26.12.0 an app update leaves an export of every consent on the app's package record (*Retail Extension Package*): once an update is checked, a System Manager deletes that file, as with a Data Import. From release 27.1.0 an update leaves none; delete any that an earlier update left. Before step 3, remove the copy under *What was sent* from any earlier request of this customer (**Clear** beside it, then **Yes** to *Are you sure you want to delete the attachment?*: the file is deleted), and have the System Manager delete its *Deleted Document* row (*Deleted DocType* = *File*) with the consents' rows in step 2: the till's erase does not reach a file on a request.

## Limits

- **The app does not stop a sender** that does not ask. The app keeps the consent, and each sender reads it. A WhatsApp app, a feedback app or a loyalty app asks only once its owner has switched it to ask.
- **Uninstalling** removes every consent, purpose and data request (with the files on them); the export the uninstall makes keeps them, with their history, as a private file on the package record. From release 27.1.0 (POS build 2.1.0.795) the evidence files are kept too, private, among the package record's attachments (the export's `files` names the consent each was on), and a System Manager can open or delete them there; before that build they stayed behind, linked to no record, and Desk could not delete them. Erasing a customer after the uninstall reaches neither the export nor these files: delete the consents you no longer keep before you uninstall (their evidence goes with them), and on a later deletion request a System Manager deletes that customer's files from the package record, and the export once it is no longer needed.
- **The e-mail unsubscribe link** (`Email Unsubscribe`) stays as it is, for e-mails the site sends; it has no purpose and the app does not read it.
- The site checks for one consent per customer, purpose and channel when someone saves a consent: two saves of the same new consent at the same moment could both pass, and a merge of two customers moves both their consents to one. A sender reads the newest; after a merge, delete the older duplicate.
- **Channels and sources** are the app's choices. A partner adds a channel that the retailer needs and that is not listed (Telegram, for example) in a partner's copy of the app, never on the installed record type (the app's next update puts its list back).
- *Consent reader* reads consents and purposes only. A sending system also needs a separate read of the customer's phone or e-mail.
