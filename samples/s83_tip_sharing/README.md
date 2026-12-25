# S83: Tip sharing (`pp_tip`)

This app shares a week's tips among a store's staff. It adds up the tips taken at Pay on iVendNext POS, sets them beside each person's hours from the time clock at the till, and works out what each person gets by the store's own rule. The store manager checks the sheet and sends it; someone else, or the same person, approves it; payroll pays from the approved sheet. The app books nothing and pays nobody.

| Where | What happens |
|---|---|
| **Tip rule**, one for each store | the store manager says how tips are shared (*By hours* or *Tip-out by role*), whether cash tips count, and the first day of the week. Within the hour the service lists on it whoever clocked in or took a tip there in the last 14 days; the manager answers **Yes** or **No** for each |
| **Tip sheet** (*Draft*), one for each store and week | the service makes it at the week's first tip and keeps it up to date every hour. *What to do next* names what is missing: a till day not closed, a shift nobody ended, a person with no answer |
| **Tip sheet** → **Check and send** | the button works the shares out again. If anybody's amount moved, it shows the new figures and waits for another press; if not, the sheet goes to *Waiting for approval* |
| **Tip sheet** → **Actions** | the approver takes **Approve** or **Reject**. From *Waiting for approval* on, no figure changes, for anybody |
| **Tips by person** | the approved sheets, a row a person, the newest week first, with 0 for someone who gets nothing. Payroll exports it |

![An approved tip sheet on our test bench: 1,256.59 shared among five people by role, with a line added by hand for two of them](screenshots/01_tip_sheet.png)

![The store's tip rule: Bar 5%, Kitchen 10%, and Yes or No for each person](screenshots/02_tip_rule.png)

**Industries:** Hospitality

**When to use it:** staff share their tips, and somebody adds them up in a spreadsheet at the end of each week.

## Start from it

```bash
ivn new acme_tips --from s83
```

## How the shares are worked out

- **By hours:** the week's tips are one amount, divided by the hours of everyone in the pool.
- **Tip-out by role:** each role on the rule gets its percent of all the week's tips, by hours among its people. Whoever took the tips keeps the rest, in proportion to what they took. Tips taken by someone who is not in the pool (a manager covering the till) go, by hours, to the people whose role gets no percent.
- **Whose tip it is:** the server's on the check it paid, else whoever rang the sale.
- **Which week:** a tip belongs to its till day's week, so a tip at 00:30 on a day opened the evening before is that evening's. A shift belongs to the week it started in.
- **Cents:** each part is rounded down, and what is left over goes to the largest part. The parts and *Not shared* always add up to the tips.
- **Money with nobody to go to** stays on *Not shared*: the kitchen's 10% in a week when no cook clocked in. The manager gives it to someone with a line added by hand.

`share` in `tip.py` is all of it, about 50 lines, and `tests/test_shares.py` holds five examples worked out by hand.

## What to change

- **The rule:** `share` in `tip.py`: points a role, a share by the day, a minimum of hours.
- **The steps:** the workflow in `manifest.json`. The retailer can add steps of their own after *Waiting for approval* too, never before it: the service writes only a sheet in *Draft*, and knows an approved one by the mark the workflow writes.
- **How long a waiting sheet is read again:** `READ_WEEKS`.
- **The names:** the record types in `manifest.json`; `TIP_PREFIX` names them for the service.

More: the [recipe](../../recipes/tip_sharing.md).

**Who needs a licence:** a Desk user for each person who sends or approves a sheet, and for the payroll provider. Staff who sell or only clock in need a till sign-in, not a Desk user.

**The customer sets, in this order:**

1. On each POS Profile that takes tips, **Take Tips at Pay** and the **Tips Payable Account**: a Liability ledger that is not a Payable or Receivable account.
2. A user for everyone who shares in tips, the kitchen too. They sign in at a till as themselves and tap **Time clock** on *Me* to start and to finish.
3. A **Tip rule** for each store, made by a store manager (the role profile *Store Manager* has the rights).
4. Within the hour, **Yes** or **No** for each person on it and, by role, their tip role. The first sheet covers the first whole week that starts on or after the day the rule was made.
5. The role **Tip approver** (`PP TIP Approver`) for whoever signs off tips, and *iVendNext POS Payroll* for the payroll provider's user.

What the app's role may do, and no more: read and write the rules and the sheets, and make sheets; read POS Invoice, Journal Entry, Retail Open Check, Retail Time Clock Entry, POS Opening Entry, POS Profile, Company, Mode of Payment and System Settings; look up a store or a user. Every read of a retailer's record but System Settings names its fields: no customer, no item and no sale's total is asked for. Tips are read for the whole site, one date at a time; hours are read only for stores with a Tip rule, and shifts with no store.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s83_tip_sharing/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s83_tip_sharing/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Make a **Tip rule** for a store with **Week starts on** set to today's weekday (else its first sheet waits for the next week), ring a sale with a tip there and clock in and out at the till, then run `python3 service/app.py --pass service/.env.local`: the rule lists you, and the store has a *Tip sheet*.
- Press **Check and send** in the same week: *Not sent. The week ends on …*
- After the week, close its till days, run `--pass` again and press **Check and send**: *Sent: … shared among …*
- Change a time in *Retail Time Clock Entry* before you press: the first press shows the new figures, and the second sends them.

## What it does not do

- It books nothing: the tips stay in the *Tips Payable Account* until the accountant books the payout.
- Tips and the time clock work while the till is online. After an outage the manager adds a cash tip on the sheet and a missed shift in Desk.
- A tip written on a card slip afterwards, and a service charge, are not tips taken at Pay and are not on the sheet.
- There is no way back from *Approved*: payroll may have paid from it. A mistake is put right by hand on the next sheet, +10.00 for one person and -10.00 for another.
- Payroll's user can see drafts too, because a role can't be limited to a state: ask for the sheets with *Finished as* (`finished_as`) *Approved* only.
- **For one person's lines,** export the whole week and pick the person in the spreadsheet. On release 26.12.0, Desk's **Export** drops a filter on a line (a name, a role, an amount), and the file can have somebody else's line in place of the one on the screen. Ticked lines export their whole sheets.
- In some countries managers may not share in tips. The app doesn't know: the store answers **No** for them.

## Make it your own

The app's prefix is a setting (`TIP_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. A partner usually changes the rule itself, adds a payout file for one payroll system, or shares by the day.

## Versions

### 0.1.0

- First version in the kit: a week's tips shared by hours or tipped out by role, from the till's tip journals and the time clock, checked by one button and approved in a workflow the retailer can change.
- Manifest 0.1.1 (the report only): *Tips by person* shows everybody on an approved sheet, with 0 for someone who gets nothing. It hid them with a filter on the line, which Desk's **Export** drops on release 26.12.0: the file could have such a person in place of one who is paid. If you copied 0.1.0, take `manifest.json`; the service and its package are unchanged.
