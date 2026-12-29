# Cash office: the recipe

A store's cash office keeps the safe, receives the tills' pick-ups, issues their floats, prepares the banking and hands it to the cash-in-transit crew, audits the cash, and explains every till close that is over or short. This recipe gives the retailer four records in iVendNext Desk: the **safe day**, the **banking**, the **cash audit** and the **variance review**. The app works out each one from what the tills already recorded, so nobody types a figure twice. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who builds a cash office app.

**Reference implementation:** `samples/s65_cash_office/`.

**When to use it.** The retailer takes cash at many tills and keeps a safe in each store. The tills do their part as they do today: a float at the day's opening, a *Cash out* with a reason for each pick-up, the count at the close, a manager's spot count during the day. The app reads all of that.

**The four rules, here.** No code runs inside the retailer's iVendNext. One service, a function paid per call, answers three Desk buttons and looks at the open tills every five minutes. It reads and writes through the record API as the app's user. It reads the tills' days and closes and never changes them. It books nothing: the banking reaches the ledger from the bank statement, as it does today.

**Who needs a licence** for *Cash office*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the store sees

1. **At the till.** Nothing new. A pick-up is the till's *Cash out* with a reason the store manager ticked *Cash to or from the safe*; change given to a till from the safe is a *Cash in* with such a reason.
2. **The safe day.** The clerk opens **PP COF Safe Day**, **+ Add**: the store and the date (today). On the store's first safe day only, the clerk works the day out once (the answer says it is the store's first safe day: type the Opening), types the **Opening** that then shows and works it out again; after that the app takes it from the last closed day. The clerk counts the safe, types **Counted** and **Float kept**, adds any petty cash paid from the safe as a line, saves and presses **Work out the safe**. The lines appear: each till's float issued, each pick-up, each till's counted cash at its close, the banking handed over that day. Then **Expected**, the **Difference** and **To bank**, and the other methods' totals (mobile money, card) for reference.

   ![A safe day worked out on a demo site (release 26.12.0): two floats issued, a pick-up and two till closes, with the totals, the difference and To bank](../samples/s65_cash_office/screenshots/01_safe_day.png)

