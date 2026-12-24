# Loyalty wallet card

Give each loyalty member a card in Apple Wallet or Google Wallet that the till scans to put them on the sale. Sample: [S92](../samples/s92_loyalty_wallet_card/README.md).

Use the same pattern when your service gives a customer a page of their own, or when it saves many customer records and should learn nothing about them.

**Who needs a licence** for *Loyalty wallet card*: nobody new. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## The settings

One settings record holds the card's name and logo, the wallet details, the tick **Send cards to members** and, for a retailer who keeps consents, the *Consent purpose*. *What to fix* is one plain sentence, empty when all is well. The service writes it at each pass, sends nothing while something is wrong, and the app's own notification mails each new sentence to the System Managers.

⚠ **A *Value Change* notification on a settings record makes every save of that record fail:** iVendNext looks for the changed field in a table that a settings record does not have. The app uses *Save* instead, with a hidden tick that the service sets in the one save that brings a new sentence.

⚠ **Save a settings record only when a figure changed.** An administrator who has the form open is otherwise asked to load it again, and what they typed is gone. Before anybody has entered anything, this service does not touch the record at all.

## The wallet details

**Apple Wallet.** *Pass type ID* and *Team ID* as the Apple developer account shows them. *Certificate* takes two certificates as text, in either order: the one for the pass type ID, and Apple's own above it (*Worldwide Developer Relations*). *Certificate key* takes the key the certificate was made with, as text and without a password. With the files Apple gives (`pass.cer`, and `AppleWWDRCAG4.cer` from Apple's certificate authority page) and the exported key (`pass.p12`):

```bash
openssl x509 -inform DER -in pass.cer                 # Certificate, first part
openssl x509 -inform DER -in AppleWWDRCAG4.cer        # Certificate, under it
openssl pkcs12 -in pass.p12 -nocerts -nodes           # Certificate key (add -legacy when it says "unsupported")
```

**Google Wallet.** *Issuer ID* is the number of the issuer account. *Service account key* takes the whole JSON file of a service account that was added to the issuer account as a user.

**Logo.** A PNG picture under 500 KB, attached with **Private** unticked: Google reads it from the retailer's site, with no sign-in.

The service reads each of these before it sends anything, and says which one is wrong: a key that does not belong to the certificate, a certificate made for another pass type ID, a missing one of Apple's, a file that was cut short. It also asks Google, at each pass, for a card that was never made: a refusal means that the service account has no access to the issuer account.

A hosted function has no crypto package. `signing.py` signs with the standard library alone: RSA with SHA-256, blinded, and checked before it is given out.

## The card e-mail

*Customer* is one of the till's records, where a manifest's notification can only be a reminder before or after a date. So the retailer makes the one that goes to a member. A new **Notification**:

- *Name*: anything you like, such as **Loyalty wallet card e-mail**
- *Channel* **Email**, *Document Type* **Customer**, *Send Alert On* **Value Change**, *Value Changed* **pp_wlc_link (Phone wallet card link)**
- *Recipients*: a row with *Receiver By Document Field* **custom_email (Email)**, not *email_id (Email Id)*
- *Condition*: `doc.get("pp_wlc_link")`
- *Subject*: `Your loyalty card for your phone`
- *Message*:

```html
<p>Hello {{ doc.customer_name }},</p>
<p>Carry your loyalty card on your phone: <a href="{{ doc.pp_wlc_link }}">add your card</a>.</p>
<p>The link works for 30 days. If you had a card from us on your phone before, delete that one.</p>
```

In a copy under another prefix the field has that prefix: `acme_wlc_link`.

The condition runs at every save of a customer, the till's included. This one is safe even when the field is gone, and it keeps the app from mailing an empty link when a card is taken back.

⚠ **A fault in the message stops nothing.** iVendNext saves the customer, mails nobody, and says so in the Error Log only. Your service sees a success. So the app sends nobody a card until a first link was opened, and when the notification is changed it waits for a card made after the change to be opened. It also reads the notification again before each save, because an administrator may switch it off while a pass is sending.

## The number

`WC` and 16 letters and digits from a secure random generator. No name, no customer code: on many sites the code is the person's name.

The till tries items, scale labels, scan sources, gift cards and receipts before a customer. Two letters in front and 18 characters keep a card's number clear of all of them. Digits alone would not: a string of digits can be read as a scale label or a GS1 code.

