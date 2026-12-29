# S91: Gold-rate pricing (`pp_gld`)

This app prices gold from the day's gold rate. Someone at head office types the rate per gram for each purity and confirms it. The app's service then writes each gold item's price for that day only: rate × weight + making charge, in each unit the item sells in, on every price list the retailer names. Two checks at Pay keep a gold line from selling at any other price. It is the kit's first sample with a **check module**: a small sandboxed function that also runs on a till that is offline.

![A Gold rate in Draft: a rate per gram for each purity, the last rate beside it, how many items each one reprices, and Confirm under Actions](screenshots/01_gold_rate.png)

- **A mistyped rate is seen before it goes live.** Within a minute of a save the service writes beside each rate the last one, the change and the number of items. A rate more than one twentieth away from the last is not checked until the person fixes it or ticks *This change is right*. Nor is a purity's first rate, which has no last one: the record says what one real item would sell at, and asks for the same tick. **Confirm** is offered only for figures the service has checked.
- **No old price ends before the new one is there.** The service writes the day's price, reads it back, and only then ends the rows it replaces. An item it cannot price keeps the price it had until the app has priced it once.
- **A price row has its day as its start and its end.** With no rate confirmed for today a gold item has no price at all, and the two checks refuse it: it never sells at yesterday's rate.
- **A pass that was cut short is finished by the next.** The service compares what the site holds with what it should hold, and writes what differs.

![A mistyped rate: 22K is about ten times the last confirmed rate, so it is not checked, and there is no Confirm](screenshots/02_a_rate_far_from_the_last.png)

**Industries:** every industry

**When to use it:** coins, bars and pieces made to a standard weight. The same shape prices anything whose price follows a daily figure (silver, copper cable by the metre, fish at the auction price). A piece weighed at the counter needs its weight at the till, which this app does not read.

## Start from it

```bash
ivn new acme_gold_rate --from s91
```

## What to change

What a partner usually changes:

- **The formula:** `piece` and `prices` in `gold.py`. A second making charge, a percentage, a stone's price.
- **How far is far:** `FAR` in `gold.py`, one twentieth.
- **What the till says:** the sentences above `judge` in `gold.py`. Each must stay within 140 characters with no `<` or `>`: the till throws away the whole answer otherwise, and the sale goes through.
- **Who confirms:** the workflow on *Gold rate*. The service reads the mark that **Confirm** leaves (`confirmed_as`), so steps can be added on either side.
- **The check module needs its own build and our certificate.** iVendNext takes one module's bytes once on a site, so a copy of ours is refused beside the App library's *Gold-rate pricing*. Change its sentence in `module/src/point.rs`, build it with the [Wasm kit](../../tools/wasm_kit/README.md), and send us the source to certify.

More: the [recipe](../../recipes/gold_rate.md).

**Who needs a licence:** a Desk user for each person who types the rate. The app itself needs none.

**The customer sets, in this order:**

1. **The two checks.** Both arrive switched on at every till. Install when the stores are closed. If a store must go on ringing items at 0 that day, untick *Enabled* on *The no-price rule* until step 5.
2. **The role** *Gold rate keeper*, for the people who type the rate.
3. ***Gold pricing settings*:** every price list a gold sale can be on, and the rounding.
4. **On each gold item:** its weight in grams, its *Gold purity* and its *Making charge*.
5. **A price and a full discount** for anything that should ring at 0. Then, on both checks, the POS Profiles that can sell gold, or none for all.
6. **The day's *Gold rate*.** On later days, duplicate yesterday's: it brings the purities and no rate.

