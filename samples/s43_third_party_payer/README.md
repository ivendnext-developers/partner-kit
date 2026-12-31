# S43: Third-party payer (`pp_icp`)

This app is a payer service for any third party that pays part of a sale, such as an insurer. In many markets a pharmacy cannot sell to most of its patients without their insurer: the insurer pays part of the sale, and the patient pays the rest. An optical plan works the same way, and so does a company that pays for what its staff buy. The retailer fills in the app's payers, plans, formularies and members as records. At the till, the app answers the payer door, the extension point where a payer service splits a sale, line by line, so the customer pays only their share. The app then makes a claim from each sale, writes the claims to a file, and follows each claim until it is paid. The payer's share plus the customer's share always equals the sale, to the minor unit (the cent, or the currency's smallest unit).

![The till after Payer: the health plan's share, 160.00, is one part, and the line says the customer pays 40.00](screenshots/01_payer_split.png)

**Industries:** Optical, Pharmacy

The first data set is one generic insurer, a sample and not a real insurer: a partner replaces it with each real payer's terms. Two more load with no code change: a company paying 70% of what its staff buy, up to a sum each month, and a drug maker's patient program, one pack free after every two.

**When to use it:** a third party pays part of a sale, the retailer claims it afterwards, and the customer pays only their share at the till.

## Start from it

```bash
ivn new acme_payer --from s43
```

## What to change

What a partner usually changes:

- the payers, plans and formularies: the data set files in `datasets/` (`generic_insurer.json`, `corporate_account.json`, `patient_program.json`); `python3 samples/s43_third_party_payer/dataset.py records datasets/generic_insurer.json` lists the records a set makes;
- how a sale is split: `copay.py`;
- how claims are made, filed and matched: `claims.py` and `service/app.py`;
- how one insurer is asked at the till: a service of your own, from `standin/insurer_service.py` ([Write your insurer's link](../../recipes/insurer_link.md));
- the service's address: `allowed_urls` and the payer service's endpoint in `manifest.json` name the sample's test address; write your service's address there.

More: the [recipe](../../recipes/third_party_payer.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:**

- where a payer needs each line's dose and frequency, a line detail named *Frequency* (a Transaction Item Attribute, active) beside the counter-rules app's *Dose*. Staff type both on the till's line, and the claims read them;
- the clearing mode: a separate mode of payment of type Custom, named in the payer service's settings as `clearing_mode` and on each payer till's POS Profile;
- *May Sell on a Payer* on the cashiers' Retail Permission;
- the payers and the members.

The role **PP ICP Integration** needs no read from the retailer's administrator. The install gives it read on POS Invoice and Sales Invoice, the two record types the feed follows. The manifest's `role_rights` give it read on Retail Payer Record, Item, Item Price, Price List and Customer.

Give the role **PP ICP Claims Clerk** to whoever enrolls members and files claims. The manifest's `role_rights` give it *Select* on Customer, so the *Customer* box of a new plan member or payer lists the store's customers to pick from. *Select* fills that list only, with what the customer search shows for each customer: their ID (their name, unless your customers are numbered by a series), group, territory, mobile number and main address. The clerk cannot open a customer's record or read anything else on it. Plans and formularies pick a price list, items and item groups, which the clerk's role does not read: your administrator makes them, and the payers too.

**Enroll members from a file:** a clerk types a member, or an administrator loads a list with Desk's **Data Import** (record type *Plan member*, *Insert New Records*).

- **Who runs it:** a System Manager who also has the role **PP ICP Member Import** (*Plan member import* in Desk). *Data Import* opens for a System Manager only, and the right to import members is that role's alone.
- **The file:** copy [`members_example.csv`](members_example.csv). *Customer* is the customer's ID in Desk, and *Plan* the plan's *Name*. *Customer*, *Plan* and *Member number* are filled on every row; leave the rest empty where you have nothing. Keep member numbers as text, so that leading zeros stay.
- **The customers come first.** The import makes none: it stops at a customer the store does not have, until you match the name to another customer or skip the row.
- **A list loaded twice enrolls nobody twice.** A save rule refuses a customer who is already on that plan with the same member number and the same *Valid from*, in the form too. The other rows go in. A renewal from a later day is a new member: give the old one a *Valid to* first, or the cashier has both to choose from. For members you already typed, use the same *Valid from* in the file, or leave them out. A new member number, or a move to another plan, is changed on the member: in a file it would add a second cover.
- **Leavers:** export the members with *ID* and *Valid to* alone, fill in *Valid to*, and load the file with *Update Existing Records*.
- The import keeps its file, which holds each member's number: delete the import when it is done.

**Needs POS build `2.1.0.691` or later.** On an earlier site, the install warns that `role_rights` is unknown and skips it. The feed's user then gets no read and the clerk gets no *Select*, so the events wait. A build older still stops the install at the payer service, because it does not know the service's `line_net`. The service's log says which record type the site refused (`ivn logs`). Members and claims are health data for a pharmacy: run the service where the law of the retailer's country lets that data go.

**Switching the payer on:** do this once, after the install. The install leaves the payer service off until the store names its clearing mode, which a manifest may not carry. In Desk, open **Retail Extension Subscription** *Third-party payer* and add `clearing_mode` to **Settings for this extension point**, naming the store's mode of payment for the clearing. Keep the two settings already there (`bill_back_role`, `line_net`) as they are: changing `line_net` clears the consent. The settings then read:

```json
{"bill_back_role": "PP ICP Integration", "line_net": true, "clearing_mode": "Billed to payer"}
```

Then tick **Enabled** and save. Only one payer service may answer a POS Profile. If another payer service is on for the same tills, give each service separate tills in **Only for these POS Profiles**, or switch the other one off. Otherwise the save says *One payer service per POS Profile*.

**A discount on the whole sale:** on prices without tax, the service asks the till for each line's net amount (`line_net` in `manifest.json`). It then puts the discount on the amount's basis in each line's ratio, so the service bills the plan to the cent. This is exact when every tax on the line is a percentage of its net. A fixed charge's share overstates the discount's tax. A till that does not send the net gets the older reading, which under-reads the discount's tax by up to the co-pay on it.

**A medicine the plan does not list:** when the plan names a price list, the customer pays in full, on the same sale, for an item the list does not carry or carries at zero. The plan's leg, its line on the payment screen, shows the plan's share of the lines it lists. The rest, the co-pay and any medicine off the list, stays as the customer's balance on the same sale, and the customer pays it with any tender. From POS build 2.1.0.749, the split names the item: the cashier reads the service's message (*⟨item⟩ is not on ⟨payer⟩'s list: the customer pays it.*, or *has no price on* for a zero) under the payer's leg. Before that build, no screen names it. The till keeps that line at the price it gives it without the plan (the customer's default list, else the store's). A sale with no line on the list is *no cover*: sell it without the payer.

**A monthly allowance per customer:** a plan's *Monthly allowance per customer* is the most its payer pays for one customer on that plan in a calendar month, at all the retailer's stores. What the payer has already paid for them this month counts, on any of its plans. The payer pays up to what is left, and the customer pays the rest on the same sale. With nothing left, the till says so and the customer pays it all. The service keeps no balance: at each press of **Payer** it adds up the customer's own booked payer sales of the month, less what their returns gave back.

- The month is the sale's own date, on the site's clock. Nothing carries over. The return of last month's sale gives nothing to this month.
- One customer record is one allowance: members kept under one customer record share it, and a customer enrolled twice still has one.
- The plan's co-pay and its limit for one sale apply first. What the customer pays past the allowance is no co-pay, so *Maximum co-pay* does not lower it.
- On a sale that takes the last of it, the till shows the smaller share and not the reason. The service sends the reason, and the till keeps it with the sale.
- **Two sales open at once for one customer can together go over it.** A sale counts once it is booked, and an answer is good for ten minutes. The next press counts both. To see one customer's month, press **Build claims**, then open the *Claims* report by customer and sale date. To put a sum right, file the claim, enter what the payer does pay on a remittance, press **Match**, then **Bill to the customer** on the claim.
- A staff price list goes on the plan and on each staff member's own customer record (or their customer group), or the prices change on the day the allowance runs out.
- Leave the integration user as the install made it: a sale that this user may not read is not counted.
- If the retailer's companies keep different currencies, make one payer for each: an allowance is a sum in one currency.

**A co-pay of its own for a product:** a plan has one *Co-pay %*. A formulary row, an item's or an item group's, may carry its own: 10% on local medicines and 40% on imported ones, for example. A row's 0 is *the plan's*, because iVendNext keeps an empty number as 0; tick **No co-pay** on a row the customer pays nothing for. An item's own row wins over its group's, with the plan's co-pay if it names none. A row for a group is for the items of that very group: a group above it does not match. A plan that covers every item may name a formulary too: its rows then say what is different.

- When the covered lines of a sale have one co-pay, the split is what it always was. When they have more than one, each line keeps its own.
- **The limit for a sale** is shared by the lines in proportion to what each costs, and each line's co-pay is taken of its part.
- ***Maximum co-pay*** is for the whole sale. When it cuts the co-pay, each line's comes down in the same proportion.

An example: a local medicine of 300.00 at 10%, an imported one of 200.00 at 40%, and a limit of 400.00 for a sale. The part inside the limit is 240.00 and 160.00, so the co-pay is 24.00 and 64.00. The payer pays 216.00 + 96.00 = 312.00, and the customer 188.00: the 88.00 and the 100.00 past the limit. With a *Maximum co-pay* of 66.00, the co-pay is 18.00 and 48.00; the payer pays 222.00 + 112.00 = 334.00 and the customer 166.00.

**A patient program:** on a plan, *Units to buy* and *Units then free* say how many units are free each time the customer has bought so many, and *Most units per customer* and *In how many days* say how much the plan pays for one customer over time. The sponsor, such as a drug maker, is the *Payer*, and each patient a *Plan member*. A free unit has no co-pay: the payer pays all of it, inside the plan's limit for a sale and its monthly allowance. **Set *Co-pay %* to 100 when the patient pays for the packs they buy:** at 0, the payer is billed for those too. The service keeps no balance. At each press of **Payer** it counts the customer's own booked sales of the items on the sale, at all the retailer's stores, less what came back.

- **What counts as bought:** units on this plan, and units on a sale that no payer paid part of. In the usual program the patient pays for the packs they buy (a *Co-pay %* of 100), and the till takes no payer that pays nothing, so those are ordinary sales. The cashier need not press **Payer** for them; when they do, the till says how many are left to buy. Units on another plan do not count, nor a line that cost nothing. An order placed at the till counts when it is delivered, once.
- **From when:** the member's *Valid from*, or the day the member was enrolled when it is empty. After a renewal, the first of the customer's members on the plan says when.
- **Each item is counted by itself,** in its stock unit: three strips of ten are 30.
- **Which units were free** is read back from the answer that the till kept with the sale (its `code`), so terms you change today never change what was given before.
- **A return** gives back what it used, in whole units: a free pack that comes back is owed again, and a bought one is to buy again. When a part of a line comes back, the money goes back in proportion, and the free units are taken as the nearest whole number. Tick *Returned whole or not at all* to rule that out.
- ***Most units on a sale***, on a formulary row, counts the packs the patient pays for too: set it to at least the units to buy and the units then free together, or no pack of one large sale is free.
- ***Most units per customer*** counts the units the plan paid for. When the patient pays for what they buy, those are the free ones.
- Two sales open at once for one customer can both be given the same free unit, as with the allowance.
- A sale the payer pays whole is one payment. If the till says *Split. Add at least two parts*, add cash, leave it at 0, and press **Complete**: the till leaves it out (a card at 0 it asks to charge).

**Ask the insurer at the till:** a plan that names an **Insurer link** in *Ask the insurer through* asks the insurer at each press of **Payer**. What the insurer approves of each line is what it pays, in place of the plan's own rules, which only work out what is asked for. The cashier reads the insurer's reason for a medicine it does not pay, and for a refusal. When the insurer says nothing in time there is no cover, in the till's own words.

- **A partner writes the link** for each insurer, on [one page](../../recipes/insurer_link.md). To try it with nobody, choose the *Kind* **Practice insurer**: a member number that ends in 00 is refused, 01 is approved in part, 02 takes 20 seconds, 03 does not answer, and any other is approved.
- **One approval for one sale.** The till asks again when the basket changes, and at **Pay** after ten minutes. While the lines, the member and the prescription stay the same, the approval is used again; when they change, a new one replaces it. A sale taken up from hold, or sent to another till, keeps its approval too. If its lines change after the hold, it is a new question, and the first approval is canceled about an hour later.
- **The insurer is told, with nobody pressing anything.** Every 15 minutes the service looks at the approvals. One whose sale was not finished within an hour of the last time the till asked is canceled, as is one whose sale was canceled; one that the insurer is still deciding has a day. Each return is told once. When the insurer does not answer, the service tells it again at the next run: of a cancel for a month, of a return for three days. *Approvals* in Desk shows each one: *Used* is a booked sale, *Closed* is one that the insurer knows is not used, *Moved* is one that a later row carries on, and *To close* is one that it has not answered about yet.
- **The approval number** is kept with the sale (in the payer's answer on its Retail Payer Record), on its claim, and in the claims file where the payer's columns show it.
- **What leaves the store** for a plan with a link: the member's number, card number and policy number, the prescription that the payer service's settings send, the plan, the store, the date, the sale's reference, the site's address, and the items, GTINs, quantities and amounts of the lines the plan covers. A plan with no link sends nothing to anybody.
- A sale approved and then left on hold for more than an hour is asked about again when the cashier takes it up.

**A payer's own columns in the claims file:** on the *Payer*, *Columns of the claims file* takes one row for each column, in the payer's order: what it *Shows*, the *Heading* the payer wants, and for *The same text on every row* the text (such as the number the payer knows you by). *Dates in the file* sets how a date is written. With no row, the file is the standard one, which has no approval number. A file still holds 300 claims at most; the answer says when more are ready.

**The sponsor's report:** **Make a sponsor report** on a plan makes a *Sponsor report*: a row for each of the last twelve months with how many patients, units and free units and the payer's amount, less what came back, as a CSV. It counts the plan's claims, so press **Build claims** first; packs that the patient paid in full are on no claim and not in it, nor is a claim that the payer refused or that was billed to the customer. A sale canceled after its claim was made drops out once **Make the claims file** has been pressed. Units are in the item's stock unit; a claim made before 0.8.0 has none kept, and counts its quantity as sold (a box as 1). It names no patient. Tick *The sponsor may see who the patients are* on the plan, and a second file has a row for each patient, with the customer and the member number.

On a plan *Returned whole or not at all*, a return that takes any line the plan paid part of takes every line it paid part of, each in full. A line the customer paid in full is not part of that, and comes back by itself (from POS build 2.1.0.749; before it, a return took back every line of the sale). Otherwise the off-list line follows the payer sale's rules: a plan that switches the store's promotions off switches them off for that line too, and the till refuses a tender with a payment discount on a payer sale.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Choose an insured customer, press Checkout, then press Payer on the payment screen.
- The payer's share is taken as one line; the customer pays the rest.
- Close the till day when you are done.

## Versions

### 0.10.0

- **The app speaks Arabic.** Its records, help texts and buttons carry Arabic in the manifest (`translations`). A Desk button answers in the language of whoever pressed it. The till's ask names no language (`payer/1`), so the cashier's sentences are in the site's own language, *Language* in System Settings, read once an hour. An insurer's own sentence stays in the insurer's language.
- **One new right, so the update asks for consent:** *Read* on System Settings. The service asks for that record once an hour, keeps its *Language* and nothing else of it. Until a site takes the update, its till is answered in English, as before; a Desk button already answers in the reader's language.
- What the app writes on a claim or a remittance line for people to read (why it is incomplete, *Result*, *rejected by the payer*) is in the language of whoever pressed.
- The choices in *Status*, *Kind* and *Shows* are stored as before and shown in the reader's language. A payer's claims file is the same in every language.
- The sentences and their Arabic are in `words.py`. To add a language, add its map there and its entry in the manifest; `tests/test_words.py` fails while a sentence is missing.
- In a copy, take `words.py` (new; name it in app.json's `package`), `copay.py`, `claims.py`, `service/`, `tests/`, `Dockerfile`, and the manifest's `translations` and new right. Move the service first.

### 0.9.0

- **An insurer can be asked at the till** whether it approves the sale (*Ask the insurer at the till*, above). A plan that names no link works as before, and reads one field more.
- **Each payer can have its own columns in its claims file,** with its own headings and dates (*A payer's own columns in the claims file*, above). A payer with none gets the same file as before.
- The update adds three record types (*Insurer link*, *Approval*, *Claims file column*) and no right on a record of the store's own. The service now also runs by itself every 15 minutes: CitiXsys hosting does that; on your own server, run `python3 service/app.py --pass <your env file>` every 15 minutes if a plan asks its insurer.
- A store on an earlier version of the manifest keeps its payer, its claims and its files.
- In a copy, take `service/` (`insurers.py` is new), `copay.py`, `claims.py`, `standin/`, `tests/` and `Dockerfile` again, the manifest's new fields and record types, and `schedule` and `timeout` in `app.json`.

### 0.8.0

- **A co-pay by product.** A formulary row, an item's or a group's, may carry its own *Co-pay %*, or *No co-pay* (*A co-pay of its own for a product*, above). An existing plan splits as before, to the cent.
- **Patient programs.** So many units free after so many bought, a most units for each customer in so many days, and a report for the sponsor by month (*A patient program*, above). Each claim line now keeps its *Units paid* and its *Free units*.
- **What the service reads more:** on a plan with a program, the customer's sales of the items on the sale, with a payer or none: their numbers, dates, quantities and amounts, and the payer's answer kept with each. On any other plan it reads no sale that it did not read before.
- **A plan that covers every item shows its *Formulary* box too.** The service always followed the rows of a formulary left there. ⚠ If you changed a plan from *Formulary items* to *Every item* and its formulary is still named, look at it: clear the box if the rows should not count.
- A store on an earlier version of the manifest keeps its payer, its claims and its files. The update adds one Desk button and its service. On your own server, set `IVN_SECRET_REPORT` after the update; until then only that button is refused.
- In a copy, take `service/`, `copay.py`, `claims.py`, `dataset.py` and `tests/` again, and the manifest's new fields, record type, service and button.

### 0.7.3

- **A sale is billed to its payer although its plan member was tidied away before the claim.** A claim links its member and its plan, and iVendNext refuses a link to a record that is not there. So when a clerk deleted, renamed or merged a *Plan member*, or an administrator renamed or deleted a *Payer plan*, after the sale and before **Build claims**, no claim was made: the press said *1 failed*, or, when nothing else was waiting, answered with an error (since 0.1.0). The claim is now made from the sale. A member renamed, or deleted because the customer was enrolled twice, is found again by the end of its number, on the same plan and day. When there is none, the claim has no member and no number, and its *Missing* says how the number ended. A plan that is gone is left empty.
- **Sales already waiting are claimed at the next press.** The event feed kept them.
- **A payer whose *Code* was changed is still billed.** The sale names the old code, so the service took it for another service's and never came back to it. It now finds the payer by its customer record. When two payers share that record and the sale's member is gone, or the payer's customer record was changed too, the sale waits and the press names it: rename the payer back to its old code and press **Build claims**. A return whose sale was passed over before 0.7.3 waits in the same way, and for good: its sale has no claim.
- **Another payer service on the same site keeps its own sales,** also when both use the same payer code. A sale is this app's when its plan member is, or when the site names the same payer service on it as on this app's newest claim. A sale by one of your payer codes that is neither waits, and the press names it.
- **Build claims names the sales** that it could not claim, and those whose claim has no member number: two of each, and how many more.
- **What to check once:** if a payer's *Code* was changed before 0.7.3, the sales then waiting were passed over for good. Compare the payer's account with its claims. Change a payer's *Name* rather than its *Code*: the monthly allowance still counts by the code, so it starts again from nothing in the month of the change.
- The service alone: in a copy, take `service/`, `claims.py` and `tests/` again. The manifest is unchanged.

### 0.7.2

- **A line sold by the box is covered again, or the payer is not reached.** When the app's role loses *Read* on Item, iVendNext gives no error: it lists the items without their stock unit. A line sold in another unit than its price on the plan's list then had no price, so the payer's share was the customer's to pay. A field that does not come back is now a right that is missing: the till says that the payer cannot be reached, and **Test connection** fails.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 0.7.1

- **Test connection says when the site refuses the app's key.** With no key, a withdrawn one, or a *Read* right taken away, the till says that the payer cannot be reached, and no button on a claim works; the test still said *Passed*. It now reads the record types that a call there reads (`readable` in `service/app.py`), asked for a record that is not there, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a *Read* right. The test writes nothing, so a lost right to write does not show. One right does not show: a *Read* on Item taken away, since the site still lets every app list its items' names. Nothing else the service answers has changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 0.7.0

- **Members can be enrolled from a file** (*Enroll members from a file*, above). A company with hundreds of staff had each one typed. The member record now takes Desk's Data Import. A new role, *Plan member import*, reads, adds, changes and imports members and picks customers from the list (*Select*). The update asks the administrator's consent for it, and nobody has it until the store gives it. The manifest makes the record importable with a property setter, not with `allow_import` on the record type: an update leaves that key out, and then stops at an *Import* right on the type's own rows.
- **The same member is not enrolled twice.** A new save rule refuses it, from a file or typed. Members already there twice stay, and still take changes; delete the one you do not need, since the till offers both.
- **A line's share is never more than the line costs.** This needs a plan that pays in full, with *Most units on a sale* on two or more items, and a sale where the covered units of a line cost a part of a cent: one tablet of a box of four at 20.33, or a discount that does not divide evenly. The cent left over from rounding could then go to a line already paid whole. The till refused the answer, and the customer had no cover on that sale (rare; since 0.1.0). The cent now goes to a line that has room for it. No answer that the till took has changed. This part is the service's, so a store on an earlier version of the manifest gets it at once.

### 0.6.0

- **A plan can have a monthly allowance per customer** (*Monthly allowance per customer*, above). A company pays for what its staff buy up to a sum each month, and the person pays the rest at the till. A plan with 0 there splits as before, and no sale is read. A site on an earlier version of the manifest has no such field, and keeps its payer.
- **Who entered a remittance stays in the store.** Claims and remittances were read whole, and each save was answered with the whole record, and with them came the sign-in name of the person who made or changed them (since 0.1.0). Each is now asked for by its fields, and saved with `bulk_update`, whose answer holds only what was refused. The service writes their lines back, and a save clears a line's field that is sent without its value: **if you add a field to a claim's or a remittance's lines, add it to `CLAIM_LINES` or `REMIT_LINES` in `service/app.py`**, or **Match** and a return empty it.
- **A press of Payer no longer reads the member's policy number and card number.** The split uses neither. The claims still read them.
- A claims file goes out only when the store's answer says which lines it holds: a read refused for any reason but a field the store does not have yet makes no file.

### 0.5.12

- **The plan goes by the price the till takes, on release 26.12.0 and on 27.1.0.** On a plan with its own price list, an item can have a price by the box for everyone and a price by the tablet for one customer. Sold by the box, release 26.12.0 takes the box's price; release 27.1.0 takes the customer's own, times the tablets in the box. The service took the box's on both. So on 27.1.0, where one of the two is 0, a plan could pay for an item the till sells at the store's own price, or pay nothing for one it sells at the plan's. Now, when the two releases would decide a line differently, the service asks iVendNext for its own price of that line. Every other line costs no extra read.
- **A price with a *Packing Unit* counts only for a quantity it fits.** A price by the ten is no price of three, and the till passes over it. (A price by the tablet that stands in for a box with no price of its own counts whatever its *Packing Unit*, as at the till.) The service did not read the field (since 0.1.0), so where such a price stood beside a 0, or alone, the plan could pay for a line the till sold at the store's own price, or the other way round.
- **Who made a payer, a plan or a member stays in the store.** The payer, the plan, the member, the formulary, the price list and the sale's payer record were read whole, and with them the sign-in name of the person who made or changed them. The service used and kept none of it. It now asks for the fields it uses. (Claims and remittances, which it writes back, are still read whole.)
- **The app's menu in Desk has its name** (*Third-party payer*) as its heading. It showed the app's code name.
- **Sales already made** keep their split. On release 26.12.0 only the *Packing Unit* case could be wrong: look at each item that has a price with a *Packing Unit* on a plan's list, and at that plan's sales of it. A store that sold on 27.1.0 with an earlier copy of this service also looks at each item with a price for one customer in one unit and for everyone in another, where one of the two is 0.
- **One limit.** Where the releases differ and the store's *Selling Settings* fall back to the default price list, iVendNext answers an item at 0 with the default list's price. The service then goes by whether the answer is the plan's price, so a default price equal to the plan's reads as the plan's.
- The figures are the service's, so a store on an earlier version of the manifest gets them at once. The manifest changes one sentence of its description and adds the heading; no right, service or button.

### 0.5.11

- **A price that starts on a day counts from that day.** On a plan with its own price list, an item can have two prices in force: the old one left open, and a new one from a later *Valid From*. The service took the one the store sent first, and a store sends them in no set order, so it was chance (since 0.1.0). When one of the two is 0, the plan could pay for an item it had stopped paying for, or pay nothing for one it had started to pay for. The same went for a customer's own price beside the one for everyone. The service now takes the price the till takes: the sale's own customer's first, then the newest *Valid From*. When neither price is 0, nothing changes: the split is of the till's own amounts.
- **A claim is made from the fields it uses.** **Build claims**, and each button that puts a return on its claim, read the whole of the sale or return, and with it the customer's phone, e-mail and address, the payments and the taxes (since 0.1.0). The service used none of them, and kept none. It now asks for each field by name: the sale's number, date, store, customer and payer record; each line's item, barcode, quantity and unit; and a line's *Dose* and *Frequency*. The claims are the same.
- **Sales already made** keep their split, and their claims follow it. To find the ones to check, take each item with two prices in force together on a plan's list (an old one left open and a newer one, or a customer's own beside everyone's) where one of them is 0, and look at that plan's sales of it while both were in force.
- All of it is the service's, so a store on an earlier version of the manifest gets it at once. The manifest changes one sentence of its description; no right, service or button.

### 0.5.10

- **A price made for another customer never leaves the store.** On a plan with its own price list, each press of **Payer** read every price of the sale's items on that list (since 0.1.0). Prices made for other customers came with those customers' names, and prices for one supplier or one lot came too. The service did not use the other customers' or the lots' prices, and kept none of them. It now reads only the prices for everyone and those of the sale's own customer, with no customer's name.
- **A price for a supplier no longer puts an item on the plan's list.** This needs a list that is both for selling and for buying. The till never sells at such a price, and yet the plan paid its share of the item. When it is the item's only price on the list, the customer now pays for it, as for any item off the list. If the plan should pay for it, add a price for it on that list with *Customer*, *Supplier* and *Batch No* empty.
- All of it is the service's, so a store on an earlier version of the manifest gets it at once. The manifest changes one sentence of its description; no right, service or button.

### 0.5.9

- **Bill to the customer** and **Settle as it stands** read the claim's remittance lines and its sale's returns as they stand when pressed. Before (since 0.1.0), a line corrected or added and not matched was not seen: a claim of 100 with a line corrected from 70 to 65 billed the customer 30 where 35 was due, and a second payment typed and not matched was billed to the customer as well. Goods returned since the last **Build claims** were billed too. Now nothing is billed or settled: for a line, the answer names the remittance to press **Match** on; a return is put on the claim, and the answer says what the payer's share was and is now. Press again if it is still to bill or settle. When nothing changed, nothing is asked.
- **Make the claims file** puts the sales' returns on their claims first, so the file never asks for goods that came back.
- **Make the claims file** no longer stops at about 30 claims: it reads all the claims at once and marks them sent four at a time. One file holds up to 300 claims, and the answer says when more are ready. Before, about 30 claims took the ten seconds Desk waits; a press cut off there left claims *Ready* that the file already held, and the next press put them in a second file. Now the next press finds them by the file itself, marks them sent and makes no second file. While some are left, the answer says to press again before you send the file (a store far from the service takes more presses).
- **Most units on a sale** counts the item over the whole sale, in its stock unit. Before (since 0.1.0), each line of the till had the limit to itself, so six packs from two lots passed a limit of three.
- A rejected claim that the payer then pays in full reads *Paid*. A rejected claim whose goods all came back reads *Returned*, and **Mark ready** no longer sends one with nothing left to claim. A claim the payer paid in full before it was sent again is left out of the file and reads *Paid*.
- **Match** says so when it changes the *Received* of a claim already billed to the customer.
- A read that names many records is split into several, so that each fits the 4,094 bytes a store takes in a request line.
- **Claims billed or settled before this version** keep their figures. Press **Build claims**, then **Match** once on each remittance: a claim settled on an old amount is opened again when the payer still owes some of it. For the billed ones, compare *Billed to the customer* in the *Claims* report with *Payer's share* less *Received* (nothing, when that is below zero); an accountant puts a difference right with a journal entry. Where goods came back after the bill, the return may already have put it right, on the invoice or at the till: the return's Retail Payer Record says how much (*Of It, Billed Back Earlier*).
- All of it is the service's, so a store on an earlier version of the manifest gets it at once. The manifest changes one help text; no right, service or button.

### 0.5.8

- **A remittance line's *Claim* box finds a claim by its sale's number:** typed whole or scanned, or by the digits after its last dash. Pick it from the list by its number (**Enter** takes the marked one: two stores' numbers can end alike). The list shows ten: when the claim is not in it, type the whole number. Before, only the customer's name found it. Desk's search skips a field that may open a record of any type (a *Dynamic Link*), which the claim's *Sale* was: a till sale or an invoice. The manifest now shows *Sale* as text (one `property_setters` entry), so claims made by any earlier version are found from the update on, with nothing copied and nothing to press. The number on a claim no longer opens the sale: whoever may read sales finds it by that number in the list its *Sale type* names, usually *POS Invoice*. The claims clerk's role never could.
- **Settle as it stands** makes the same check of *Received* as **Bill to the customer**. When a payment was counted twice before 0.5.7, or its remittance was deleted since, nothing is settled: the claim is put right, and the answer says what *Received* was and is now. Press again if it is still to settle.
- **Mark ready** and **Settle as it stands** answer with the sale's number, not the claim's long reference, and the three reports on claims show it.
- A store still on an earlier version gets the check and the answers from the service, and the search and the reports' column with its update.

### 0.5.7

- **Match** counts each line of a remittance once, however often it is pressed. Before (since 0.1.0), every press added the payment to the claim's *Received* again. A clerk presses twice on a normal day: a long remittance runs past the ten seconds Desk waits, or one line named the wrong claim and was corrected. A claim of 100 paid 60 then read *Paid*, *Received* 120, and the 40 the payer left could not be billed; paid 30, the customer was billed 40 where 70 was due. A rejected claim, corrected and sent again, was rejected again by the old remittance.
- The claim now notes what each remittance paid on it (*Returns and remittances counted*), in the same save as *Received*. A line corrected to another amount or another claim takes the place of what it counted before: the wrong claim loses only what the line gave it and waits for the payer again, and the answer names it. What a deleted remittance had paid no longer counts.
- **Match** stops before Desk stops waiting, and says how many claims are left: press it again. It matches four claims at a time, about 70 a press on a store that answers in a tenth of a second. The remittance's own save, which writes every line, has the time that is left (300 lines take four presses and 1,500 about 25). A line that names no claim of the payer is said in the answer.
- **Bill to the customer** first checks *Received* against the remittances the claim holds. When it changes, nothing is billed: the answer says what *Received* was and is now, and the clerk checks the claim and presses again.
- **A claim an earlier version counted twice** keeps its figures until a clerk presses **Match** on a remittance that names it, or **Bill to the customer** on the claim. Press **Match** on each remittance matched before this version, and again while the answer says claims are left: only claims that were wrong change. Either press works out *Received* from the matched remittances, and the answer says what it was and what it is now. A claim already billed to the customer keeps that bill, and the answer says to check it.
- A store still on an earlier version of the manifest gets all this from the service; there, the claim's field is still named *Returns*.

### 0.5.6

- On a plan *Returned whole or not at all*, a medicine the customer paid in full now comes back by itself (POS build 2.1.0.749 and later). The till counts only the lines the plan paid part of: a return that takes any of them takes every one, whole, and the unlisted medicine is not part of that. The plan's field says so in Desk. The sample's return rule (`copay.return_split`, which the claims follow) counts the same lines. Give it every sale line, with a payer share of 0 for a line the plan paid nothing of (a filed claim leaves those out). It refuses in the till's words: *A sale ⟨payer⟩ paid part of is returned whole: return every line it paid for.*

### 0.5.5

- A medicine off the plan's list no longer stops the cover. Before, the payer refused the whole sale (*The payer won't cover these lines*). The pharmacist then voided the medicine and rang it again as a second sale, typing the customer, the prescription and the policy twice. Now the plan pays its share of the medicines it lists, and the customer pays the unlisted one in full on the same sale: the plan's leg shows the plan's share, and the rest stays as the customer's balance. A medicine at zero on the list works the same way. A sale with no medicine on the list is *no cover*, as before. The claim bills only the listed lines, as the door booked them. On a plan returned whole or not at all, a return took back the unlisted line too, until POS build 2.1.0.749 (see 0.5.6).

### 0.5.4

- The claims file names each claim by its sale's number (the receipt's, such as `WLD-26-000070`) and each line by its position on the sale (1, 2, …). Before, it named the till's long reference and the sale line's internal row. A clerk who matches a remittance finds the claim in the *Claim* box by the customer's name (by the sale's number since 0.5.8). The claim keeps a separate reference, which the payer door and the receipt share, and every amount is the one the door booked.
- **Dose and frequency** fill from the sale's line details: the counter-rules app's *Dose*, typed on the till's line for the dispensing label, and *Frequency* where the store has made a line detail of that name. A claim shows its sale's number in Desk (its title), and the clerk finds it by that number. A Desk sale has no line details: the clerk types them on the claim where the payer needs them.
- One press of *Build claims* now reads a busy day. It reads 500 sales at a time and opens only the sales that carry a payer leg; before, it opened every sale. After 430 ordinary sales it took 17 presses to reach one insured sale; now it takes one. An incomplete claim names its line by position.

### 0.5.3

- The claims clerk enrolls members. The role **PP ICP Claims Clerk** gets *Select* on Customer (`role_rights`), so **New Plan member** lists the store's customers in its *Customer* box. Before, it said *Not permitted* for Customer and emptied the box on save, and only the site's Administrator could add a member. *Select* fills the list (each customer's ID, group, territory, mobile number and main address), never opens a customer's record. The update asks the administrator's consent for this right. Updating an installed copy needs POS build `2.1.0.696` or later (an earlier build refuses the update with *name a role of your own*; a fresh install works on `2.1.0.691`).

### 0.5.2

- Desk shows plain names (Payer, Payer plan, Claim, Claim batch, Remittance) through the manifest's `translations` block, so a search for *claim* finds the record. The stored names are unchanged: an installed site keeps its records.

### 0.5.1

- **Make the claims file** also attaches the file to its claims batch as a private file named after the batch (`<batch>.csv`), so the claims clerk downloads it from the batch's attachments instead of copying it out of the field. The field keeps the same text. A site whose allowed file types leave out csv still gets the batch, and the press says to copy the file from the field.
- The README shows the exact settings line that switches the payer on, and what to do when a second payer service answers the same tills.

### 0.5.0

- Asks the till for each line's net (`line_net`), so a discount on the whole sale bills the plan to the cent: on a 50.60 sale at a 20% co-pay, 15% tax and 20% off, the plan was billed 0.33 too much before and nothing too much now.
- **The consent text changes.** It now also says *each line's amount before tax and charges*: the service gets each line's net, which the price, discount and amount it already had imply. Updating from the App library keeps the payer service on, and its consent carries over with the new words recorded. Only a store whose administrator edits the payer service's settings manually in Desk has its consent cleared and ticks it again.
- *Store* where the manifest said *shop*.

### 0.4.0

- The role's reads beyond the feed's (Retail Payer Record, Item, Item Price, Price List, Customer) move into the manifest (`role_rights`), and the install gives the feed's user its two reads, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 0.3.1

- The claims file writes each value unchanged.

### 0.3.0

- Reads a payer sale's details from its payer record (POS 2.1.0 build 672 or later): the sale, then the Retail Payer Record it names, each record line matched to its sale line by position. Asks for a read on seven record types.

### 0.2.0

- Installs the payer service on the POS app's payer door (POS 2.1.0 build 667 or later) and the claims clerk's Bill to the customer button, in one manifest.
- Answers in the shipped payer contract, money in whole minor units, checked against the contract's schema.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 0.1.0

- First version in the kit: an insurer's or a company's share of a sale, split by the plan's rules and claimed from the sales.