A new card gets a new number, and a number is never used twice. The earlier card stops at every till that is online, because the till looks the number up.

## The scan row

The till reads the customer fields that the Input Control *IN - Smart Input Control* marks for scanning. ⚠ **Every update of a site writes that control again from iVendNext's own file,** and a row the retailer added is gone. An app that needs a row keeps it in place itself: read the control, send its rows back whole with yours added, and name the record's `modified`, so that an administrator's change made meanwhile is refused and never written over.

A row that is there and switched off is the store saying no. Leave it, and say so.

## A link that opens one card

![The member's page on an iPhone](../samples/s92_loyalty_wallet_card/screenshots/02_page.png)

The link is the page's address with `#s=⟨the site⟩&t=⟨number⟩.⟨runs out⟩.⟨signature⟩`. What stands after `#` is never sent to a server in an address, so no log holds it. The page sends it in the body.

- The signature covers the site, the number and the end date, with the secret the install made for this app. Check it before you read anything.
- Then one count, *how many enabled members hold this number today*. Only the latest card's link works, and the service learns nothing about the member.
- A guessed link, one that ran out, a replaced card and an unknown site get one answer: *This link no longer works. Ask the store for a new card.*
- An iPhone opens a card file when it is the answer to a form. A form's body keeps the link out of the address, as a plain link would not.

## Save many customers, read none

- **Ask for named fields.** A record read by its name comes whole, and so does the answer to a plain save. Use a list read with `fields`, and save through `/api/method/ivendnext_mpos.api.v1.bulk_update`, whose answer brings back only what failed.
- **That answer's text can quote the customer's e-mail address.** Keep the kind of the refusal and drop the rest unread.
- **Name `modified` in every save.** A record that a manager or a cashier changed since your read is then refused, and waits for the next pass.
- **Leave a record that has just changed alone.** If your service saves a customer while a cashier has their edit sheet open, the till loads the sheet again and the cashier types once more. This one gives a member who has just joined one pass of peace.
- **Say who can put a record right.** On a site as it comes, a *Retail Manager* and a plain *System Manager* cannot change customers: *Sales User* and *Sales Master Manager* can. A message to a manager that says *press Save* sends them to a button they do not have.
- **A refusal can come after the write.** When a rule breaks late, the field is saved all the same. Read the record back, and undo your own value.
- **Some records will never save,** for example where a field was made mandatory last year. Keep your place in the list (`Mark` in `wlc.py`), or a few hundred of them stand before everybody else for good.

## A member who leaves

At each pass the service looks for customers who hold a number and are disabled, or are no longer members. It marks the Google card inactive first, then empties the two fields. There is no test on time: iVendNext's *Erase personal data* disables the customer with a direct write and tells no app. While the Google details are half filled in or cannot be read, it waits: a card it could not stop at Google would stay active there. When Google refuses the account for good, the fields are emptied all the same, and *What to fix* says what Google refused.

Where the erase emptied a field that the chain made mandatory, the site refuses the save. The number then stays, and opens nothing.

## Consent

With *Consent purpose* empty the card is the member's own, sent as a welcome mail is. When the retailer names a purpose of the [Consent](consent.md) app, every send asks first, for the channel *Email*. The retailer then gives the app's role *Read* on that app's consents and purposes, in Role Permissions Manager.

## Limits

- Scan the card on the sale, before the payment. Scanned after it, the card does not add the member to the sale just paid.
- Online only. The till's offline list of customers holds no app's field.
- A counter scanner that types letters wrongly is set to another keyboard layout: set the scanner to send what the code holds, or use the till's camera.
- 300 members a pass for each retailer: 50,000 members take about two days.
- Before an uninstall, empty the two key fields: the uninstall's export file holds the settings and each member's number and link. Delete that file afterwards, and the notification.
- An uninstall leaves the app's scan row in *IN - Smart Input Control*. It finds nobody and every other scan works as before. The next update of the site removes it, or an administrator can.
- On release 26.12.0 the site keeps its copy of the card e-mail on an erased customer's record. From 27.1.0 the erase removes it.

## Make it your own

The prefix is a setting (`WLC_PREFIX`); `tools/manifest/rename.py` makes your copy. The field names in the notification follow it: `acme_wlc_link` for the prefix ACME WLC.
