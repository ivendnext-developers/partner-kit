# S90: Digital codes (`pp_dgc`)

This app lets a retailer sell codes it bought in batches: top-up PINs, game cards, another brand's vouchers. The codes are records in the retailer's own iVendNext. When a code item is paid at iVendNext POS, the app's service gives that line one code from the stock, and the receipt prints it under the item. It is the kit's first sample of the *fulfil at sale* extension point.

![A code batch: the item, its face value and currency, the use-by date, the vendor's reference, the code length, and the lines printed under each code](screenshots/01_code_batch.png)

The till does its half by itself: it asks once for each paid line, holds the receipt, tries again, prints the code on every copy, and refuses a refund while a code may still be used. The app is the source of codes that the till has no other place for.

The service keeps one rule, whatever is cut short: **a code a customer may hold is never on sale again, and a line never gets two codes.**

- **One *Code sale* for each sold line**, named by the till's key, so the site refuses a second one. It names a code before that code is claimed, and only the code it names is ever answered.
- **Every write carries the record's `modified`** from the service's own last read, and counts only when the reply shows the values sent. If not, the service reads the record again before it does anything else.
- **No answer is better than a wrong one.** Where a read or a write is not clear, the service answers nothing. The till waits, and asks again with the same key.
- **A refund waits for the vendor.** The first **Cancel code** (from release 27.1.0 the till's button reads **Cancel with Head office**) makes a *Code refund request*. Head office asks the vendor to block the code and records the answer as a step of a workflow. Only then does **Cancel code** go through.

![A code refund request at Asked, with the vendor's reference typed and the two steps under Actions](screenshots/02_refund_request.png)

**Industries:** Electronics and phones

**When to use it:** a retailer that buys codes by the file and hands them out at the till. When a vendor makes each code over its own live service at the sale, keep the till's half and replace the stock with that service.

## Start from it

```bash
ivn new acme_digital_codes --from s90
```

## What to change

What a partner usually changes:

- **Where a code comes from:** `Till.free` and `Till.claim` in `service/app.py`. A vendor's live service answers there in place of the stock. Keep the *Code sale*: it is what makes a second ask give the same code.
- **What the receipt prints:** `answer` in `digital_codes.py`, at most six lines of 48 characters.
- **What a damaged file looks like:** `look` in `digital_codes.py`.
- **How long a refund waits, and for whom:** the workflow on *Code refund request*. The service reads the mark that a step leaves (`finished_as`), never a state's name, so steps can be added on either side.
- **How often it runs:** `schedule` in `app.json`.

More: the [recipe](../../recipes/digital_codes.md).

**Who needs a licence:** a Desk user for each person who loads codes or reads the stock. The app itself needs none.

**The customer sets, in this order:**

1. **The roles.** *Digital codes manager* for the people who buy codes, *Digital codes reader* for finance. A reader sees the stock counts, each sale's record and the nightly check, and never a code.
2. **The right to load a file.** In *Role Permissions Manager*, give *Digital codes manager* Create, Read, Write and Delete on *Data Import*, with **Only If Creator** ticked. Without this step an administrator loads each file.
3. **The items.** For each code item: **Maintain Stock** unticked, *Sold from code stock* ticked, and an *Item Price* at the code's face value on every price list that the tills sell from. Make one item for each face value and currency. Leave these items out of promotions and coupons.
4. **A code batch for each file:** the item, the face value and its currency, the use-by date, how many characters a code has, and up to three lines for the customer.
5. **The codes.** On release 26.12.0, for a retailer that will sell more than 20,000 codes, raise *Max File Size (MB)* in System Settings first (see below). Load the file into *Digital code* with Data Import, with the columns *Batch*, *Code* and *Serial*, read as text. Then delete the import: its file holds every code.

What the app's role may do, and no more: read POS Invoice, Item, POS Profile and System Settings, and keep its own records. A right covers the whole record; the service asks only for named fields, and never for a customer or a cashier. The till sends the customer's id with each call, and the service does not read it.

⚠ The service's key can read every code in the stock, the unsold ones included. It has to, to hand one out. Say so to the retailer.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s90_digital_codes/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s90_digital_codes/tests/canaries.py` (each rule that can fail, removed one at a time).

`tests/scenarios.py` holds the hard part: the service stopped after each of its calls, a lost reply to each write, a retry or a cancel in the middle of an ask, two tills that reach for one code, the pass beside them. The same scenarios run on a real site through two doors, the app's own user's and an administrator's (`World`). Run them there when you change `Till`.

On your own server, put the env file's names in place (`service/app.py` lists them) and run:

```bash
python3 service/app.py service/.env.local           # the till's call
python3 service/app.py --pass service/.env.local    # every 15 minutes
```

**Hosted, for many retailers:** `service/app.py` with `app.json` is the same service as a function with a schedule. Set `IVN_LIBRARY_APP` and `DGC_PREFIX` (your prefix). The App library's *Digital codes* is this sample, hosted.

## Try it

- Try installs the app but does not run its service. Put the service behind an https address the site can reach, and set that address on the extension point's record, *Head office*.
- Make an item with *Sold from code stock* ticked and a price of 50. Make a code batch of it with a face value of 50, add three made-up codes, and run `--pass`.
- Sell the item at iVendNext POS. The code prints under it, and *Code stock* counts one given.
- Open the sale in **Returns** and press **Cancel code** (from release 27.1.0 **Cancel with Head office**). It is refused, and a *Code refund request* is waiting. Type a reference, save, press **Actions**, *Vendor blocked it*, and press the same button again: the line can now be refunded.
- Check your own service with the kit's conformance test: `tools/contracts/tests/test_fulfil_conformance.py`, with `FULFIL_URL` and `FULFIL_SECRET`. It needs an item *GAME-CARD-50*, a store *Stores - DXB* and a batch at 50 AED.

## What it does not do

- It asks no vendor. A code sold elsewhere, or one the vendor gave twice, prints as any other.
- It does not see every change that a spreadsheet makes to a file. It stops a batch when codes have lost their first zeros, when every long number ends in 0, or when one reads as an exponent. Load the column as text.
- A line is refused after it is paid when no code is left, or when its list price is not the face value. The cashier then refunds the line. The app tells head office of both before that, when it can.
- Two codes that differ only by capital letters count as one, and the second is refused at the load.
- A sale that is cancelled and made again in iVendNext Desk draws a new code.
- An uninstall leaves a private file on the app's package record (*Retail Extension Package*) with every code in it, and on release 26.12.0 so does each update: delete it once you have checked. From release 27.1.0 an update writes none, and the file's size stops nothing. On 26.12.0 every code adds to that file, and it passes the 25 MB a site allows at about 20,000 sold codes: raise *Max File Size (MB)* in System Settings before then, or the next update or uninstall stops.
- A line sold with a discount still gets a code of full value. The nightly check adds up what was given away.
- After an uninstall the till cannot cancel a code, so it refuses a return of any line whose code is still *Issued*: finish open refunds first.
- It books nothing, and keeps no cost of a code.

## Make it your own

The app's prefix is a setting (`DGC_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. To move a retailer to your copy, sell or write off the codes in the first app, then load what is left into yours: `tools/deploy/copy_records.py` cannot carry a code's state, because no person may write it.

## Versions

### 0.1.3

- **The till's words are right on release 27.1.0 too.** Its button **Cancel code** becomes **Cancel with Head office** there, and the app still sent the cashier to the old name. A refused cancel now says *Try the cancel again later*.
- In a copy, take `digital_codes.py` and `tests/` again. The manifest is unchanged.

### 0.1.2

- **Test connection says when the site refuses the app's key.** With no key, a withdrawn one, or a *Read* right taken away, a customer who has paid waits for a code; the test still said *Passed*. It now reads the record types that a call there reads (`readable` in `service/app.py`), asked for a record that is not there, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a *Read* right. The test writes nothing, so a lost right to write does not show. Nothing else the service answers has changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 0.1.1

- **A retailer whose site is down holds up nobody else's codes.** The hosted service took its retailers one after another, and waited a minute or more for a site that did not answer. It now serves 16 side by side.

### 0.1.0

- First version in the kit: code batches and codes, one code for each paid line, the refund that waits for the vendor's block, the look at each load, the counts, the price warning and the nightly check.
