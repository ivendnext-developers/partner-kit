# Digital codes

Sell codes a retailer bought in batches (top-up PINs, game cards, another brand's vouchers), and print one on the receipt for each paid line. Sample: [S90](../samples/s90_digital_codes/README.md). The extension point: [fulfil at sale](../contracts/pages/partner_fulfil.md).

The till asks your service for a code after the sale is paid, once for each line, and waits. It may ask twice at once, ask again hours later (from release 27.1.0 by itself, until the sale is a day old, and at any time when somebody presses **Try again**), or cancel a line whose answer it never received. This is the pattern for any service that hands out something that can be given only once, with no database of its own: the retailer's site keeps everything.

**Who needs a licence** for *Digital codes*: a Desk user for each person who loads codes or reads the stock. The app itself needs none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## A code batch

One file from a vendor is one *Code batch*: the item, the face value and its currency, the last day of use, the vendor's reference, how many characters a code has, and up to three lines that tell the customer how to use it. Its number has no letters and no leading zero, so a spreadsheet keeps it when it is filled down the *Batch* column.

Make one item for each face value and currency. The price a till rings is one price, and only batches of that face value may answer it.

**Stop selling** holds a batch back. A person ticks it, or the service does when a load looks damaged, and *Note for head office* says why. A batch past its *Use by* date does not sell either. Nothing is written on its codes, so a corrected date sells them again.

A batch sells only after the service has looked at it. The service reads up to 50 of the newest codes, and stops the batch when they do not have the length the batch says, when every long number ends in 0, or when one reads as an exponent. All three are what a spreadsheet does to a column of numbers.

A file loaded under the wrong batch is not something the service can see: tick **Stop selling**, and have an administrator delete the batch's *Available* codes.

## A digital code

One record for each code, with a random name. That name is the `ref` the till keeps, never the code itself.

- **The code is a plain Data field, unique.** A Password field comes back masked to your own user, so the service could not read it. Give the record type to nobody but the people who buy codes.
- **What the service writes sits at permission level 1:** the status, the sale line, the sale, the store and the time. People read that level and only your app's role writes it. The code itself stays at level 0, where a person with *create* and no *write* can add a code and change none, in the form, in a list or by an import.
- ⚠ The site puts back a field that its writer may not write, **in silence and with a success answer**. Name the rights level by level, and read the reply.
- **Data Import** needs `allow_import` on the record type, a declared `import` right, and a right on *Data Import* itself. A manifest cannot give that last one as *Only If Creator*, and without it a person would open every import on the site with its file. Let the retailer's administrator give it.

## A code sale

One record for each sold line, named by the till's `idempotency_key`. The site refuses a second record of one name, so two calls at once agree on one.

1. Make it (*Waiting*), or read it when it is there.
2. Choose a batch, then one of its codes, and **write the code's name on the *Code sale* first**. A call that is cut off here leaves a name, and the next ask goes on from it.
3. Claim the code: read it, then save it as *Issued* with the line's key.
4. Mark the *Code sale* *Issued*. Only now answer.

Every save carries the `modified` of your last read. iVendNext then refuses it if anything changed in between (`TimestampMismatchError`), even with several calls at the same moment. ⚠ Without `modified` nothing is refused. ⚠ Never use `bulk_update` here: it answers 200 to a refusal.

When a save is refused, or its reply is lost, read the record again and go on from what it says. When it is still not clear, **answer nothing** (a 503): the till asks again. A refusal is final at the till, so refuse only on a read you are sure of.

A claimed code goes back on sale in one case: it is *Issued*, it holds a line's key, and that line is settled without it (its *Code sale* is *Cancelled* or *Refused*, or names another code for good). No answer ever carried it.

## A code refund request

The till refuses a refund while a line's code may still be used, and its **Cancel code** button asks your service (from release 27.1.0 the button reads **Cancel with** and your service's label). The service can cancel at once only what was never answered. Once an answer went out, the customer may hold the code, **even when the till sends no `ref`**: the answer may have been lost on its way.

So the first press makes a request and is refused with a sentence that says what happens next. A person asks the vendor, and takes a step of the workflow: *Vendor blocked it*, or *Vendor will not block it*.

- **The workflow writes a mark**, a hidden field (`finished_as`), on the two ended states, and empties it on the first. The service reads the mark and never a state's name. The retailer can then add a step before or after: a state with no **Update Field** keeps the mark it arrived with.
- **A role the retailer adds needs two rights rows:** Read and Write at level 0, and Read at level 1. With the first alone it sees neither the item nor the sale.
- **The service makes the request and never moves it.** Its role has no *write* at level 0 there, so it cannot touch the mark.
- Ask for the vendor's reference with a save rule (`required_when`), not with a condition on the step: a condition would hide the step until the field is saved.

## The code stock

One record for each code item: how many codes are left, given, waiting for a refund, cancelled, set aside and past their date. Two marks tell head office before a customer meets the trouble:

- **Running low:** fewer codes may sell than *Warn below*.
- **Price differs from face value.** Ask the till's own read, `item_prices`, once for each pair of price list and store. Reading the price rows yourself would miss what the till does with them, and bring rows that name a customer.

## The daily code check

At night the service compares the last three days' sale lines with the codes given, by the sale's date and by the line's key. It leaves a record only for a day with something to show: a line with no code a day later, a returned or cancelled line whose code the vendor has not blocked, a code that no line holds, and the lines sold below face value.

⚠ A discount on the whole sale is not in the line's `amount`. The line's share is `distributed_discount_amount`, **before tax**. What the customer paid is `amount × net_amount ÷ (net_amount + share)`.

⚠ A notification on *Value Change* does not ring for a new record. Make the record empty, then fill it in.

## Limits

- One code for each line, sold and paid at the till, online.
- iVendNext exports an app's records before each uninstall, and on release 26.12.0 before each update too, to a private file on the app's package record. Here that file holds every code: have an administrator delete it. An unsold code takes about 500 bytes of it, and a sold one with its *Code sale* about 1,200, so it passes the 25 MB a site allows at about 20,000 sold codes. On release 26.12.0 the next update or uninstall then stops, until *Max File Size (MB)* in System Settings is raised. From release 27.1.0 that size stops nothing. The records are kept on purpose: a code that was deleted could be loaded and sold again.
- The till waits 10 seconds. A first ask is seven calls to the site, so keep one connection open for all of them.
- iVendNext prints a code on its own receipts and gift receipt. A retailer's own print format needs the line `receipt_partner_code(item)` under each item.

## Make it your own

The prefix is a setting (`DGC_PREFIX`); `tools/manifest/rename.py` makes your copy. For a vendor that makes each code over its own live service, keep the *Code sale* and ask the vendor between steps 2 and 4, with the same key each time.
