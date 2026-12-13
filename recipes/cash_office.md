# Cash office: the recipe

A store's cash office keeps the safe, receives the tills' pick-ups, issues their floats, prepares the banking and hands it to the cash-in-transit crew, audits the cash, and explains every till close that is over or short. This recipe gives the retailer four records in iVendNext Desk: the **safe day**, the **banking**, the **cash audit** and the **variance review**. The app works out each one from what the tills already recorded, so nobody types a figure twice. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who builds a cash office app.

**Reference implementation:** `samples/s65_cash_office/`.

**When to use it.** The retailer takes cash at many tills and keeps a safe in each store. The tills do their part as they do today: a float at the day's opening, a *Cash out* with a reason for each pick-up, the count at the close, a manager's spot count during the day. The app reads all of that.

**The four rules, here.** No code runs inside the retailer's iVendNext. One service, a function paid per call, answers five Desk buttons. It reads and writes through the record API as the app's user. It reads the tills' days and closes and never changes them. It books nothing: the banking reaches the ledger from the bank statement, as it does today.

## What the store sees

1. **At the till.** Nothing new. A pick-up is the till's *Cash out* with a reason the store manager ticked *Cash to or from the safe*; change given to a till from the safe is a *Cash in* with such a reason.
2. **The safe day.** The clerk opens **PP COF Safe Day**, **+ Add**: the store and the date (today). On the store's first safe day only, the **Opening**; after that the app takes it from the last closed day. The clerk counts the safe, types **Counted** and **Float kept**, adds any petty cash paid from the safe as a line, saves and presses **Work out the safe**. The lines appear: each till's float issued, each pick-up, each till's counted cash at its close, the banking handed over that day. Then **Expected**, the **Difference** and **To bank**, and the other methods' totals (mobile money, card) for reference.

   ![A safe day worked out on a demo site](../samples/s65_cash_office/screenshots/01_safe_day.png)

3. **Closing it.** **Close the safe day** works it out again with the count as it is now, and closes it only if the safe is counted and any difference has a reason. A closed day is locked; an Accounts Manager can reopen it.
4. **The reviews.** The same press made a **PP COF Variance Review** for each till close that was over or short (open **PP COF Variance Review**: the store manager's wait in *To review*, treasury's in *With treasury*): the store manager explains it and accepts it, or sends it to treasury. One above the store's **Treasury above** goes straight to treasury, where an Accounts Manager accepts it. Each review is listed under its till close (*Cash office*).
5. **The banking.** From the closed safe day, **+ Add** a **PP COF Banking**, press **Work out the banking**: a row for each note and coin of the cash method and the **Expected** (the day's *To bank*). Type each count and press it again: the **Prepared** total and the **Difference**. Print the **Cash collection receipt**; the crew signs it.

   ![A banking on a demo site: its notes and coins counted, prepared against what the safe day says to bank](../samples/s65_cash_office/screenshots/02_banking.png)

   ![The cash collection receipt the crew signs](../samples/s65_cash_office/screenshots/03_receipt.png)

   Fill in the crew member's name and ID, the date and time, attach the signed receipt, and press **Hand over**. A handed-over banking is locked and goes out on the safe day of the date it was handed over.
6. **A cash audit.** A manager opens **PP COF Cash Audit**, the store and the date, counts the safe into **Safe counted** and presses **Work out the audit**: the managers' spot counts of the tills that day, and the safe against its day. Findings go to people with **Assign to**. A schedule is iVendFramework's **Auto Repeat** on an audit (weekly, monthly).

## The safe day

| Line | In or out | From |
|---|---|---|
| Float issued | out | each till day opened in the store: its opening amount in cash; and each *Cash in* whose reason is ticked *Cash to or from the safe* (change from the safe) |
| Pick-up | in | each *Cash out* on those till days whose reason is ticked *Cash to or from the safe* |
| Till close | in | each till close: the cash the cashier counted |
| Banking | out | each banking of the store handed over |
| Petty cash, Other in, Other out | as named | the lines the clerk adds, kept when the app works out the safe again |

The app reads each line from the store's records dated from the last closed safe day's date to this safe day's date, less what that closed day already counted. A till closed, or a banking handed over, after the clerk closed a day counts on the next day: never lost and never counted twice. The cash method is the Mode of Payment of type *Cash*. A till day belongs to the store of its POS Profile. The app works out a safe day only once the store's earlier safe days are closed, because each day's count is the next day's opening.

## Variance reviews

Each till close of the date with a difference on any method gets one review, made by *Work out the safe* (once per close, however often it is pressed): the till, the cashier, each method's difference and their size without sign. The store manager explains and accepts it, or sends it to treasury; above the store's *Treasury above* the app sends it there itself, by the workflow's step that only its role takes.

## The banking

The *Expected* comes from a closed safe day: its *To bank*, less the store's other bankings of that day that are not canceled. The notes and coins are those of the cash method (*Currency Denomination* on its Mode of Payment), largest first, each keeping a count already typed. A Banking is made once its safe day is closed: a rule refuses one on an open safe day at its first save, in words. The receipt is the Banking's default print. *Hand over* appears once the crew member's ID and the signed receipt are in (the date is today's unless changed); it works the banking out again and refuses, in words, until the crew member's name and the time are in too, and a difference has a reason.

