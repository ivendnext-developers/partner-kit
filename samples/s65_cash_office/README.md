# S65: Cash office (`pp_cof`)

This app runs the cash office in iVendNext Desk: the safe, the banking, cash audits and till differences, everything between the till drawer and the bank. The cash-office clerk opens the day's **safe day**, counts the safe and presses **Work out the safe**. The app adds up the day from the retailer's till days and closes: the floats issued, the pick-ups to the safe (cash taken out of a till during the day) and the change given out of it, the cash each cashier counted at the close, and the banking handed over. It adds the clerk's petty cash lines and shows the difference. It also adds up the store expenses the tills paid out that day against the store's limit. The same press makes a **variance review** for each till close that is over or short; one above the store's limit is treasury's to accept. In a store that switches it on, the review of a till that closed short also says what is owed, and a manager may keep it under a person's name until it is paid. The clerk closes the day, and later hands the banking over, with the workflow's own steps, which the retailer's administrator can change. The clerk then prepares the **banking** by notes and coins, prints the **Cash collection receipt** and hands it to the cash-in-transit crew, who sign it. A **cash audit** reads the managers' spot counts of the tills and checks the safe. Every five minutes it also works out each open till's cash, as the till does for its own warning, and tells the people a store names when a till reaches its cash limit; a list keeps how long, how much and the cash taken out. The app books nothing to the ledger.

