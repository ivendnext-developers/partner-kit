# S65: Cash office (`pp_cof`)

This app runs the cash office in iVendNext Desk: the safe, the banking, cash audits and till differences, everything between the till drawer and the bank. The cash-office clerk opens the day's **safe day**, counts the safe and presses **Work out the safe**. The app adds up the day from the retailer's till days and closes: the floats issued, the pick-ups to the safe (cash taken out of a till during the day) and the change given out of it, the cash each cashier counted at the close, and the banking handed over. It adds the clerk's petty cash lines and shows the difference. The same press makes a **variance review** for each till close that is over or short, and sends it straight to treasury when it is above the store's limit. The clerk then prepares the **banking** by notes and coins, prints the **Cash collection receipt** and hands it to the cash-in-transit crew, who sign it. A **cash audit** reads the managers' spot counts of the tills and checks the safe. The app books nothing to the ledger.

![A safe day worked out on a demo site: the floats issued and the till closes of one store's day](screenshots/01_safe_day.png)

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
- **The fields:** `pp_cof_pickup` on Reason Code Master and `pp_cof_treasury_above` on Warehouse, and the records `PP COF Safe Day`, `PP COF Banking`, `PP COF Cash Audit` and `PP COF Variance Review` in `manifest.json`. `COF_PREFIX` names them for the service.

More: the [recipe](../../recipes/cash_office.md).

**The customer sets:**

- which cash-out and cash-in reasons move cash to or from the safe (tick *Cash to or from the safe* on each Reason Code Master);
- each store's *Treasury above* (on the Warehouse);
- the cash method's notes and coins (on its Mode of Payment, *Currency Denomination*);
- the roles: Accounts Users keep the safe and the banking; Retail Managers accept the reviews and run the audits; Accounts Managers accept the reviews sent to treasury and reopen a closed safe day.

Whoever chooses a store on a safe day or an audit needs *Select* on Warehouse: give it to Retail Manager and Accounts Manager in Role Permissions Manager where your site has not.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Open a till day with a float, take a pick-up with *Cash out* and a reason ticked *Cash to or from the safe*, and close the day a little over or short.
- In Desk, make a safe day for the store and today, press Work out the safe, type the count, then Close the safe day.
- Make a banking from the safe day, press Work out the banking, type the counts, fill in the crew and press Hand over.
- Open Variance review: the store manager's wait in *To review*, treasury's in *With treasury*.

## Versions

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
