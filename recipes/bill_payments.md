# Bill payments

Take a customer's payment for a bill they owe somebody else (power, water, a phone account), and pay the biller once the sale is paid. Sample: [S96](../samples/s96_bill_payments/README.md). The extension points: [a partner page](../contracts/pages/partner_page.md), [a check before payment](../contracts/pages/partner_check.md), [fulfil at sale](../contracts/pages/partner_fulfil.md) and [a Desk button](../contracts/pages/desk_action.md).

This is the pattern for any sale that sets something in motion outside the shop: ask first, on a page; stop slips before the money is taken; act only once the sale is booked; and give money back only when the other side did.

**Who needs a licence** for *Bill payments*: a Desk user for each person who adds billers, answers queries or reads *Bills by day*. The app itself needs none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

From release 27.1.0 the page's key is on the counter and tablet tills from the install. On release 26.12.0, and for an app that was installed there, it is on none until **Bill account** is ticked in **POS Studio**, under **Apps**, on the till's theme. Without the key the check stops every bill, because no account can be looked up.

## Money that is not the store's

The bill is a line on the sale, booked to a liability account with no tax. The line's own account decides: an item's *Default Income Account* may be a liability account, and the engine posts the line there. The sale, its payment and the day's close need nothing new.

Four things can undo that without a word, so the app looks at each:

- ⚠ **A bill rung in another company's store is booked to that company's accounts.** A *Biller* belongs to one company, and the page and the check refuse its bills anywhere else.
- ⚠ **An *Income Account* on the POS Profile wins over the item's own.** Every line of that till is then booked as income. The check reads the till's profile at each sale with a bill and stops it.
- ⚠ **A bill beside taxed goods takes their tax** unless its item has a 0% item tax template that names every tax account the store charges. Alone on a sale the check sees the tax. Beside goods it cannot tell whose tax it is, so the service refuses the booked line, stops the biller and tells head office.
- ⚠ **Lines of one item on one day are added up at the close, into the first line's account.** One bill booked to the wrong account would take the day's others with it. So that till takes no more of the biller's bills until its POS day is closed.

⚠ **The Item form does not let a person set such an item up.** It draws *Open Price* only for a gift card, puts *Maintain Stock* back when *Is Gift Card* is unticked, and clears a liability account typed as *Default Income Account*. That is why the app has a button for it, and *Write* on Item for its role.

## A biller

One *Biller* for each company whose bills you take: the item the cashier adds, the account its money is held in, what the cashier types (*Meter number*), and the payment methods not taken. An item belongs to one biller.

**Set up and check** ticks *Open Price* and *Bill paid for a customer* on the item, sets the item's account for the company, and says in one sentence what is still missing. Nothing else on the item changes, and an item that already has an account of its own is left as it is. When no *Biller* names an item any more, the pass takes all three off again. *Ready* is the app's own tick: the till takes the biller's bills while it stands. The pass looks again every 15 minutes, and head office is notified when it goes.

**Payment methods not taken:** list every method that gives a discount. The check takes them off for a sale with this biller's bill.

## A biller connection

Who answers for the biller. Only an administrator opens it, because it holds a key, and its kind cannot change once it is saved: a real biller left on *Simulator* would print a receipt for a payment nobody made.

- ***Simulator*** pays nobody. Its receipts say *TRIAL: nothing was paid to a biller*, and *Bills by day* and *Paid bills* leave its payments out.
- ***Biller service*** is a service of yours at an https address. The app sends it three calls, each a POST of JSON, signed as every call of the kit's (`X-iVendNext-Timestamp`, `X-iVendNext-Signature`) with the connection's key.

| Call | What it is sent | What it answers |
|---|---|---|
| `lookup` | `account`, `currency`, `currency_exponent` | `found: true` with `account` as you write it, `name` masked, `owed_minor`, `least_minor`, `most_minor`; or `found: false` with a `sentence` |
| `pay` | `reference`, `account`, `amount_minor`, `currency`, `currency_exponent` | `state: "paid"` with your `reference` and up to three `lines`; `"refused"` with a `sentence`; or `"in hand"` |
| `cancel` | `reference` | `state: "cancelled"` (it was never paid), `"reversed"` (paid, and given back), `"refused"` with your `reference` (you keep it); or `"in hand"` |

Each call also carries `v`, `call`, `biller` (your code for it), `site` and `lang`. `reference` has 1 to 60 characters and no `<` or `>`; `account` has at most 60, `name` 40, `sentence` 100, and each of `lines` 48. A `paid` whose `reference` breaks this counts as *in hand*, and the payment never settles. Answer in about six seconds. Anything else, a slow answer and a fault included, counts as *in hand*, and the app asks again under the same `reference`.

**Your service keeps four promises:**

1. **The same reference never pays twice.** Note it before you ask the biller, and answer a second `pay` as the first. A reference is one site's own: if you serve several retailers, note `site` with it.
2. ***Refused* is final.** It was not paid and never will be under this reference. A passing fault is *in hand*.
3. **A `cancel` wins over any later `pay`** of a reference not yet paid. While a `pay` is in hand, answer *in hand*.
4. **A repeated `cancel` answers as the first did.**