![A safe day worked out on a demo site (release 26.12.0): the floats issued, a pick-up and the till closes of one store's day](screenshots/01_safe_day.png)

![The same safe day's till expenses against the store's limit, over by 5.00, with its reason](screenshots/04_till_expenses.png)

![A review of a till that closed 8.00 short, in a store that forgives the first 5.00: 3.00 owed if kept, with the person named](screenshots/07_shortage_owed.png)

**Industries:** every industry

**When to use it:** a retailer that takes cash at many tills and keeps a safe in each store: supermarkets, pharmacies, restaurants, any chain with a cash office and a cash-in-transit service.

## Start from it

```bash
ivn new acme_cash_office --from s65
```

## What to change

What a partner usually changes:

- **The safe's lines:** a change fund kept apart from the takings, a second safe, or cash sent between stores (`cof.py` `safe_lines`).
- **The banking:** a second count by another person before the hand-over, several bags per banking, or the crew's receipt number (`cof.py` `handover_refusal`, the print *PP COF Cash collection receipt* in `manifest.json`).
- **Posting:** cash in transit booked to the ledger when the banking is handed over, and cleared from the bank statement. That books money: review it as such.
- **What a shortage kept as owed means:** a part paid as an amount (today it is a note), a lower amount by a manager's judgement, a team's shortage shared out, or an entry in the ledger (`cof.py` `owed_of`, `owed_review`). Each says what a named person owes: review it as money.
- **Who closes, hands over and accepts:** the workflows in `manifest.json` (each step's role and `condition`); the retailer's administrator can change them, and add steps of their own, in the workflow's form or the Workflow Builder. Keep each state's `update_field`: it is how the service knows that a record finished.
- **Who is told, and what the message says:** the four notifications in `manifest.json` (an e-mail and a Desk notification, for a till over its limit and for one that takes no more cash) and `cof.py` `limit_words`. How often the tills are looked at is the `schedule` in `app.json`.
- **The fields:** `pp_cof_pickup` on Reason Code Master, `pp_cof_treasury_above`, `pp_cof_expenses_above`, `pp_cof_alerts_to`, `pp_cof_keep_owed` and `pp_cof_forgive_first` on Warehouse, two hidden ones on POS Opening Entry, and the records `PP COF Safe Day`, `PP COF Banking`, `PP COF Cash Audit`, `PP COF Variance Review` and `PP COF Cash Limit Alert` in `manifest.json`. `COF_PREFIX` names them for the service.

More: the [recipe](../../recipes/cash_office.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:**

- which cash-out and cash-in reasons move cash to or from the safe (tick *Cash to or from the safe* on each Reason Code Master);
- each store's *Treasury above* and *Till expenses above* (on the Warehouse; whoever sets them needs the role that may change a warehouse, often *Item Manager*: *System Manager* alone meets *Page warehouse not found*);
- who is told when a till reaches its cash limit (*Cash alerts go to*, on the Warehouse: people with a Desk login, and the role Accounts User, Retail Manager or Accounts Manager to open the alert);
- the limits themselves, which are the till's own: *Warning Level* and *Lock Out Level* on the cashier's or the team's *POS Shift Profile*, with *Affects Tipple Point* ticked on the cash Mode of Payment, the default one on the POS Profile;
- the cash method's notes and coins (on its Mode of Payment, *Currency Denomination*);
- how far a cashier's count may be off at the close (the cashier's *POS Shift Profile*, *Variance Allowed*): at 0 the till refuses any close whose count differs, so no review is made;
- whether a store keeps shortages as owed, and how much of each it forgives (*Keep shortages as owed*, off, and *Forgive the first*, on the Warehouse; *Variance Allowed* above it). The retailer checks first that its country's law and its staff contracts allow it;
- the roles: Accounts Users keep the safe and the banking; Retail Managers accept the reviews and run the audits; Accounts Managers accept the reviews sent to treasury and reopen a closed safe day.

Whoever chooses a store on a safe day or an audit needs *Select* on Warehouse: give it to Retail Manager and Accounts Manager in Role Permissions Manager where your site has not.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Open a till day with a float, take a pick-up with *Cash out* and a reason ticked *Cash to or from the safe*, and close the day a little over or short.
- In Desk, make a safe day for the store and today, type the count, press Work out the safe, then choose Close the day from Actions.
- Make a banking from the safe day, press Work out the banking, type the counts and press it again, fill in the crew and the receipt, save, then choose Hand over from Actions.
- Pay an expense at a till over the store's *Till expenses above*: Work out the safe shows it and asks for a reason before the day closes; *Safe days over the expense limit* lists the day.
- Set a *Warning Level* on the cashier's POS Shift Profile, name somebody in *Cash alerts go to* on the store, open a till day and sell for cash until the till warns. Run one pass (`python3 service/app.py --pass service/.env.local`): one row in Cash limit alert, one message. Take cash out, run it again: the row says how it ended.
- Tick *Keep shortages as owed* on the store, *Forgive the first* 5, close a till day 8 short and press Work out the safe: the review says 3.00 is owed. Say what happened, save, choose Keep as owed, and open *Shortages owed*.
- Open Variance review: every review starts in *To review*; the store manager accepts the store's, and explains and sends the ones above the limit to treasury, who accepts them (their list *Reviews for treasury*).

## Versions

### 1.6.2

- **No code name at the head of the cash collection receipt.** On a site made new on release 26.12.0, the default letter head prints the record type's own name, *PP COF Banking*, over the record's number. The cash collection receipt now leaves that name out: the title below says what it is. A letter head of the retailer's own prints as they made it, less that name. In a copy, take the first line of the print format: [A print under the letter head](../../recipes/manifest.md#a-print-under-the-letter-head).
- The print format alone (manifest 0.7.1): nothing new to agree to.

### 1.6.1

- **A banking never expects a bag that the crew took after its safe day closed,** also where the bag was made that same evening. The service alone: no update for the retailer.

### 1.6.0

- **Money that is bagged is not asked for again.** A store whose crew comes on Mondays and Thursdays has bags waiting in the safe. The safe day lists each one (*2,000.00 waits for the crew*, no amount in or out), shows their sum in **Bagged already**, and **To bank now** leaves it out. A banking expects its own safe day's money alone, also when the bags of three days are made on Monday morning. Before, 4,500.00 in the safe with 1,000.00 kept and 2,000.00 bagged said *To bank 3,500.00*; it says 1,500.00 now, and so does the next banking.
- **A banking goes out of the safe once.** *Handed over on* starts at the day the banking was made. A bag made on Friday and collected on Monday with that date left as it was is now on Monday's safe day, the day *Hand over* was chosen; before, no safe day counted it and Monday read short by all of it. One that a safe day has counted never goes out again, also when its date is put right later. A date after the safe day's own means that the bag was still there that evening.
- **A till close cancelled and counted again** after its safe day closed adds nothing to the safe a second time: its line says which safe day has the cash already. Its other methods and its till's expenses are not listed again either. Counted again before that day is closed, it belongs to that day, though it is dated later.
- **A cash audit while an earlier safe day is open** says so and compares nothing. Before, it showed the whole safe as over.
- **Cash in a second currency** (a method of its own, whose account is in that currency) is listed under *Other methods* in that currency, and is not added to the safe.
- **The banking lists the store's own notes alone,** where a second cash method has notes set up too.
- **Records from before.** All of this is in the service, so also on a site still on 1.5.0, but for the two fields: *Bagged already* and *To bank now* come with the update, and until then the answer says how much of *To bank* is bagged. A banking that waited in the safe when the service changed goes out on the next safe day. One handed over before a safe day closed short by it is never taken out again; one that is handed over only now goes out on the next safe day, which is then over by it, once. A closed safe day keeps its figures.
- **For your own app, three things to copy** (`cof.py`). (1) `held_in`: ask whether a record was counted, by any day and not only the last, before you trust a date a person typed. (2) A line with no amount (`WAITS`) tells the next day what this one's count still held; it needed no new field, so it works on a site not yet updated. (3) The *Close* step's condition compares *To bank* with the count less the float, so *To bank* keeps that meaning and the new figure has a field of its own, in a section of its own: an update on release 26.12.0 puts new fields last on the form, whatever their place in the manifest. No workflow and no rule changes, and a retailer's own steps stay through the update.
- The three services stay as they were, with no new right.

### 1.5.0

- **A shortage kept as owed,** for a store that ticks *Keep shortages as owed* (off). The review of a till that closed short says what is owed: the close's own difference, every method added up, less the store's *Forgive the first*. It proposes the day's opener on a day with no team. A manager says what happened, names who owes it and chooses **Keep as owed**; **Mark as paid** ends it, **Send back** undoes it, and the list *Shortages owed* adds up what is still owed. The app takes nothing from anyone's pay and books nothing.
- **Nobody types the amount, and no save changes it:** *Amount owed* and *Why* are `set_only_once`, written as the service makes the review. Nothing is worked out where a method that differs is in a second currency or was not counted, and *Why* says so. A method the retailer never counts cannot show a sale rung on the wrong method, so *Why* says to check for one.
- **A step of the retailer's own after *Owed*** keeps the shortage on the list. The name and the explanation are locked there only once that state is on the lock rule's list.
- **A close cancelled and counted again:** the new review names the first one, and *Work out the safe* says what to do with it, also where the new count adds up.
- **For your own app, four things to copy.** (1) An update inserts the rules it adds before it rewrites a changed workflow, so a new lock that names a new state stops the update: change a lock you have. (2) `set_only_once` locks a figure in every state, the retailer's own included. (3) Let a step be taken and refuse it with a save rule that says what to fill in (`required_when` on the state): a condition hides the step without a word. (4) One service serves sites on both versions: a site that has not updated refuses a read that names a new field, so ask again without it (`store_settings`).
- The three services stay as they were, with no new right: an update keeps them on and consented. On release 26.12.0 it writes the review's workflow again, so make your change to it again. On release 27.1.0 a workflow the retailer changed is left as it is, and the changed lock names two states it does not have: so the update stops: add the states *PP COF Owed* and *PP COF Paid* (**Update Field** *finished_as*, **Update Value** *Owed* and *Paid*) first, then update, then add their steps.

### 1.4.1

- **A fix release counts as its release.** The till's version 3.0.1 is a fix release of 26.12 and counts cash before change, as 3.0.0 does; 1.4.0 took it for a later one, so an alert there would have come late or not at all. The service alone: no update for the retailer.

### 1.4.0

- **Cash limit alerts:** when a till's cash reaches the *Warning Level* or the *Lock Out Level* of its cashier's or team's POS Shift Profile, the people named on the store (*Cash alerts go to*) get an e-mail and a Desk notification, once each time, within about five minutes. **Cash limit alert** keeps one row each time: since when, how much, how it ended, for how many minutes, and the cash taken out.
- **The figure is the till's own,** to the cent (`cof.py` `drawer_of`): the float, the cash payments of the day's sales, *Cash In* less *Cash Out* and *Expense*, for the POS Profile's default cash method. On release 26.12.0 the till counts the cash handed over, before the change it gives back; a later release takes the change off. The service reads the till's version once an hour and counts as that till does.
- **It needs two more rights for the app's own user:** *Read* on POS Shift Profile and on POS Invoice, so the update asks for a consent. From the sales it reads two totals a till day, never a sale, an item or a customer.
- **A till day opened before the update is not followed:** the day notes its shift profiles as it opens (two hidden fields).
- The three buttons and their services stay as they were, byte for byte: an update keeps them on and consented.

### 1.3.0

- **A retailer's own steps:** a safe day that waits in a state the retailer added before *Closed* holds up the next day, as an open one does. Before, the next day was worked out over it, with a wrong *Opening* and *Expected*. A day moved on to a state after *Closed* stays closed, and a banking moved on after *Handed over* stays out of the safe; it was counted as still in it. The last state of each workflow writes a hidden mark on the record (`finished_as`), and the first one clears it. The change test is `tests/test_retailer_steps.py`; the rule for your own app is in [approvals](../../recipes/approvals.md#your-app-must-still-work-after-the-change).
- **Work out the safe** and **Work out the banking** work out in the first state only. The buttons stay until the record has finished: in a retailer's own state the answer says which state it is in, and that it must be sent back first.
- **Close the day waits for a line:** a petty cash line added, changed or deleted after *Work out the safe*, or an *Opening* typed after it, takes *Close the day* out of **Actions** until the safe is worked out again. Before, the day closed with the old *Expected*.
- *Reviews for treasury* shows a review until it is accepted, in whatever state it waits. A duplicated safe day or banking starts as not worked out.
- The three services and the app's rights stay as they were: an update keeps the services on and consented. On a site not yet updated, the hosted service already holds the next day up; the rest comes with the update.
- **If you had already changed a workflow:** on release 26.12.0 this update writes the three workflows again, so make your change again. On release 27.1.0 it leaves a workflow you changed as you have it: in the workflow's form, set **Update Field** *finished_as* on the first state with no value, and on each last state with **Update Value** *Closed*, *Handed over*, *Cancelled* or *Accepted*. Do the same on a state of your own after a last one. A record already moved on past a last state has no mark: send it back to the first state and finish it again.

### 1.2.0

From the walk of 19 Dec on a release 26.12.0 demo site:
- **Hand over waits for a recount to be worked out:** its condition (each role's copy) also needs each note's count times its value to be the amount *Work out the banking* wrote, and the banking to have the rows it wrote, so a count changed, or a row deleted or added, after the work-out takes **Hand over** out of **Actions** until the banking is worked out again; a banking whose notes add up hands over as before. The banking's help says so.
- **Words:** on a store's first safe day with no *Opening*, the answer says to type the Opening (it asked for a reason for the whole count); *Work out the banking* asks only for the crew's details and the receipt not yet in; a safe day's *Summary* states the expenses over the limit without a step, since it stays on the closed day; the description says *Work out the safe* makes the reviews.
- **Screens:** a variance review is titled by its till (the lane; *POS Profile* is its own field) and shows the cashier's name; an expense line shows who paid it by name; *Reviews for treasury* shows the state once.
- **One retailer's service** (not the hosted one) starts with the three secrets a 1.1 install hands back; it asked for 1.0's five.
- The three services stay as they were: an update keeps them on and consented. A banking or a review made before the update keeps its figures; a review shows the cashier's name from its next save, and an expense line written before it shows the login under *Paid by (login)*; its *Paid by* fills only on a safe day still open and worked out again.

### 1.1.0

- **Till expenses against a limit:** *Work out the safe* adds up the store expenses the tills paid out in the day's till days, one line each, against the store's new *Till expenses above* (Warehouse; 0: no limit). Over it, the day says by how much and *Close the day* waits for a *Reason for the expenses*; the report *Safe days over the expense limit* lists them. The app's role reads Store Expense.
- **Closing, handing over and treasury are the workflow's:** *Close the day* and *Hand over* are steps in **Actions** for Accounts User, Retail Manager and Accounts Manager, each with a condition holding what the service checked; the buttons *Close the safe day* and *Hand over*, and their services, are switched off by the update (removed with the app). A review above *Treasury above* is made in *To review* and the store manager's *Accept* is not offered on it, so they explain it and send it to treasury; the service moves no review. The three buttons left keep their services as they were: an update keeps them on and consented.

### 1.0.4

- From the cold walk of 14 Dec (`KITAPPSOWED3`): *Work out the safe* answers in one line (*Worked out: expected …, counted …, it adds up. To bank … once you close the day.*), and *Close the safe day* with the next step (*Closed: … To bank …: press + beside Banking at the top of this form.*, or *Nothing to bank.*); *Opening* shows once the day is worked out (it read 0.00 until then; on the store's first day, work it out, then type it). The *Date* still opens on today: a normal day makes today's. Help words and answers: the services stay switched on.

### 1.0.3

- From the cold re-walks of 14 Dec: the *Date* field says *One safe day a store and date. A day already made for that date: open it from the Safe day list.* A second safe day for a store and date still meets the framework's *Duplicate Name* at its save: a save rule cannot refuse it first, since the day's name is made from the same store and date. Help words only: the services stay switched on.

### 1.0.2

- From the cold re-walks of 14 Dec: *To bank* says to press **+** beside *Banking* at the top of the form (v16 shows no *Connections* heading). Manifest only.

### 1.0.1

From the supermarket walk of 10 Dec, a cash office clerk's stumbles:
- *Work out the safe*, *Close the safe day* and *Work out the banking* answer with the form itself once a count is in: no box over a form that kept its old *Difference* and *To bank* until the box closed. With nothing counted yet, the box still says what to do next. The safe's words use the form's own money sign (it read *KES* beside *Sh*).
- The safe's float lines name the lane, as its till closes do: a till day that names no terminal takes its close's (it read the POS Profile).
- *Counted* says *save, then press Work out the safe* (the button shows on a saved safe day). *To bank* says to close the day, then make its Banking.
- A Banking on an open safe day is refused at its first save, in the words *Work out the banking* used to give later. The Cash collection receipt is the Banking's default print.
- *Hand over* appears once the crew's ID and the signed receipt are in, and *Handed over on* starts at today: no confirm that is then refused.
- *Worked out* is hidden and no longer written: the service could write only UTC, never the store's zone (*Worked out by* and the record's history say who and when).
- The recipe's *What the retailer does* gains the step that makes a workspace of the shop's own, *Cash office*, with *Safe day* and *Banking* (an app cannot add to the engine's Retail workspace, which an update may write again).

### 1.0.0

- First version in the kit: the safe's day worked out from the tills' days and closes, the banking and its hand-over, cash audits, and a variance review of every till close with a difference.
