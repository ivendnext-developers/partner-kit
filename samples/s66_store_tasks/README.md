# S66: Store checklists (`pp_tsk`)

This app runs a store's daily checklists on a phone, with a sign-off and findings. A supermarket chain's stores run the same checklists every day: pre-opening, section readiness, close-down, promotion readiness, the night hand-over. Staff on the shop floor open **Checklists** under **Apps** on iVendNext Handheld, signed in as themselves, with no Desk login: the page opens at the store they chose on the Handheld. Supervisors, section heads and managers who sign in to iVendNext Desk open the same **Checklists** in Desk, on any phone or PC, and pick their store once. They tap today's checklist and answer it: one tap an item, a figure where an item has a range, a photo where it asks for one. A *No*, or a figure outside its range, raises a **finding** at once, with an owner, a fix-by date and a to-do for the owner. The owner sets it *Resolved* when it is fixed. A supervisor opens **Certify checklists**, which names any required item still without an answer, and certifies the run itself in Desk with **Certify** (offered once every required item has an answer). Each run carries a **score**: the share of its items in order (required items, and optional ones answered).

![The Pre-opening checklist on a phone after the supervisor certified it: each item in order or not, who fixes each finding, and who answered](screenshots/02_run.png)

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

- **The steps:** both workflows are the retailer's to change ([how, and what your service must then do](../../recipes/store_tasks.md#when-the-retailer-changes-the-steps)).

More: the [recipe](../../recipes/store_tasks.md).

**Who needs a licence:** a Desk user for store colleagues; from release 27.1.0 their handheld works too, no seat of their own. A Limited user cannot open it. A Desk user for supervisors and managers.

**The customer sets, in this order:**

