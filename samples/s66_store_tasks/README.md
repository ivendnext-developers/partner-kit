# S66: Store tasks and audits (`pp_tsk`)

This app runs a store's daily checklists on a phone, with a sign-off and findings. A supermarket chain's stores run the same checklists every day: pre-opening, section readiness, close-down, promotion readiness, the night hand-over. Staff who sign in to iVendNext Desk (supervisors, section heads and managers) open **Checklists** in the handheld's browser, or on any phone or PC. They pick their store once, tap today's checklist and answer it: one tap an item, a figure where an item has a range, a photo where it asks for one. A *No*, or a figure outside its range, raises a **finding** at once, with an owner, a fix-by date and a to-do for the owner. The owner sets it *Resolved* when it is fixed. A supervisor opens **Certify checklists** and certifies the run; the page refuses, in words, while a required item has no answer. Each run carries a **score**: the share of its items in order (required items, and optional ones answered).

![The Pre-opening checklist on a phone, certified: each item in order or a finding, who answered, and the score](screenshots/02_run.png)

**Industries:** every industry

**When to use it:** a retailer with more than a few stores wants its daily checks done the same way everywhere, with proof (who, when, a photo), a sign-off, and every problem followed to its close.

## Start from it

```bash
ivn new acme_tasks --from s66
```

## What to change

What a partner usually changes:

- **The questions:** none in code. The three example templates are records the retailer edits (`records` in `manifest.json`).
- **The kinds of answer:** *Yes or no*, *Number* with a range, *Photo* and *Text*, graded in `tsk.py` (`grade`). A choice from a list, or a signature, is a partner's version.
- **The score:** `tsk.score` (items in order ÷ all items). A weighted score is a partner's version.
- **The finding:** what the finding and the to-do keep (`tsk.new_finding`, `tsk.todo_text`) and who gets it (`tsk.owner_of`).
- **The page:** `service/page.js` and `service/page.css`, drawn with the kit's design files.
- **The names:** the record types in `manifest.json`; `TSK_PREFIX` names them for the service.

More: the [recipe](../../recipes/store_tasks.md).

**The customer sets, in this order:**

1. The role **PP TSK Supervisor** for the people who certify and the store managers who fix findings (the install makes it with no user). Anyone who answers needs a Desk login, and nothing more: every Desk user may open *Checklists* (narrow it on the page's subscription under *Who may open the Desk page*). The site sends a user with a till login only to the till from any Desk address, so they cannot open it.
2. On each store's warehouse, **Checklist findings go to**: the store's manager. A question may name a different owner on the template (*Finding goes to*). With neither, the finding goes to whoever last saved the template (head office), and the page says who has it.
3. The three example templates (*Pre-opening*, *Close-down*, *Promotion readiness*): change the questions to yours, tick **Opens every day**, set *Opens at* and *Due by* (the site's time zone, the same for every store), and list the stores (blank: every warehouse marked a retail store). To run a template that does not open every day, make a run in Desk: the checklist, the store, the day.
4. On each handheld, open **Partner pages** (`/app/partner-page`) in the browser, tap **Checklists**, and add it to the home screen.

What the app's role may do, and no more:

- on the record types the app adds, read the templates, and read, write and create the runs and findings (`permissions` in `manifest.json`);
- from `role_rights`, read Warehouse (each store's findings owner and its retail-store mark) and System Settings (the site's time zone);
- make and close to-dos and attach photos, which every user may do on records they can write.

*PP TSK Supervisor* reads and writes the templates, runs and findings, and may pick a store (select on Warehouse). The app reads no customer and posts nothing.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s66_store_tasks/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s66_store_tasks/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- In Desk, open the *Pre-opening* template, tick *Opens every day*, list a store and set *Opens at* to a time that has passed.
- Within a quarter of an hour the run is open. Open *Partner pages*, then *Checklists*, pick the store, open *Pre-opening* and answer it: type 7 for the chiller.
- The finding is in *PP TSK Finding* (and *PP TSK Open findings*) and the store's owner has a to-do. Open *Certify checklists* as a supervisor: it says which required items have no answer.
- Set the finding to *Resolved*: its to-do closes on the next pass.

## How it knows who is answering

The site opens the page with a context that it signs with the page's secret, and puts the signed-in user in it (`page_send_user`). The service checks the signature before it reads anything. It then gives the page a separate session (four hours, signed with the same secret), so the session does not end during a walk round the store. The service writes every answer under that user's name. Only a session from *Certify checklists*, which the site opens only for the roles the page names, may certify. The page has no secret.

## When something is down, and offline

- An answer the service could not send stays on the phone, marked *Not sent yet*, and the person sends it with **Send again**.
- When two people answer the same checklist at once, both answers reach the run: when one write meets another, the service reads the run again and writes it again.
- The page needs a connection.
- The phone keeps unsent answers under the person who gave them: on a shared handheld, the next person never sends them as theirs.

## What it does not do

- It adds no screen to iVendNext Handheld (Handheld has no extension point): the page opens in the handheld's browser.
- Shelf gaps stay the engine's reorder level, which raises a Material Request.
- Answering an item again in order does not withdraw its finding: the owner resolves it.
- Removing the app does not touch the to-dos it made: resolve or cancel the open findings and let a pass run first, or a to-do still open stays in its owner's list (the site then refuses to edit it, as its record type is gone).

## Versions

### 0.1.2

- An item's finding reads in one line: who has it and who answered; a finding that the person answering owns reads *is with you* (found in a test on the demo site).

### 0.1.1

- The app's user assigns the owner's to-do, so a site on the customers' release accepts it and the pass can close it (found in a test on the demo site).

### 0.1.0

- First version in the kit: templates with four kinds of answer, the day's runs opened every quarter hour, the page in Desk and in the handheld's browser, photos, findings with a to-do for their owner, the overdue e-mail, certification refused while a required item is blank, and the score.
