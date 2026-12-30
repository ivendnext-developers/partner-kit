# S62: Liquor excise returns (`pp_exr`)

This app works out a liquor store's excise return from the retailer's stock, and keeps each return as filed. A liquor store files an excise return every month or quarter: what stock it had and what moved, in volume, by duty class (spirits, wine, beer ...), and often the volume of pure alcohol too. For each store, period and duty class, the app works out the opening stock, what came in, what went out, what stock counts changed and the closing stock, each in units, volume and pure alcohol. A return is worked out again at the press that files it, so what is filed is what the stock ledger says at that moment, and the app keeps it **as filed**: its figures are locked. Nothing changes at the till, and the worksheet prints one table per duty class.

![A return worked out: the summary and the first duty class's lines](screenshots/03_return.png)

**Industries:** Liquor and wine

**When to use it:** the retailer sells alcohol and reports volumes to an excise or licensing authority. The authority's form, its codes and its duty rates differ by country and state: they are the partner's version, built on these figures.

## Start from it

```bash
ivn new acme_excise --from s62
```

## What to change

What a partner usually changes:

- **The authority's form:** the print *PP EXR Excise return worksheet* in `manifest.json`, in the authority's layout, line codes or file.
- **The duty:** a rate per class or strength band, worked out from these volumes in `exr.py`.
- **More goods:** tobacco by stick or weight, or sweetened drinks by liter, in place of the item's `pp_exr_ml` and `pp_exr_abv`.
- **The period:** a return per month for every store at once, made by one press.
- **The steps:** a check before a return is filed, or a state after it: the retailer's administrator adds either in the workflow's form ([the clicks](../../recipes/liquor_excise_returns.md#when-the-retailer-changes-the-steps)).
- **The record types' names:** `EXR_PREFIX` for the service.

More: the [recipe](../../recipes/liquor_excise_returns.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:**

- the retailer's duty classes, each with the authority's code;
- on each liquor item, its **Duty class**, **Millilitres per stock unit** and **Alcohol by volume**. The app leaves an item with no duty class out of every return;
- the roles: Stock Users make returns and work them out; the Stock Manager checks and files them.

Close each till's last day of the period before midnight, so that day's sales fall in the right period.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Sell a bottle of an item with a duty class.
- In Desk, make a return for this store that ends today and press Work out the return; the bottle is under Sold. Press Check and file as a Stock Manager: the period is not over, so nothing is filed and the message names tomorrow.
- Make a second return that ends yesterday and work it out. Book a goods receipt for the store dated yesterday, then press Check and file: the return stays a draft and the message gives both figures. Press it again: it is Filed.
- Close the till day when you are done.

## Versions

### 1.4.1

- **No code name at the head of the worksheet.** On a site made new on release 26.12.0, the default letter head prints the record type's own name, *PP EXR Return*, over the record's number. The worksheet now leaves that name out: the title below says what it is. A letter head of the retailer's own prints as they made it, less that name. In a copy, take the first line of the print format: [A print under the letter head](../../recipes/manifest.md#a-print-under-the-letter-head).
- **Print opens the worksheet.** Until now it opened Desk's standard layout, and the person chose the worksheet each time.
- The manifest alone (0.4.1): nothing new to agree to.

### 1.4.0

- **A return is filed once its period is over.** Before this version **Check and file** also filed a return whose **To** was today or later, with no warning: what was sold after the press was missing from a return that is filed and locked. It now files nothing until the day after **To**, writes nothing, and says that day. The day is the site's own, which dates the sales of every store on it, one in another time zone too.
- **Work out the return** still works while the period runs, from the books so far. A return already filed stays as it is: if it was filed early, make a new return for the same period and compare.
- The service alone: in a copy, take `exr.py`, `service/` and `tests/` again. The manifest is unchanged, and no new right is needed: the service asks for the return itself, and only on the days when the answer depends on where the site is.

### 1.3.1

- **A return is never worked out, or filed, without the items' figures.** When the app's role loses *Read* on Item, iVendNext gives no error: it lists the items without their class, millilitres and strength. **Work out the return** then wrote 0 litres, and **Check and file** could file and lock that. A field that does not come back is now a right that is missing: both buttons say so, and nothing is written.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template`. The manifest is unchanged.

### 1.3.0

- **A retailer's own step before *Filed*.** An administrator can add one, for example *Area manager checked*. Until 1.2 a return that waited there could never be filed: only **Check and file** files a return, and the button was on a draft alone. Now the button files the return from the state that the retailer's own step leads to, and on a draft it says that another step comes first.
- **What was checked is what is filed.** A late receipt, a count or a till day booked while the return waits holds the filing. The answer gives both figures and nothing is written: the return goes back to *Draft*, is worked out and checked again. **Work out the return** works on a draft only, and says so elsewhere.
- **A step after *Filed*** leaves the return filed, by a hidden mark (`finished_as`) that the service writes as it files. The worksheet of a return that waits says *Not filed yet*, and that of one moved on no longer says *Draft*.
- The workflow, the two services, the lock and the app's rights are as they were in 1.2.0, so an update from it keeps the retailer's steps and a return that waits at one. **Check and file** files it once the workflow's *File* row starts at that step: the administrator moves the row ([step 4](../../recipes/liquor_excise_returns.md#when-the-retailer-changes-the-steps)), which the recipe of 1.2 said to leave alone. An update from 1.1.2 or earlier writes the workflow again on release 26.12.0: send waiting returns back to *Draft* first and add your steps after. The buttons change with the update, not before it. Desk's side menu for the app is headed *Liquor excise returns*, not by its prefix. A return that was already moved past *Filed* before the update has no mark: it stays filed, so do not press its buttons or send it back. Manifest 0.4.0. The change test is `tests/test_retailer_steps.py`.

### 1.2.0

- **A return is checked before it is filed.** Before this version, **File** was a step under *Actions* that checked nothing: a return worked out before a late goods receipt, a count or a till day dated into its period was filed on the old figures, and one never worked out was filed with no lines (since 1.0.0). The Stock Manager now presses **Check and file**: a return whose figures did not move is filed at that one press; one that moved stays in *Draft* with the new figures, and the message gives both. It also says when an item has no millilitres or strength, so its volume is left out. Press it before the form goes to the authority.
- **A till day still posting is named.** A closing of 50 sales or more posts in the background and can fail, and until it has posted its sales may be in no ledger. While a closing of the store, dated in the period, reads *Draft*, *Queued* or *Failed*, **Work out the return** says that the figures are not final, and **Check and file** waits: both name the closing, its till and its state, and say who does what next.
- **Returns already filed** stay as they are. To check one, make a new return for the same store, period and unit, press **Work out the return** and compare. If they differ, press **Check and file** on the new return and send the authority its figures as a correction; if not, drop it.
- A second service, `file` (`/exr/file`), so an update asks the retailer to agree to it once; `work` is unchanged and stays on. A hidden field on the return, `checked_move`. Two new rights, both *Read*: **POS Closing Entry** and **POS Profile** (a closing names its till's profile, the profile its store), in the same consent. A service you run for one retailer needs `PP_FILE_SECRET`, handed back at install as `pp_exr:sub:file`; without it, *Check and file* answers 401. Until a site updates, its **File** step stays as it was: press **Work out the return** right before you file. Manifest 0.3.0.

### 1.1.2

- The workflow opens laid out in the Workflow Builder: the manifest carries its picture (`workflow_data`) and each state's and step's box (`workflow_builder_id`). Nothing else changed. Manifest 0.2.2.

### 1.1.1

- Desk shows plain names (Excise return, Draft, Dropped) through the manifest's `translations` block, so a search for *excise return* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.1.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.0

- First version in the kit: excise return figures per store and period, worked out from the stock ledger and kept as filed.
- The company's till posting setting decides the date of a till's sales.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