What the app's role may do, and no more: read Item, Price List and System Settings, read, write and create Item Price, and keep its own records. The service asks for named fields only. A price row that names a customer or a batch reaches it as the row's name, its item and its list.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s91_gold_rate/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s91_gold_rate/tests/canaries.py` (each rule that can fail, removed one at a time). The module: `python tools/wasm_kit/kit.py build samples/s91_gold_rate/module`, then `kit.py admit` with `module/samples/samples.json`.

On your own server, put the env file's names in place (`service/app.py` lists them) and run:

```bash
python3 service/app.py service/.env.local           # the till's check
python3 service/app.py --pass service/.env.local    # every minute
```

**Hosted, for many retailers:** `service/app.py` with `app.json` is the same service as a function with a pass a minute. Set `IVN_LIBRARY_APP` and `GLD_PREFIX` (your prefix). The App library's *Gold-rate pricing* is this sample, hosted.

## Try it

- Try installs the app but does not run its service. Put the service behind an https address the site can reach, and set that address on the check's record, *Gold price check*.
- Name a price list in *Gold pricing settings*. Make a *Gold purity*, 24K. Make an item that weighs 10 grams, 24K, with a making charge of 15.
- Add a *Gold rate* for today with 7.25 for 24K, save, and run `--pass`: there is no rate from an earlier day to compare it with, the item would sell at 87.50, and there is no **Confirm**. Type 72.50, save, and run `--pass`: it would sell at 740.00. Tick **This change is right**, save, and run `--pass`: **Confirm** appears under **Actions**. Press it, and run `--pass` again: the item's price is 740.00 for today.
- Add tomorrow's *Gold rate* with 725, save, and run `--pass`: the rate is about ten times the last one, and there is no **Confirm**.

## Try it at the till

- Scan the item: it rings 740.00. Press **Checkout**: the payment screen opens.
- Give the line 10% off and press **Checkout**: your discount is yours, and the sale goes on.
- Type another price on the line and press **Checkout**: the till refuses it, and says to ring it again.
- Scan an item that has no price and press **Checkout**: *The no-price rule* refuses the line. Turn the till's network off and do it again.
- Close the till day when you are done.

## What it does not do

- One rate a day for every store, in one currency. One weight and one making charge an item, and one tax for the piece.
- A sale rung on an offline till, or while the service is not answering, is not checked against today's price. iVendNext flags it for review.
- The module is not asked about a sale that also pays money back: the till asks the cashier *Continue anyway?* there.
- **To stop using it,** the retailer empties the price lists in *Gold pricing settings* and waits two minutes, then gives each gold item a price that starts tomorrow and has no end date, and uninstalls after the day's last sale. While a list is named, the app ends such a price, and gold would stand at 0 the next day.
- On release 26.12.0 an app that carries a module can be installed again after an uninstall only with its next version. From release 27.1.0 the same version installs again.
- It takes no gold from a customer: that is a trade-in ([S89](../s89_trade_in/README.md)).

## Versions

### 0.1.4

- **A purity's first rate no longer passes unseen.** With no last rate to compare it with, 7.25 typed for 72.50 was offered for **Confirm**, on the first day and each time a purity was added, and a coin of 740.00 sold at 87.50. The record now says that there is nothing to compare it with and what one real item would sell at, and asks for the tick *This change is right*. It also says so when the rate is more than one twentieth from what the record's finest other rate makes it by the karats in their names (22K is 22/24 of 24K: `beside` in `gold.py`). That is a hint: every first rate asks for the tick.
- **A rate of today that is being corrected is held against the last rate before today,** not against the slip in it (`last` in `service/app.py`). Putting a slip right took a tick, and gold went on selling at the wrong price until somebody found it. On a purity's first day there is no earlier rate, so its correction asks for the tick as its first rate did. ⚠ After a true jump of more than one twentieth, a second change on the same day asks for the tick again.
- A rate already checked by the version before stays checked.
- **Manifest 0.1.1:** the help under **Rates** and under *This change is right* says to look at *What to do*. In a copy, take `gold.py`, `service/` and `tests/` again, and those two lines of the manifest. The service works with the manifest you have.

### 0.1.3

- **When the site refuses the app's key, the retailer's own setting decides whether gold sells.** The check answers from what the last pass kept. With the key refused, no pass could read the next day's rate, and from that day the check refused every gold line in its own words (*There is no gold rate for 24K today*), whatever *When the service is down* said. A pass that the site refuses is now kept in mind (`lose` in `service/app.py`), and until one goes through a sale with gold on it is answered 403: *When the service is down* decides, on the same day too, since a rate corrected meanwhile would not be known. ⚠ The app comes with *Let it go on and flag it for review*. A sale with no gold is let through as before, once a first pass has read the site; before that every sale takes the setting. Gold brought back without its sale is still refused: that needs no rate. ⚠ An item given its *Gold purity* after the key was refused is not known to be gold until a pass goes through. **The no-price rule** stands beside it: an item with no price today is still refused at 0.
- **Gold no longer leaves the book with a right.** When the app's role loses *Read* on Item, iVendNext gives no error: it lists the items without their purity. Every gold item then left the app's book, and gold sold at any price with no flag. The same 403 now.
- **A price the app may not write is said.** With the role's *Write* or *Create* on Item Price lost, an item kept its old price, a new piece had whatever price somebody typed, and the check let both sell. The check now answers 403 for all gold, and *Items not priced* on the day's record says that the app's role may not write it.
- *There is no gold rate today* is said only when a pass has read today's rates; until then the check gives no answer. That is the first minute after midnight, or a site that no pass has reached since.
- **Test connection** reads one item with its purity, so a lost *Read* on Item shows. A lost right to write does not: the test writes nothing. Where a *Gold rate* saved in Draft shows no words and no **Confirm** after five minutes, press **Test connection** first. The rights to look at: *Read* on Item, Price List and System Settings; *Read*, *Write* and *Create* on Item Price.
- The service alone: in a copy, take `gold.py`, `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 0.1.2

- **Test connection says when the site refuses the app's key.** The check answers from what the last pass kept, so nothing shows at the till on the day itself, but the next day's prices are never written, and from then on the check refuses gold, whatever *When the service is down* says; the test still said *Passed*. It now reads what a pass reads (`readable` in `service/app.py`) and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. The test writes nothing, so a lost right to write does not show, nor does a *Read* on Item taken away. A sale's answer has not changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/contracts`. The manifest is unchanged.

### 0.1.1

- **A retailer whose site is down holds up nobody else's gold prices.** The hosted service took its retailers one after another, and waited a minute for a site that did not answer. It now serves 8 side by side.

### 0.1.0

- First version in the kit: the day's rate with its check before **Confirm**, the day's price rows, the check at Pay, and the certified module for a line with no price.