## Cash audits

An audit has a store and a date, and is a spot audit or a scheduled one. A schedule uses iVendFramework's *Auto Repeat*, which a property setter switches on for the audit, as Customize Form does (a record type made with `allow_auto_repeat` refuses its install). *Work out the audit* reads the spot counts that the till's managers made on that date's till days (*Retail Drawer Spot Count*, the till's record) and the safe's expected from that date's safe day.

## Steps

1. **Add the record types** to your manifest (`doctypes`, their tables with `"istable": 1`, every worked-out field `read_only`), the two fields on Reason Code Master and Warehouse (`custom_fields`), and `allow_auto_repeat` on the audit.
2. **Add the workflows** (`workflows`): closing a safe day and handing a banking over `allowed` your integration role only, so only your service, after checking, takes those steps. Your service makes a review in its first state, then moves it to treasury by a step that your role may take. iVendFramework refuses a record made straight into a later state.
3. **Add the locks and the review's rule** (`save_rules`, `locked_in_state` and `required_when`).
4. **Add the five buttons** (`desk_actions`, `send_fields` `name`, `conditions` on the state, and on *Hand over* the crew's ID and receipt) and their services (`extension_subscriptions`, point `desk_action`). Read the store's POS Profiles, then that date's till days and closes, then their rows through each record's table (`parent`), side by side so a store far from your service pays three waits, not fifteen. Each write of the pressed record carries its `modified` as read.
5. **Add the receipt** (`print_formats`, Jinja, placing the letter head itself), the Connections (`links`), and a `documentation` property setter per record type.
6. **Check it before it reaches a retailer:** `python3 tools/check/check.py samples/s65_cash_office`.

## What the retailer does

1. **Install the app.** It adds the four records, the two fields, the workflows, the rules, the receipt and the buttons, and makes the role `PP COF Integration` and a separate user for the app, with that role alone. The role's reads are in the manifest (`role_rights`): POS Opening Entry, POS Closing Entry, POS Profile, Reason Code Master, Mode of Payment, Retail Drawer Spot Count and Warehouse. The rules, the services and the buttons are on from the install.
2. Tick the reasons that move cash to or from the safe (Reason Code Master, *Cash to or from the safe*), and set each store's **Treasury above** (Warehouse).
3. **Give the cash method its notes and coins** (Mode of Payment, *Currency Denomination*), if it has none.
4. **Give Select on Warehouse** to Retail Manager and Accounts Manager (Role Permissions Manager) where your site has not: whoever chooses a store on a safe day or an audit needs it.
5. **Decide who does what:** the safe and the banking (Accounts User), the reviews and the audits (Retail Manager), treasury's reviews and reopening a closed day (Accounts Manager).
6. **Make a workspace of the shop's own, *Cash office*,** with *Safe day* and *Banking* (a Workspace Manager: *+ New Workspace*, its **Module** the app's own), so a clerk finds them without searching: an app cannot add to the engine's own workspaces, and an update may write those again, dropping a card added to them.

## Limits

- **Reopening a closed day** (treasury) and working it out again does not carry a new count into later days already closed: reopen and work those out again too, in order.
- **A banking needs a closed safe day.** The app does not work out a banking without one: close the day first.
- **The counts are typed as totals** (the safe) and by notes and coins (the banking). A second count by another person is a version that you build.
- **The app posts nothing.** Cash in transit on the ledger, and the bank's confirmation matched to the banking, are versions that you build. They book money, so review them as money changes.
- **Offline:** the tills are unaffected. The cash office works in Desk; while the store is offline the clerk counts on paper and works the day out when the connection is back.
- Desk shows the steps **with the app's prefix** where a translation does not cover them.
- **Uninstalling** removes the cash office's records; the install's export keeps a copy.