3. **Closing it.** Once the day is worked out after its count, **Close the day** is in **Actions** (the workflow's own step, for Accounts User, Retail Manager and Accounts Manager). It is offered only when the safe is counted, the day was worked out with that count, and a difference, or till expenses over the store limit, has its reason; *Work out the safe* says what is still missing. A closed day is locked; an Accounts Manager can reopen it.
4. **The reviews.** **Work out the safe** also made a **PP COF Variance Review** for each till close that was over or short (open **PP COF Variance Review**: every review starts in *To review*; treasury's wait in *With treasury* once sent): the store manager explains it and accepts it, or sends it to treasury. One above the store's **Treasury above** is treasury's: the store manager's *Accept* is not offered on it, so they explain it and choose **Send to treasury**, where an Accounts Manager accepts it (their list **Reviews for treasury**). In a store that keeps shortages as owed, the review of a short close also says what is owed: see [A shortage kept as owed](#a-shortage-kept-as-owed). Each review is listed under its till close (*Cash office*). A till close reaches the cash office only once the till accepted the cashier's count: how far it may be off is the cashier's **POS Shift Profile** (*Variance Allowed*, an amount or a percent); at 0 the till refuses any close whose count differs, so no review is made.

   ![Two variance reviews on a demo site, each titled by its till: a close 2.00 short for treasury and one 0.50 over for the store](../samples/s65_cash_office/screenshots/05_reviews.png)
5. **The banking.** From the closed safe day, **+ Add** a **PP COF Banking**, press **Work out the banking**: a row for each note and coin of the cash method and the **Expected** (the day's *To bank*). Type each count and press it again: the **Prepared** total and the **Difference**. Print the **Cash collection receipt**; the crew signs it.

   ![A banking on a demo site: its notes and coins counted, prepared against what the safe day says to bank](../samples/s65_cash_office/screenshots/02_banking.png)

   ![The cash collection receipt the crew signs](../samples/s65_cash_office/screenshots/03_receipt.png)

   Fill in the crew member's name and ID, the date and time, attach the signed receipt, save, and choose **Hand over** from **Actions** (the workflow's step: it is offered once the banking is worked out and counted, the crew's details and the receipt are in, and a difference has a reason). If you change a count afterwards, **Hand over** leaves **Actions** until you press **Work out the banking** again. A handed-over banking is locked and goes out of the safe once, on the safe day of the day the crew took it or the first one worked out after that.
6. **A cash audit.** A manager opens **PP COF Cash Audit**, the store and the date, counts the safe into **Safe counted** and presses **Work out the audit**: the managers' spot counts of the tills that day, and the safe against its day. Findings go to people with **Assign to**. A schedule is iVendFramework's **Auto Repeat** on an audit (weekly, monthly).

## The safe day

| Line | In or out | From |
|---|---|---|
| Float issued | out | each till day opened in the store: its opening amount in cash; and each *Cash in* whose reason is ticked *Cash to or from the safe* (change from the safe) |
| Pick-up | in | each *Cash out* on those till days whose reason is ticked *Cash to or from the safe* |
| Till close | in | each till close: the cash the cashier counted |
| Banking | out | each banking of the store handed over, once; one that still waits for the crew has a line with no amount |
| Petty cash, Other in, Other out | as named | the lines the clerk adds, kept when the app works out the safe again |

The app reads each line from the store's records dated from the last closed safe day's date to this safe day's date, less what that closed day already counted. A till closed, or a banking handed over, after the clerk closed a day counts on the next day: never lost and never counted twice. The cash method is the Mode of Payment of type *Cash*. A second one whose account is in another currency is listed with the other methods, in its own currency. A till day belongs to the store of its POS Profile. The app works out a safe day only once the store's earlier safe days are closed, because each day's count is the next day's opening. A day that waits in a step the retailer added before *Closed* is not closed yet; one moved on after *Closed* stays closed.

**Bags that wait for the crew.** Where the crew does not come every day, a banking stays in the safe after it is made. The safe day lists it (*2,000.00 waits for the crew*) and leaves it out of what to bank: 4,500.00 counted, 1,000.00 kept and 2,000.00 in **Bagged already** give **To bank now** 1,500.00. Count the bags with the rest of the safe. The app finds a handed-over banking by whether a safe day has counted it. *Handed over on* starts at the day the banking was made and few people change it: left at that, the day *Hand over* was chosen stands for it. A date after the safe day's own says that the bag was still there that evening.

**A till close cancelled and counted again** after its safe day closed has a line with no amount that names the safe day with its cash. Leave that safe day closed.

## Till expenses

*Work out the safe* also adds up the store expenses the tills paid out in the day's till days (the till's **Expense**, iVendNext's Store Expense), one line each with its type and who paid it out, against the store's **Till expenses above** (Warehouse; 0: no limit). Over the limit, the day says by how much, and *Close the day* waits for a **Reason for the expenses**. Finance opens **Safe days over the expense limit** each week: every safe day whose till expenses went over, with its reason. An expense goes with its till's close: it is on the safe day that counts that close, so a till still trading when the safe is worked out brings its expenses on the next day. The app books nothing: the till's expense already posted.

![A safe day's till expenses on a demo site: 30.00 against the store's limit of 25.00, over by 5.00, with its reason](../samples/s65_cash_office/screenshots/04_till_expenses.png)

## Cash limit alerts

The till already has two cash limits, on the **POS Shift Profile**: at the *Warning Level* it asks the cashier to have some cash moved to the safe, and at the *Lock Out Level* it takes no more cash. Only the cashier sees that. The app tells the people who carry the cash.

- **Who is told.** The retailer names them on each store (Warehouse, **Cash alerts go to**): one or more Desk users, each with the role Accounts User, Retail Manager or Accounts Manager, or they get the message and cannot open the alert. They get an e-mail and a Desk notification when a till goes over, and again if it reaches the *Lock Out Level*. With nobody named, nobody is told and the list still fills.
- **The list.** **PP COF Cash Limit Alert** has one row each time a till goes over: since when, the count, the most counted, how it ended (*Cash taken out*, *Back under the limit*, *Day closed*), the minutes, and the cash taken out with who recorded it. Head office sorts it by *Minutes over* or *Most counted*. The three roles of the cash office read it; nobody types in it, and no workflow moves it.
- **Once each time.** A row stays open while the till is over, and the pass writes nothing while nothing changes. A till back under its level and over again later is a new row and a new message. A till over and emptied between two passes leaves no row: the cashier dealt with it.
- **Which tills.** Every open till day with a drawer, opened since the app was installed or updated and at most three days ago, whose POS Profile's default method is a *Cash* one with **Affects Tipple Point** ticked. Without that tick the till does not warn either.
- **From release 27.1.0 you can ask for the figure.** `till_cash` answers what an open till's drawer holds, its two limits, and the till's own word on whether each is reached, with nothing of the sales ([one figure at a time](../contracts/pages/one_figure.md#a-tills-cash)). Release 26.12.0 has no such call, so S65 works the figure out itself.

![The list on a demo site (release 26.12.0): one row for each time a till went over, with its store, state, since when, the most counted and the minutes](../samples/s65_cash_office/screenshots/06_limit_list.png)

**Count as the till counts.** An alert that disagrees with the till's own warning is worse than none:

| Part | Where from |
|---|---|
| The float | the day's opening amount in the default cash method |
| The sales | that method's payments on the day's submitted sales, in the company's currency; money given back on a return is a negative row |
| The movements | every *Cash In*, less every *Cash Out* and *Expense* |
| The change given | taken off from the release after 26.12.0; 26.12.0 counts the cash before change, so its till can warn early, and go on warning after a pick-up |
| The levels | the team's POS Shift Profile, else the cashier's |

The message gives both figures where they differ. The rule is `cof.py` `counts_change`: the till's version 3.0 (release 26.12 and its fix releases) counts before change, 3.1 and later take it off.

**Five things to copy.**

1. **Two sums, and no sale.** The list API adds up on the site (`sum(…)` with `group_by` the till day), so the service gets two totals a till day. The payments and the change are two reads: joined, a sale with two payment rows would count its change twice. Both name `posting_date`, which has an index; the sale's till day has none, so each is one read by date, however many tills are open.
2. **Levels with no right on staff records.** The cashier's shift profile is on their User record. Two hidden fields on the till day fetch its name as the day opens (`fetch_from` `user.custom_shift_profile` and `custom_team.shift_profile`). They are **Data** fields: a Link to a profile somebody has deleted would stop the day from opening.
3. **A cash movement keeps no time of its own.** The site gives each row the day's opening time as *creation*, and every row the time of the day's last save as *modified*. The service counts the rows by their place, and takes *modified* at the first pass that sees a new one.
4. **Times on the site's clock.** *Over since* is a Datetime with the default *Now*, which the site stamps. The end is that time plus the seconds since, so the service needs no time zone.
5. **Several people in one message.** A `Table MultiSelect` on the store and the same one on the alert, copied when the row is made, and the recipient `user,told`: the field in the row, then the table.

## Variance reviews

Each till close of the date with a difference on any method gets one review, made by *Work out the safe* (once per close, however often it is pressed): the till, the cashier, each method's difference and their size without sign. The store manager explains and accepts it, or sends it to treasury; above the store's *Treasury above* the store manager's *Accept* is not offered (a condition on that step): they explain it and send it to treasury, in **Reviews for treasury**.

## A shortage kept as owed

Some chains ask a cashier to make up a shortage above a small amount the store forgives. The app keeps that in the store's own words: which close, which person, how much by the store's rule, and whether it was paid. It takes nothing from anyone's pay and books nothing. It is off until a store ticks **Keep shortages as owed** (Warehouse), because asking staff to make up a shortage is not lawful everywhere: the retailer checks its law and its contracts first.

- **The amount** is the close's own differences added up over every method, less the store's **Forgive the first**: short by 8.00 with 5.00 forgiven, 3.00 is owed. The service writes it once, as it makes the review. Nobody types it, and no save changes it (`set_only_once`). A day that closes over owes nothing and takes nothing off an older shortage.
- **The words** (*Why*) give the sum, or why there is none: a method that differs in a second currency, or one that was not counted. A method the retailer never counts closes at its expected amount, so a sale rung as cash and paid by card looks like a shortage: the words then say to check for one.
- **The name.** The service proposes the day's opener on a day with no team, when nobody else could sell on it. On a team's day the manager picks. It is owed only once a manager has said what happened, named the person and chosen **Keep as owed**; a rule refuses the step with the next thing to do.
- **The money** comes in as any cash does: an *Other in* line on the safe day, or a *Cash in* at a till with a reason that is **not** ticked *Cash to or from the safe* (a ticked one is counted as change given out of the safe).
- **The end.** **Mark as paid**, by hand: a part paid goes in *Payments and notes*. To let one go, or to correct a name, **Send back**, then accept it or keep it again. **Shortages owed** lists what is still owed, with its total.
- **A close cancelled and counted again** gets a review of its own. Its words name the first one, and *Work out the safe* says what to do with the first, also where the new count adds up and makes no review.

![A review of a till that closed 8.00 short on a demo site (release 26.12.0): 3.00 owed after the first 5.00, and the person named](../samples/s65_cash_office/screenshots/07_shortage_owed.png)

**Three things to copy.** An update inserts the rules it adds before it rewrites a changed workflow: a new lock on a new state stops the update, so change a lock you have. Give a state an *Only Allow Edit For* of *Desk User* where two roles write in it: whoever has *Write* on the record may, and nobody else. And one service serves the sites that have not updated yet: a read that names a field they lack is refused, so ask again without it (`service/app.py` `store_settings`).

## The banking

The *Expected* comes from a closed safe day: its *To bank*, less what is in the bankings of earlier days, less the store's other bankings of that day that are not canceled. The notes and coins are those of the cash method (*Currency Denomination* on its Mode of Payment), largest first, each keeping a count already typed. A Banking is made once its safe day is closed: a rule refuses one on an open safe day at its first save, in words. The receipt is the Banking's default print. *Hand over* (in **Actions**) is offered once the banking is worked out and counted with no count changed since, the crew member's name, ID, the date and time and the signed receipt are in (the date starts at the day the banking is made: set it to the day the crew takes the money, since the receipt prints it), and a difference has a reason.

## Cash audits

An audit has a store and a date, and is a spot audit or a scheduled one. A schedule uses iVendFramework's *Auto Repeat*, which a property setter switches on for the audit, as Customize Form does (a record type made with `allow_auto_repeat` refuses its install). *Work out the audit* reads the spot counts that the till's managers made on that date's till days (*Retail Drawer Spot Count*, the till's record) and the safe's expected from that date's safe day. While an earlier safe day is open nobody can say what the safe should hold, so the answer names that day and compares nothing.

## Steps

1. **Add the record types** to your manifest (`doctypes`, their tables with `"istable": 1`, every worked-out field `read_only`), the fields on Reason Code Master, Warehouse and POS Opening Entry (`custom_fields`), and `allow_auto_repeat` on the audit.
2. **Add the workflows** (`workflows`): closing a safe day and handing a banking over are steps the people's roles take, each with a `condition` on the record's own fields that holds what your service would have checked (counted, worked out with that count, a reason for a difference), and `condition_words` the administrator reads. Treasury's reviews are a `condition` on the store manager's *Accept*. Give the last state of each workflow an `update_field` that marks the record as finished, and the first state the same field with no value, so the service still knows a finished record when the retailer adds a step ([approvals](approvals.md#your-app-must-still-work-after-the-change)). Your service only works figures out and makes a review in its first state; it takes no step. The retailer's administrator can then change who closes and who accepts, and add steps of their own, in the workflow's form ([approvals](approvals.md#when-the-customers-administrator-changes-it)).
3. **Add the locks and the review's rule** (`save_rules`, `locked_in_state` and `required_when`).
4. **Add the three buttons** (`desk_actions`, `send_fields` `name`, `conditions` on the state) and their services (`extension_subscriptions`, point `desk_action`). Read the store's POS Profiles, then that date's till days and closes, then their rows through each record's table (`parent`), side by side so a store far from your service pays three waits, not fifteen. Each write of the pressed record carries its `modified` as read.
5. **Add the pass** for the cash limit alerts: a `schedule` in `app.json`, `scheduled` in `function.entry`, a claim for each retailer (`function.Claimed`), served side by side so that one whose site is down holds up no other (S96 `service/app.py` `Service.run`), and the `notifications` on the alert.
6. **Add the receipt** (`print_formats`, Jinja, placing the letter head itself), the Connections (`links`), and a `documentation` property setter per record type.
7. **Check it before it reaches a retailer:** `python3 tools/check/check.py samples/s65_cash_office`.

## What the retailer does

1. **Install the app.** It adds the five records, their fields, the workflows, the rules, the receipt and the buttons, and makes the role `PP COF Integration` and a separate user for the app, with that role alone. The role's reads are in the manifest (`role_rights`): POS Opening Entry, POS Closing Entry, POS Profile, Reason Code Master, Mode of Payment, Retail Drawer Spot Count, Warehouse, Store Expense, POS Shift Profile and POS Invoice (two totals a till day). The rules, the services and the buttons are on from the install.
2. Tick the reasons that move cash to or from the safe (Reason Code Master, *Cash to or from the safe*), and set each store's **Treasury above** and **Till expenses above** (Warehouse); where a store keeps shortages as owed, tick **Keep shortages as owed**, set **Forgive the first**, and set *Variance Allowed* on its shift profiles above that. A warehouse opens for whoever may change it on the site, often **Item Manager**: *System Manager* alone meets *Page warehouse not found*.
3. **For cash limit alerts:** name the people on each store (Warehouse, **Cash alerts go to**), set **Warning Level** and **Lock Out Level** on each cashier's or team's POS Shift Profile (0 switches a level off), and tick **Affects Tipple Point** on the cash Mode of Payment, the default one on the POS Profile. Name nobody who counts blind at a till: the message gives the expected cash.
4. **Give the cash method its notes and coins** (Mode of Payment, *Currency Denomination*), if it has none.
5. **Give Select on Warehouse** to Retail Manager and Accounts Manager (Role Permissions Manager) where your site has not: whoever chooses a store on a safe day or an audit needs it.
6. **Decide who does what:** the safe and the banking (Accounts User), the reviews and the audits (Retail Manager), treasury's reviews and reopening a closed day (Accounts Manager).
7. **Make a workspace of the shop's own, *Cash office*,** with *Safe day* and *Banking* (a Workspace Manager: *+ New Workspace*, its **Module** the app's own), so a clerk finds them without searching: an app cannot add to the engine's own workspaces, and an update may write those again, dropping a card added to them. From release 26.12.0 Desk already gives the app's module a side menu of its own (the records and, under *Reports*, the three lists), so this step is for a shop that wants a workspace named *Cash office*.

## Limits

- **Close and Hand over check the figures as last worked out:** a step's condition reads the record's own fields and rows. A count, a float, an opening or a line changed after the work-out holds Close back, and a banking's note count changed, or a note row deleted or added, afterwards holds Hand over back, until it is worked out again.
- **Reopening a closed day** (treasury) and working it out again does not carry a new count into later days already closed: reopen and work those out again too, in order.
- **A retailer's own step after Closed, Handed over, Accepted, Owed or Paid** is not covered by the lock until its name is on the lock's rule (**Retail Save Rule**, *From these workflow states on*); add it again after an update that changes that rule. Give it the *Update Field* and *Update Value* of the state before it, so that a record which finished before version 1.3.0 is marked as it moves on.
- **A banking needs a closed safe day.** The app does not work out a banking without one: close the day first.
- **The counts are typed as totals** (the safe) and by notes and coins (the banking). A second count by another person is a version that you build.
- **The app posts nothing.** Cash in transit on the ledger, and the bank's confirmation matched to the banking, are versions that you build. They book money, so review them as money changes.
- **A cash limit alert comes up to five minutes late,** and for a till with no connection once its sales are sent. It is a message and a list: no amount on it goes into the safe's day.
- **Offline:** the tills are unaffected. The cash office works in Desk; while the store is offline the clerk counts on paper and works the day out when the connection is back.
- Desk shows the steps **with the app's prefix** where a translation does not cover them.
- **Uninstalling** removes the cash office's records; the install's export keeps a copy.