1. The role **Checklist supervisor** (`PP TSK Supervisor`) for the people who certify and the store managers who fix findings (the install makes it with no user). Anyone who answers needs a Handheld login or a Desk login, and nothing more: every Handheld user may open *Checklists* under *Apps*, and every Desk user in Desk. To keep a page from someone, name roles on its subscription under *Who may open the page*. Each handheld signed in uses one handheld licence.
2. On each store's warehouse, **Checklist findings go to**: the store's manager. A question may name a different owner on the template (*Finding goes to*). With neither, the finding goes to whoever last saved the template (head office), and the page says who has it. If the warehouse shows *Page warehouse not found*, the person lacks the role that may change warehouses on that site, often *Item Manager*: *System Manager* alone does not open one.
3. The three example templates (*Pre-opening*, *Close-down*, *Promotion readiness*): change the questions to yours, tick **Opens every day**, set *Opens at* and *Due by* (the site's time zone, the same for every store), and list the stores (blank: every warehouse marked a retail store). To run a template that does not open every day, make a run in Desk: the checklist, the store, the day.
4. Nothing on each handheld (iVendNext release 27.1.0 or later): once the app is installed, **Apps** on iVendNext Handheld's home lists **Checklists**, and a tap opens it at the store the person chose there. In Desk, **Answer this checklist** on a run opens the page at that run. A partner running the service for one retailer sets `IVN_HANDHELD_SECRET` too, handed back at install as `pp_tsk:sub:handheld`; without it the page on the Handheld asks the person to open it again.
5. Supervisors search Desk for **Checklist run**: the side menu beside it, headed *Store checklists*, lists the templates, runs, findings and reports.

What the app's role may do, and no more:

- on the record types the app adds, read the templates, and read, write and create the runs and findings (`permissions` in `manifest.json`);
- from `role_rights`, read Warehouse (each store's findings owner and its retail-store mark) and System Settings (the site's time zone);
- make and close to-dos and attach photos, which every user may do on records they can write;
- since 0.4.0, read a person's full name, so the page names who answered and who fixes a finding: the site gives every Desk user *Select* on User, with the full name as its search field. A site that refuses it gets no names, and the page says *the person who fixes it*, never an e-mail address.

*Checklist supervisor* reads and writes the templates, runs and findings, and may pick a store (select on Warehouse). The app reads no customer and posts nothing.

## Run it

```bash
ivn check
ivn try
```

On a site before release 27.1.0 (your sandbox runs 26.12.0 until then), delete the `handheld` subscription and its `/tsk/hh/` address from `manifest.json` first, or the install stops at *Choose where the page opens*.

The tests: `python3 -m unittest discover -s samples/s66_store_tasks/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s66_store_tasks/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- In Desk, open the *Pre-opening* template, tick *Opens every day*, list a store and set *Opens at* to a time that has passed.
- Within a quarter of an hour the run is open. On iVendNext Handheld, tap **Apps** on the home screen (the template must list the store chosen on the Handheld), or in Desk type *Checklists* in the search (on release 26.12.0 type *Partner page*, open it, then *Checklists*), and pick the store. Open *Pre-opening* and answer it: type 7 for the chiller.
- The finding is in *Checklist finding* (and *Open checklist findings*) and the store's owner has a to-do. Open *Certify checklists* as a supervisor: it says which required items have no answer, and names the run to open in Desk (**Checklist run**), where **Certify** is offered once every required item has an answer.
- Use **Actions**, **Resolve** on the finding (or close its to-do): the next pass closes the to-do (or resolves the finding).

## How it knows who is answering

The site opens the page with a context that it signs with the page's secret, and puts the signed-in user in it (`page_send_user`); on iVendNext Handheld the context also names the store the person chose there, and the page opens at it. The service checks the signature before it reads anything. It then gives the page a separate session (four hours, signed with the same secret), so the session does not end during a walk round the store. The service writes every answer under that user's name. Only a session from *Certify checklists*, which the site opens only for the roles the page names, may certify. The page has no secret.

## When something is down, and offline

- An answer the service could not send stays on the phone, marked *Not sent yet*, and the person sends it with **Send again**.
- When two people answer the same checklist at once, both answers reach the run: when one write meets another, the service reads the run again and writes it again.
- The page needs a connection.
- The phone keeps unsent answers under the person who gave them: on a shared handheld, the next person never sends them as theirs. A photo is kept while the page stays open.

## What it does not do

- It changes no iVendNext Handheld screen: *Checklists* is the app's own page, framed under **Apps**.
- Shelf gaps stay the engine's reorder level, which raises a Material Request.
- Answering an item again in order does not withdraw its finding: the owner resolves it. Out of order again once the finding is closed, the item makes a new one.
- Removing the app does not touch the to-dos it made: resolve or cancel the open findings and let a pass run first, or a to-do still open stays in its owner's list (the site then refuses to edit it, as its record type is gone).

## Versions

### 0.5.1
- **A photo never deletes an answer that waits.** An answer tapped with no signal is kept on the phone, *Not sent yet*. A photo of the same item, sent first once the signal was back, deleted it: a *No* made no finding, and nothing said so. A photo's reply, saved or refused, now touches only the photo.
- **A figure typed in its box stays there** when a photo of the same item is added, or **Done** tapped, before **Save**.
- **An answer corrected on a slow line is the one that counts.** The reply to the first tap, or **Send again**, could delete or overwrite the correction. What **Send again** could not save is said at the end.
- **Send again** on the list of checklists stays there; it opened the checklist. When all has gone, the list shows the new counts.
- **A photo that could not be sent is counted in *not sent yet*,** and **Send again** sends it. The picture is kept while the page stays open. If the page was closed meanwhile, the count is still there, and **Send again** names the checklist and the question to take the photo again for. A photo on its way is not counted until it fails; **Done** does not wait for it, and the list then says that it was not sent.
- **A night checklist is due the next morning.** *Due by* earlier than *Opens at* is the next day's time (`due_at` in `tsk.py`); until now it was the morning before the checklist opened. The page's list says the day. Checklists opened before the change keep the time they have.

The service alone: the manifest is unchanged. **In a copy of S66,** take `tsk.py` and `service/page.js` again.

### 0.5.0
The app is now called *Store checklists*, its role *Checklist supervisor*; its id, record types and addresses stay.
- **A closed finding says so.** The page went on saying *It is on the to-do list of …* after a finding was resolved or cancelled. It now says *Resolved by* or *Cancelled by*, with the person's name, and *Marked fixed* once its to-do is closed.
- **An item out of order again** opens its to-do again if the owner had closed it, or makes a new finding if the last one is closed. Before, nobody was told.
- **The retailer may add steps to both workflows.** With a step before *Resolved*, a to-do closed early made the site refuse the pass, and every later part of the pass stopped with it: no to-do of a resolved finding closed any more. With a step after *Certified*, each pass asked for a step that is not there, and a run moved on within the quarter of an hour was signed in the name of whoever moved it. Now a refused step leaves its record where it is and the pass goes on; no pass puts a record back; only a run still at *Certified* is signed, and one sent back is signed afresh; a finding sent back has its to-do opened again, if the app was the one that closed it. A checklist waiting at the retailer's own step takes no answers until it is sent back.
- **What the owner wrote under *What was done* stays** when they then close the to-do: the pass wrote *Closed from its to-do.* over it.
- In Desk, a run's *Answers* and a finding show who answered by name, with the login beside it (inside the row, on a run). The update fills the name in on older checklists too.

No new right, and the services, the feed, the button and both workflows are as they were, so an update keeps them and the retailer's steps. **In a copy of S66,** take `tsk.py`, `service/app.py`, `service/page.js` and `service/page.html` again.

### 0.4.0
The page, from the walk of *Checklists* on iVendNext Handheld by a store colleague with no Desk login:
- the checklist ends with **Done**: with every required question answered it goes back to the store's checklists and says the supervisor can see the answers; with one left it goes to that question;
- what a tap answers (*Take a photo, or pick one from your files*, *Type a number.*, not sent) is said on the question, and the page stays where it is;
- a person is named by their full name, never an e-mail address, and the finding's number is shown to the supervisor only;
- the page reopens at the first question with no answer;
- the words: *3 of 7 done* and *Required*, not *score* or *starred* (the supervisor still sees the score); *Saved.* on a note, *Photo kept.* on a photo, *In order.* only on a yes or a figure;
- a figure's box takes figures only, and a refused figure puts the kept answer back.

The manifest is unchanged but for its version, so an update keeps every page, the Desk action and the feed on.

### 0.3.0
*Checklists* is also placed on iVendNext Handheld (`page_placement` *Handheld page*, its own subscription `handheld`, the same page at its own address `/tsk/hh/`): from iVendNext release 27.1.0, a store colleague opens it under **Apps** on the Handheld, signed in as themselves, with no Desk login and without leaving the Handheld, and the page opens at the store chosen there. The Desk pages, the Desk action and the certification are unchanged. One retailer: set `IVN_HANDHELD_SECRET` (handed back at install as `pp_tsk:sub:handheld`); unset, the Handheld's page says to open it from iVendNext. **Before release 27.1.0** (26.12.0 included) the site does not know the Handheld placement, so the whole install stops at *Choose where the page opens*, the Desk pages included: for such a site, ship the manifest without the `handheld` subscription and its `/tsk/hh/` address, as the App library's *Store tasks and audits* 1.2.1 does.

### 0.2.0
Certifying is the run's own workflow step: **Certify** on the run in Desk, for *Checklist supervisor*, offered only once every required item has an answer (its condition reads the run's rows: the same rule as before). *Certify checklists* lists the runs, names the missing items, and names each run to open in Desk. A finding is resolved or cancelled with its own workflow's **Resolve** and **Cancel**; closing its to-do still resolves it at the next pass. The typed *Status* follows each step, so the Desk action, the reports and the overdue e-mail are unchanged. The next pass fills a certified run's *Certified by* and *Certified at* from the step. The services, the feed and the Desk action are unchanged, so an update keeps them on.

### 0.1.6

- From the cold walk of 14 Dec (`KITAPPSOWED3`), page only: a finding names where to follow it (*your To Do list (search To Do in iVendNext)*: the page sits in Desk's frame, which may not open the window, so the words name the place); *Answered by* sits on its own line; *Back* from a run its door opened lands on that run's store list, with the page's own heading and banner. The manifest is unchanged.

### 0.1.5

- From the cold re-walks of 14 Dec, page only: the run's line says *The checklist is done* once every starred item is answered (else how many starred are left); a finding says whose to-do list it is on and what happens next, never *is with you*; *Take photo* says to take a photo or pick one from the files, since a browser says nothing when no camera opens; a checklist with no starred items reads done once every item is answered. The manifest's services are unchanged.

### 0.1.4

- From the cold re-walks of 14 Dec: The run's *Answers* box says to press **Answer this checklist** (on a phone, in the ⋯ menu at the top). It said *Answered on the Checklists page*, and the store manager looked for answers there. Manifest only.

### 0.1.3

From the supermarket walk of 10 Dec (a store manager on her phone):
- **Answer this checklist** on a run's form opens the Checklists page at that run. The run's form has no questions to answer in Desk, and the page was reachable only by a typed address. The button has a service of its own (`door`): it reads nothing and answers with the page's address, which the site frames with the user's context. A one-retailer server sets `IVN_DOOR_SECRET`.
- The run list shows each run's checklist and store (*Pre-opening · Thika Road Hypermarket*), a phone's only column: it showed the run's number. The pass titles a new run, and every run of today made in Desk.
- *1 answer is not sent yet* shows only once a send has failed: it flashed on every save and cleared itself.
- An answer you gave reads *Answered by you*, and the page's dates read *10 Dec 2026* (they read the login and *2026-12-10*).

### 0.1.2

- An item's finding reads in one line: who has it and who answered; a finding says whose to-do list it is on and what happens next: on the answerer's own, *fix it, then set the finding to Resolved* (from the cold re-walks of 14 Dec).

### 0.1.1

- The app's user assigns the owner's to-do, so a site on the customers' release accepts it and the pass can close it (found in a test on the demo site).

### 0.1.0

- First version in the kit: templates with four kinds of answer, the day's runs opened every quarter hour, the page in Desk and in the handheld's browser, photos, findings with a to-do for their owner, the overdue e-mail, certification refused while a required item is blank, and the score.