`tests/test_promises.py` in the sample checks them at an address.

## A bill payment

One record for each lookup a cashier used, and one for each line that was refused with none. Its random name is the reference the biller gets.

1. On the page, **Use this account** makes it: *Looked up*, with the account as the biller wrote it and what the biller takes. The page hands the till a sale detail that starts with its name.
2. Once the sale is booked, the service reads the booked line and the sale's own detail, and compares them with the record. It then claims the record for the line (*Posting*, with the till's key).
3. Only a *Posting* record is sent to the biller.
4. The answer is written down (*Paid* or *Refused*) before the till is answered.

Every save carries the `modified` of the service's last read, so iVendNext refuses it if anything changed in between, and it counts only when the reply shows the values sent. When a save is refused or its reply is lost, read the record again and go on from what it says. When it is still not clear, answer nothing (a 503): the till asks again.

- **A payment closed while the biller was paying it** is asked for back at once. Head office is asked only if the biller keeps it.
- **On release 26.12.0 a till stops asking after three tries, in about six minutes.** From release 27.1.0 iVendNext goes on by itself until the sale is a day old: 15 minutes, 1 hour and 3 hours after the sale, then every 2 hours. On both the pass goes on: it pays what waits, takes up a paid sale whose ask never arrived, and the receipt prints from **Find a sale**: the sale, **Finish the receipt**, **Try again**.
- **A few payments that a biller holds for hours must not stand before the rest.** The pass asks in no fixed order, and stops asking a biller after three silent answers in a row.
- **One retailer's site that is down must not hold up the others.** The pass serves its retailers side by side (`Service.run`), and stops asking a site shortly before its own 15 minutes are up. What it left is taken up by the next pass, under the same reference.
- **The account number sits at permission level 1.** Finance reads its last four characters. The masked name is shown on the page and kept nowhere.
- **Needs a look** is the night's: a customer whose bill was not paid and who has not had the money back, or a refunded line whose payment the biller still has. *What to do* says which.

## A bill payment query

Made when a person has to ask the biller: the customer wants the money back and the biller's service keeps the payment, the biller has not settled a payment for a day, or it paid one after it was closed.

Head office asks the biller and records the answer under **Actions**: *Biller does not have it* or *Biller keeps it* (with the biller's reference). A refund waits for the next press of the cancel at the till (**Cancel code**; from release 27.1.0 **Cancel with** and your service's label), so head office tells the store. The pass acts on the other two, and on a sale that was cancelled in Desk.

- **A sale cancelled in Desk asks the biller once, and does not wait for the answer.** The site sends `void` after the cancel is booked. If the biller keeps the payment, the sale is out of the books and the biller is still owed. Nobody stands at a till to press the cancel again, and the till no longer opens that sale in **Returns**. So once head office records *Biller does not have it*, the next pass closes the payment and *Bills by day* takes it off **To pay** (`called_off`). A wrong answer can be put back until then, not after. A sale that stands is left for the till.

- **The workflow writes a mark** (`finished_as`) on its two ended states and empties it on the first. The service reads the mark and never a state's name, so the retailer can add a step before or after. A state with no **Update Field** keeps the mark it arrived with.
- **A person who takes a step you gave to another role** also needs *Bill payments manager*, or that role needs Read and Write on *Bill payment query* at level 0 and Read at level 1.
- **The service makes a query and never moves it.** Its role has no *write* at level 0 there.
- **Why you are asked** comes first. A payment the biller took after it was closed reads *Cancelled* or *Refused* while the biller still has the money: only *Biller keeps it* counts it as paid.
- On a query about an unsettled payment, the biller's service is asked once more before the answer counts.

## Bills by day

For each biller and day: how many bills the biller took and how much, how many it gave back, and the sum to pay it for that day. A payment counts on the day the biller took it and a reversal on the day it was given back, as the biller's own statement does. A payment that is confirmed later, by a second answer or by head office, counts on the day it was confirmed. *Paid bills* lists the payments themselves, those given back later too (*Given back on*).

**Pay the biller the figure in *Bills by day*,** not the balance of its account. The balance also holds bills that wait for the biller, and those it refused whose customer has not had the money back yet; and it lacks sales that a till posts only at the close of its day.

It is a record the pass keeps, not a report, because a report that ships in a manifest cannot add up by day.

## Limits

- One bill a sale, online, at a counter or tablet till. The till does not hold a sale with a bill on it.
- The till waits ten seconds. The biller has about six of them.
- Reports that total sales count bill lines. Where tills report sales to a tax authority, a bill line is reported too: have the retailer ask whoever set that up.
- Head office's word on a refund wins over the biller's service. Give *Bill payments manager* to people who may decide that.

## Make it your own

The prefix is a setting (`BIL_PREFIX`); `tools/manifest/rename.py` makes your copy. The same order (look up, check, book, act, print) serves a transport card's top-up, a school's fees or a ticket sold for somebody else: change the words, the three calls, and what the page asks.
