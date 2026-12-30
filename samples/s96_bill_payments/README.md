# S96: Bill payments (`pp_bil`)

A customer pays a bill they owe somebody else (power, water, a phone account) at iVendNext POS, alone or with the rest of their shopping. The cashier adds the biller's bill item, looks the account up on the app's page and types what the customer pays. Once the sale is paid, the app's service pays the biller, and the receipt prints the biller's reference under the line. The money is a line booked to the biller's own liability account with no tax: it is not the store's sale.

![The till's Bill account page: a meter number looked up, the name the biller shows, what is owed, and what the biller takes](screenshots/01_bill_account.png)

It uses three extension points on one sale, and a button in Desk:

- **a partner page**, *Bill account*, where the cashier looks the account up before any money is taken;
- **a check before payment**, *Bill check*, which stops a slip while the money is still the customer's;
- **fulfil at sale**, *Biller*, which pays the biller after the sale is booked and prints its reference;
- **a Desk button**, **Set up and check**, on each *Biller*.

The service keeps one rule, whatever is cut short: **one figure, paid once, to the account looked up on that sale.**

- **The booked sale is the only source** of the amount and of the account. Where the booked line is not exactly what was agreed (a discount, tax, another account, another amount), nothing is paid and the line is refunded.
- **One *Bill payment* for a lookup, and one line for a *Bill payment*.** Its name is the reference the biller gets, the same on every try, so a second ask is answered as the first.
- **The biller is asked to pay only while the record says *Posting*.** A cancel marks it *Cancel asked* first.
- **No clear answer is no answer.** The till waits, and the next try asks again. A refusal is given only on certainty.
- **A paid bill goes back only when the biller gives it back,** or when head office records that it did, on a query with a workflow.

![A Biller: its item, the account its money is held in, what the cashier types, and Ready](screenshots/02_biller.png)

**Industries:** Electronics and phones, Grocery

**When to use it:** a store that takes payments for other companies' bills. The biller's side is yours to connect: the kit has a simulator and a small contract, and no real biller. To hand out something the retailer bought and owns, such as top-up PINs, start from [S90](../s90_digital_codes/README.md).

## Start from it

```bash
ivn new acme_bill_payments --from s96
```

## What to change

- **The biller's side,** and most often only that: write a service that answers three calls, `lookup`, `pay` and `cancel` ([the contract](../../recipes/bill_payments.md#a-biller-connection)), and name its address on *Biller connection*. `standin/biller_service.py` is one to copy, and `tests/test_promises.py` checks yours. To talk to one aggregator from inside the app, add a class with the same three methods to `service/billers.py` and name it in `of`.
- **What the receipt prints:** `receipt` in `bills.py`, at most six lines of 48 characters.
- **Which slips are stopped before payment, and in what words:** `before_payment` in `bills.py`.
- **Who answers a query, and in how many steps:** the workflow on *Bill payment query*. The service reads the mark that a step leaves (`finished_as`), never a state's name, so steps can be added on either side.
- **How often it runs:** `schedule` in `app.json`.

More: the [recipe](../../recipes/bill_payments.md).

**Who needs a licence:** a Desk user for each person who adds billers, answers queries or reads *Bills by day*. The app itself needs none, and the cashier needs only iVendNext POS.

**The customer sets, in this order:**

1. **The roles.** *Bill payments manager* for head office, *Bill payments reader* for finance. A reader sees the payments and *Bills by day*, and of an account number only its last four characters.
2. **An account** for each biller, under Liabilities. A *Biller* serves one company: a second company needs its own item and *Biller*, with a name of its own. Its *Account Type* is not *Payable* or *Receivable*.
3. **An item** made for each biller, never one already sold as something else, with **Maintain Stock** unticked, no price, and in *Taxes* a 0% item tax template that names every tax account the stores charge, with 0 typed in each **Rate** (a blank Rate is not 0). Put all bill items in one item group of their own. Where a POS Profile lists the item groups it sells, add that group to it, or the till says *not sold at this till*.
4. **A *Biller*:** its name, that item and that account, and under *Payment methods not taken* every method that gives a discount.
5. **A *Biller connection*,** by an administrator: *Simulator* for a trial biller of its own, or *Biller service* with the partner's address and key.
6. **Set up and check** on the *Biller*. It ticks *Open Price* on the item and sets the item's account, two things the Item form does not let a person do for such an item, and says what is still missing.
7. **The key.** **Bill account** is on the tills from the install on release 27.1.0. On release 26.12.0, or when the app was installed there: in **POS Studio**, tick it under **Apps** on the till themes the stores use. A theme that came with the till cannot be changed: **Save as a new theme** first, then **Apply to…** for the POS Profiles. Without the key the check stops every bill.
8. **The tills.** On the check's own record (*Bill check*, a *Retail Extension Subscription*), *POS Profiles* names the tills that take bills: a sale made in iVendNext Desk or through the API for a till it covers is refused, with a bill or without. *Income Account* stays empty on the POS Profile of each till that takes bills. On the cashiers' *Retail Permission*, **Price Override Lower Limit** or **Price Override Upper Limit** is above 0%, or they can type no amount; 1% is enough, because it also lets them change the price of other goods by that much. In *Retail Setting*, **Open Price Ceiling (No-List Items)** is the largest bill to take without a manager (500 until it is changed).
9. **Loyalty and promotions.** Leave the bill items' group out of both: an *Exclude* row on the loyalty plan, and the promotions' *Promotion Exclusion List*.

What the app's role may do, and no more: read POS Invoice, Item, Account, POS Profile and System Settings, write Item (the button), and keep its own records. A right covers the whole record; the service asks only for named fields. The till sends the customer's id and the cashier's login with some calls, and the service does not read them (on an app installed on release 27.1.0 or later the check is sent the login empty; the page is still sent it with the sale).

**A sale cancelled in Desk does not wait for the biller.** The biller is asked for the money back once, after the cancel. If it keeps the payment, the retailer still owes the biller, for a sale that is out of the books. So press **Cancel code** (from release 27.1.0 **Cancel with Biller**) in **Returns** first, and cancel the sale once the biller gave the payment back. If the sale is already cancelled, head office answers the query: *Biller does not have it* closes the payment within a quarter of an hour.

**At the till, when the biller does not answer:** the receipt waits. The cashier presses **Try again**, or **Print without it**, and the app goes on trying. Later: **Find a sale**, the sale, **Finish the receipt**, **Try again**. If the till says that the biller could not issue it, the cashier refunds the line in **Returns**.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s96_bill_payments/tests -p 'test_*.py'` (laptop tests, against a stand-in site and a stand-in biller) and `python3 samples/s96_bill_payments/tests/canaries.py` (each rule that can fail, removed one at a time).

`tests/scenarios.py` holds the hard part: the service stopped after each of its calls, a lost reply to each write, a retry, a cancel or the pass in the middle of an ask, a biller that is down, slow or silent. After every one of them the biller was paid at most once.

`tests/test_promises.py` checks a biller's service of your own: set `BILLER_URL` and `BILLER_KEY`, and the accounts to use, as its first lines say.

On your own server, put the env file's names in place (`service/app.py` lists them) and run:

```bash
python3 service/app.py service/.env.local           # the page, the check, the till's call and the button
python3 service/app.py --pass service/.env.local    # every 15 minutes
```

**Hosted, for many retailers:** `service/app.py` with `app.json` is the same service as a function with a schedule. Set `IVN_LIBRARY_APP` and `BIL_PREFIX` (your prefix). The App library's *Bill payments* is this sample, hosted.

## Try it at the till

- Try installs the app but does not run its service. Put the service behind an https address the site can reach, and set that address on the extension points' records, *Bill account*, *Bill check* and *Biller*, and on the button's.
- Make the item, the account and a *Biller*, add a *Biller connection* of the kind *Simulator*, and press **Set up and check** until it says *Ready to take bills*.
- On release 26.12.0, or when the app was installed there, tick **Bill account** in **POS Studio**, under **Apps**, on the till's theme. At a counter or tablet till, add the item, press **Bill account**, look up 7012345, press **Use this account** and **Apply**. Tap the line, press **Open price**, type an amount and take payment. The receipt says *TRIAL: nothing was paid to a biller*.
- The simulator goes by the account's last two digits: 00 is not found, 01 refuses the payment, 02 works on it for two minutes, 03 keeps a payment you cancel. Any other pays, and gives back.
- With an account ending 03, open the sale in **Returns** and press **Cancel code** (from release 27.1.0 **Cancel with Biller**). It is refused, and a *Bill payment query* is waiting. Press **Actions**, *Biller does not have it*, then the same button again: the line can now be refunded.

![A Bill payment query at Asked, with the steps under Actions](screenshots/03_query.png)

## What it does not do

- It connects no real biller. A partner's service does.
- One bill a sale, online, at a counter or tablet till. The till will not hold a sale with a bill on it, and refuses the bill item offline.
- A bill paid with a method that gives a discount, taxed, or booked to another account is refused after payment and refunded. The check stops each of these before payment where it can see it.
- Reports that total sales count bill lines, because the line is on the sale; *Item-wise Sales Register* by item group shows how much. The ledger holds the money in the biller's account and not in income.
- It pays nobody from your bank. *Bills by day* says what each biller is owed, and finance settles it.
- Before an uninstall, disable each biller's item: it stays on sale, and nothing then checks or pays a bill. Finish open refunds first too, because the till can no longer cancel a payment and refuses the return of a line that is still paid. The app's records go with it. A private file of them, account numbers and the connections' keys included, stays on its package record (*Retail Extension Package*), as after an update on release 26.12.0: have an administrator delete it.

## Make it your own

The app's prefix is a setting (`BIL_PREFIX`); `tools/manifest/rename.py` makes your copy in one step.

## Versions

### 0.1.5

- **The till's words are right on release 27.1.0 too.** Its button **Cancel code** becomes **Cancel with Biller** there, and the app still sent the cashier to the old name. A refused cancel now says *Try the cancel again later*. The query and its notification tell head office the same, and that a sale cancelled in Desk needs no press at the till.
- In a copy, take `bills.py` and `tests/` again, and the two texts in `manifest.json` (now 0.1.1): the *Bill Payment Query*'s `description` and the `message` of *Bill payment needs an answer*. If you gave your service a label of your own, the button carries that label.

### 0.1.4

- **A bill whose sale was cancelled in Desk closes by itself.** The site asks the biller once, after the cancel is booked. When the biller kept the payment, *Bills by day* went on counting it in **To pay**, also after head office had recorded that the biller does not have it: only **Cancel code** on the sale's *Retail Partner Code* in Desk took it off. The next pass now closes it. A sale that stands still waits for the press at the till. The query says that its sale was cancelled, so nobody goes looking for it at the till. Head office has until that pass, a quarter of an hour at most, to put a wrong answer back: after it the payment stays closed. The till's own record of the bill, *Retail Partner Code*, goes on reading *Issued* until **Cancel code** is pressed there; no amount depends on it.
- The service alone: in a copy, take `service/` and `tests/` again. The manifest is unchanged.

### 0.1.3

- **Test connection says when the site refuses the app's key.** With no key, a withdrawn one, or a *Read* right taken away, no bill account can be looked up, a sale is flagged, and a bill already paid for waits; the test still said *Passed*. It now reads the record types that a call there reads (`readable` in `service/app.py`), asked for a record that is not there, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a *Read* right. The test writes nothing, so a lost right to write does not show. One right does not show: a *Read* on Item taken away, since the site still lets every app list its items' names. Nothing else the service answers has changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 0.1.2

- **A retailer whose site is down holds up nobody else's bills.** The hosted service took its retailers one after another, and waited a minute or more for a site that did not answer. It now serves 16 side by side.
- The tests walk a trial bill on the hosted service, from its lookup to its refund.

### 0.1.1

- **A trial biller gets *Ready* on a hosted service.** **Set up and check** told a *Simulator* connection that its address is not one on the internet, so a trial could not start. A copy run for one retailer was not affected. In a copy of 0.1.0, take `bills.py` again.

### 0.1.0

- First version in the kit: the account looked up on the till, the bill paid once after the sale, the biller contract with a simulator and a stand-in, the refund that waits for the biller, the button that sets an item up, *Bills by day* and the nightly look.
