# S92: Loyalty wallet card (`pp_wlc`)

A retailer's loyalty members carry their card in Apple Wallet or Google Wallet, and the cashier scans it to put them on the sale. Each member with an address in **Email** gets one e-mail with a link. The link opens a page with *Add to Apple Wallet* and *Add to Google Wallet*.

The card shows the name of the retailer's programme and a random card number as a QR code. Nothing else about the member is on it: no name, no customer code, no e-mail address, no phone, no points. Apple is sent nothing. Google is sent the programme's name, the logo's address on the retailer's site and the card number: when a member saves the card, and when any card is replaced or taken back, saved or not.

iVendNext does most of the work by itself. The till puts a customer on the sale from a scanned code, the loyalty app knows who is a member, and the retailer's own notification sends the e-mail. The app adds what was missing: a number, a link, and the page that makes the card.

- **Two fields on the customer**, *Phone wallet card number* and *Phone wallet card link*. The till finds the number through the store's own scan settings.
- **One settings screen**, with the wallet details, one tick to start, a few figures and *What to fix*.
- **One button on the customer**, *Send phone wallet card*, for a lost phone or a wrong address. The earlier card stops working at the till at once.
- **A service**, every 15 minutes, and **one public page**.

![iVendNext POS after a scan of the card: the member is on the sale, with their loyalty points](screenshots/01_scanned.png)

![The member's page on an iPhone: the programme's name and Add to Apple Wallet](screenshots/02_page.png)

**Industries:** every industry

**When to use it:** a retailer with iVendNext Loyalty whose members should be found by a scan. It is also the pattern for any service that gives a customer a page through a signed link, or that saves many customer records without reading one.

## Start from it

```bash
ivn new acme_wallet_card --from s92
```

## What to change

- **What the card shows:** `pass_words` (Apple) and `card_words` (Google) in `wallets.py`. Whatever you add leaves the retailer's site for good: an Apple card on a phone is never changed or called back.
- **What the number looks like:** `START`, `LETTERS` and `LENGTH` in `wlc.py`. Keep two letters in front: a string of digits can be read as a scale label or as a GS1 code.
- **How long a link lasts:** `LINK_DAYS` in `wlc.py` (30 days).
- **How many e-mails a pass sends:** `MOST_SAVED` in `service/app.py` (300, for each retailer).
- **The page's words:** `service/page.js`, in English, Arabic and Spanish.
- **How often it runs:** `schedule` in `app.json`.

More: the [recipe](../../recipes/loyalty_wallet_card.md).

**Who needs a licence:** nobody new. The member needs none, and the app's own user needs none.

**The customer sets, in this order:**

1. **iVendNext Loyalty first.** Without it release 26.12.0 stops the install and says *Condition: Customer has no field custom_loyalty_member.* From release 27.1.0 **Check** refuses first: *This button reads a field another app adds to Customer (custom_loyalty_member), and this site doesn't have it. Ask the partner which app to add first.*
2. **The wallet accounts.** In their own Apple developer account, a pass type ID with its certificate. In their own Google Wallet issuer account, a service account with access to the issuer. Until Google gives the issuer *publishing access*, only the retailer's own test accounts can add the card, so they leave the Google details empty until then.
3. **The settings:** the programme's name for the card, a PNG logo with **Private** unticked, and the Apple and Google details ([in this form](../../recipes/loyalty_wallet_card.md#the-wallet-details)).
4. **The card e-mail:** a notification on Customer ([the text to paste](../../recipes/loyalty_wallet_card.md#the-card-e-mail)).
5. **Allow Customer Scanning** ticked in the Retail Setting. (**Email** is on the customer's *Sales Team* tab. The *Email Id* on *Address & Contact* is another field, and the app does not read it.)
6. **A first card to themselves,** with the button, opened from the e-mail and scanned at a till.
7. **Send cards to members** ticked, once every wallet they want is filled in: a member is sent one e-mail, and its link lasts 30 days.

What the app's role may do, and no more: read and change Customer and Input Control, read Retail Setting, Barcode Mask and Notification, and keep its own settings. A right covers the whole record. Of a customer the service is sent the code (on many sites the person's name), when the record last changed and the card number, and with a consent purpose whether they agreed. It writes only the two fields. A press of the button also brings the sign-in name (usually an e-mail address) and the language of whoever pressed.

⚠ The retailer's Apple and Google keys are plain text in the settings, for System Manager and the app's role alone: a Password field comes back masked to your service. The service reads them at each call and keeps none.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s92_loyalty_wallet_card/tests -p 'test_*.py'` (laptop tests, against a stand-in site and a stand-in Google, each a real web server) and `python3 samples/s92_loyalty_wallet_card/tests/canaries.py` (each rule that can fail, removed one at a time). They make a throw-away key and certificate with the `openssl` command, which also judges both signatures.

⚠ **Not run with a real wallet.** No Apple or Google account stands behind this sample. The card file's signature is checked by `openssl`, and Google's link and its *patch* call follow Google's pages as read on 24 December 2026. Add a card from your own accounts to a real phone before you tell a retailer it works.

On your own server, put the env file's names in place (`service/app.py` lists them) and run:

```bash
python3 service/app.py service/.env.local           # the page and the button
python3 service/app.py --pass service/.env.local    # every 15 minutes
```

**Hosted, for many retailers:** `service/app.py` with `app.json` is the same service as a function with a schedule. Set `IVN_LIBRARY_APP`, `WLC_PREFIX` (your prefix) and `WLC_PAGE_URL` (its own address). The App library's *Loyalty wallet card* is this sample, hosted.

## Try it

- Try installs the app but does not run its service. Put the service behind an https address the site can reach, and set that address on the extension point's record.
- Make a key, a certificate and a stand-in for Apple's own certificate with `openssl` (`tests/standin.py` shows the commands), paste them in the settings with a name and a logo, and run `--pass`: *What to fix* asks for the card e-mail.
- Make the notification, then a loyalty member with your own address, and press **Send phone wallet card**. Scan the QR code of the page's card at iVendNext POS, or type the number into the sale's scan box: the member is on the sale.
- Press the button again. The first number now finds nobody.

## What it does not do

- It reads nothing by itself: the store needs a counter scanner that reads QR codes (a 2D scanner), or the till's camera, where the cashier taps **Attach** after the scan. Or the cashier types the number.
- A card is scanned on the sale, before the payment. Scanned after it, the card does not add the member to the sale just paid.
- **It does not scan offline.** The till's offline list of customers holds no app's field, so the cashier finds the member by phone or name.
- For up to 15 minutes after an update of the site, no card scans: every update writes the till's scan settings again, and the next pass puts the app's row back.
- A card on a phone never changes: no points, no level, no new logo. A replaced card stays in Apple Wallet, looking as before, until the member deletes it.
- It does not know whether an e-mail arrived. It waits for a first card to be opened, and again after the card e-mail is changed. If the site's outgoing e-mail account stops later, press the button for the members who joined meanwhile.
- Two customers with one number, as an import of that column can leave, both lose their card: the till attaches nobody.
- One card design for all the members of a site.

## Make it your own

The app's prefix is a setting (`WLC_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. To move a retailer to your copy, install it beside the first, send the cards again from yours, and take the first one out: a card carries the number of the app that made it.

## Versions

### 0.1.0

- First version in the kit: the number and the link, the page with both wallets, the button, the sweep of customers who left, the scan row that is kept in place, and *What to fix*.
