# Build your first app

This page takes you from one of the kit's samples to your customer's App library in six steps. It is all you need to read. It builds the most common first app, an approval on a Purchase Order, and every sample that makes an app follows the same steps.

**Watch:** [Build your first app](https://youtu.be/ITKRZlylXqE), the six steps below on screen, from the sample to your customer's install.

**What is an app?** An app is a file, `manifest.json`, that says what to add to your customer's iVendNext: workflows, fields, roles, notifications, print formats and Desk screens. An app may do anything that your customer's administrator can do in iVendNext Desk, on the customer's existing record types too. You need a service (a program that you run outside iVendNext) only when the app has to run code. This app does not.

## Before you start

**You install nothing of iVendNext.** We host your sites in the cloud. You build on a site we host, and your app is a folder of files that you try there. There is no server, no container and no database to install.

- **A GitHub account.** You sign in with it. If you have no account, make a free one in two minutes with any e-mail address.
- **For the terminal:** git and Python 3.9 or newer. A Mac has both once you run `xcode-select --install`. On Windows, install them from [python.org](https://www.python.org/downloads/) (tick *py launcher*) and [git](https://git-scm.com/downloads). On Linux, install your system's `python3` and `git` packages. **Or none of that:** [My apps](https://developer.ivendnext.com/apps) does every step below in your browser. For step 3 it gives you the folder to download, and takes it back with **Upload a new version**.
- **One line gets the terminal ready.** It puts the kit in `~/.ivendnext/kit`, adds `ivn` to your PATH permanently, and runs `ivn doctor`. It asks nothing and needs no administrator rights. Run it again to update.

  macOS and Linux:

  ```bash
  curl -fsSL https://developer.ivendnext.com/install.sh | sh
  ```

  Windows (PowerShell):

  ```powershell
  irm https://developer.ivendnext.com/install.ps1 | iex
  ```

- **`ivn doctor`** says on one screen which Python and git it found and whether they are new enough, whether this computer is signed in and as whom, the sites you can try on, and the one command to run next. `ivn update` brings the kit and `ivn` up to date.
- **A site** to try your app on: an iVendNext site that we host for your company. That site is a sandbox. Your company gets one free, and every developer of your company sees it. [Request a sandbox](sandbox.md). It comes with no key to paste.

  The sandbox that your company's owner receives on the partner portal has Multi-category retail loaded within a few minutes. On a sandbox given to you on **My sites**, press **Demo data**, then **Load** on Multi-category retail. The sandbox then has a company, stores, tills and people ([Demo data for your sandbox](demo_data.md)). If nobody signs in to it for 60 days, it goes back to us, and **My sites** shows the date. The sandbox needs iVendNext POS 2.1.0.679 or later, and so does your customer's site. An earlier build refuses a workflow on the customer's existing record type, and `ivn try` says so. [Ask us](feedback.md#open-a-form) to move your sandbox to a later build.

  For a customer's work, use your customer's test site. Any other iVendNext site you administer works too. Add it on **My sites** (on My apps, or `ivn sites add <address>`) with an API key that you make there on your user. Your user needs the System Manager role. To make the key, open your *User* record, its *Settings* tab, *API Access*, *Generate Keys*; never make it on Administrator. Try then installs there in one press. Add your customer's live site for Publish, with the label *live*, in the same step (**Label** on *Add a site*, or `ivn sites add <address> --label "Acme live"`). Try never installs there. Label each site with the customer's name and *test* or *live*, and pick your default. To ask for another sandbox, press **Ask for another sandbox** on **My sites**.

**To set it up manually,** clone the kit and add `ivn` to your PATH permanently (zsh shown; for bash, write to `~/.bashrc`). Then open a new terminal window:

```bash
git clone https://github.com/ivendnext-developers/partner-kit.git ~/.ivendnext/kit
echo 'export PATH="$HOME/.ivendnext/kit/tools/ivn:$PATH"' >> ~/.zshrc
```

On Windows, add `%USERPROFILE%\.ivendnext\kit\tools\ivn` to your user `Path` (*Edit environment variables for your account*). `ivn` then runs `ivn.cmd`. To update a clone, run `ivn update` (it runs `git pull` there).

## The six steps

### 1. Sign in

On [My apps](https://developer.ivendnext.com/apps), press **Sign in with GitHub**. In a terminal:

```bash
ivn login
```

It opens your browser. The first time only, set up your company: press **Set up my company**, give its name as retailers will see it, take the first word we suggest for your apps (for example `acme`), tick the iVendNext Developer Terms and press **Continue**. Then press **Sign the command in**.

### 2. Make the app: blank, or from a sample

There are three ways to start, side by side:

| | On My apps | In a terminal |
|---|---|---|
| **Blank**, when no sample matches the need | **New app**, **Start blank**, **Make the app** | `ivn new acme_store_rules` |
| **From a sample**, the nearest to the need | **New app**, tick the sample, **Next**, **Make the app** | `ivn new acme_po_approval --from s11` |
| **From what you built in Desk** on a test site: fields, a workflow, a notification, a print format, a label, a till rule | **New app**, **From a site**, pick the site, **Read the site**, **Next**, **Make the app** | `ivn capture --site "Acme test" --new acme_po_rules` |

A blank app is a folder with four things: a `manifest.json` that has your app's name and no entries yet, its `app.json`, one test that runs the kit's checker, and a `README.md`. The README lists everything you can add (fields, notifications, workflows, print formats and the rest). For each one, it gives a line to copy that already uses your app's names, or the sample that brings it, and where to read more. It shows a field and a notification first. Copy what you need into `manifest.json`, then go on at step 4. Later, `ivn add s11` adds a sample into the app.

*From a site* reads what a person made in Desk on that site while signed in as themselves. Make a user for yourself with System Manager there; do not use Administrator, which belongs to the product. It reads fields, workflows, notifications, print formats, record types, roles, reports, label layouts, list marks, scan sources, register books, save rules, sale details, the till's field rules, Connections links and the rest. It writes nothing to the site, and a site with nothing made on it makes no app. Each field made in Desk (`custom_…`) and each role takes your app's prefix wherever it is named. The app leaves out what the checker refuses, such as a client script, and gives the reason. An app's page has **Capture from a site** too. Then try the app on another site: it behaves the same there. The rest of this page builds from a sample.

Start from the [sample](../../samples/) nearest your customer's need. Here it is [S11](../../samples/s11_approvals/README.md), the Purchase Order approval. In a terminal, from any folder:

```bash
ivn new acme_po_approval --from s11
cd apps/acme_po_approval
```

The name starts with your company's word, and everything in the sample that carried the sample's name now carries yours. In `manifest.json`, `app` is that name and `prefix` is the same words in capitals: `ACME PO APPROVAL`. To put several samples in one app, name them all: `--from s11 --from s22`.

You now have a folder with `manifest.json` (your app), `app.json` (its name, its version and its card in the App library), `tests/` and a `README.md` saying what is in it. `service/` is there for apps that run code. S11 runs none: leave it, and we host nothing for it.

### 3. Change it

If you made a blank app, its README has the lines to copy. Read on for what a workflow's fields mean. Open `manifest.json`. This is the part that matters in S11:

```json
"workflows": [{
  "name": "ACME PO APPROVAL Purchase Order Approval",
  "document_type": "Purchase Order",
  "send_email_alert": 1,
  "states": [
    {"state": "Draft",    "doc_status": 0, "allow_edit": "Purchase User"},
    {"state": "Approved", "doc_status": 1, "allow_edit": "Purchase Manager"}
  ],
  "transitions": [
    {"state": "Draft", "action": "Approve", "next_state": "Approved",
     "allowed": "Purchase Manager", "allow_self_approval": 0, "condition": "doc.base_grand_total > 50000"},
    {"state": "Draft", "action": "Submit", "next_state": "Approved",
     "allowed": "Purchase User", "allow_self_approval": 1, "condition": "doc.base_grand_total <= 50000"}
  ]
}]
```

- `document_type` is the record type the workflow runs on. A record type that the customer already has, such as Purchase Order, is fine.
- `doc_status` is what a state does to the document: 0 keeps it a draft, 1 submits it, 2 cancels it. So approving this order submits it.
- `allowed` is the role that may press the action. If the site does not have the role, the install makes it, empty, for the customer to give to staff.
- `condition` decides when the workflow offers the action: `base_grand_total` is the order's total in the company's currency.
- `"allow_self_approval": 0` means the person who raised the document cannot take the step, so the approver's *Approve* says it. `1` means they can, so the buyer's *Submit* says it. A step that says nothing is `0` on today's POS, and from its next update it takes Desk's setting, `1`. So write `0` on every step that must stay with two people. The site's Administrator can always take a step, so test with two other users.
- `send_email_alert` mails whoever may act next. There is no separate *send for approval* step. As soon as the buyer saves an order over the amount, the order waits for the approver.

Make your change: for example, your customer's amount in the `condition` of *Approve*, *Reject* and *Submit*. The sample's `README.md` lists what a partner usually changes, and links a recipe when you want to go further. It names the sample's records with the sample's prefix (`PP TGR Settings`). In your app, those records carry your prefix.

Other things you can add here, each one a list in the same file: `custom_fields`, `property_setters` (relabel, hide or require a field), `notifications`, `print_formats`, `naming_rules`, `list_settings`, `doctypes` (a new record type for your app). The manifest recipe has [a table of them all](../../recipes/manifest.md). A field on the customer's record type starts with your app's prefix and looks like this:

```json
"custom_fields": [{"dt": "Purchase Order", "fieldname": "acme_po_approval_budget_code", "fieldtype": "Data",
                   "label": "Budget code", "reqd": 1, "insert_after": "supplier"}]
```

And a mail to the person who raised the order, with its print, once it is submitted:

```json
"notifications": [{"name": "ACME PO APPROVAL Submitted", "document_type": "Purchase Order", "event": "Submit", "channel": "Email",
                   "subject": "Purchase Order {{ doc.name }} is submitted", "message": "{{ doc.supplier }}: {{ doc.grand_total }}",
                   "recipients": [{"receiver_by_document_field": "owner"}], "attach_print": 1}]
```

### 4. Check it

```bash
ivn check
```

It runs on your manifest the same checker that your customer's install runs. Then it runs the app's tests, and gives one line: `CHECK GREEN` and how many tests passed. If the checker refuses something, it says which entry and why.

### 5. Try it on a site

On My apps, **Try on** *your sandbox*: the button names the site. In a terminal:

```bash
ivn try
```

It names the site first, uploads your folder, shows what installing the app changes, installs it on your sandbox and tests any connection it has. The finished screen says **Installed on** the site, with **Open Desk** and **Open the till**.

**Change** picks another of your sites, and so does `ivn try --site`, which takes a label too, such as `ivn try --site "Acme test"`. **My sites** adds a site, labels it and makes it your default (`ivn sites use`). On a site you added with its key, Try installs in one press. On a site you added without a key, that site's administrator installs the app in **App library**, with the shelf key that Try shows. A site labeled *live* (or *prod* or *production*) is your customer's live site: Try does not install there, and Publish does. Trying is free. It asks you nothing: no key, no plan, no card.

Now use it. Your sandbox came with an administrator's login. If you have not loaded a demo pack yet, load **Multi-category retail** first ([Demo data for your sandbox](demo_data.md)): it brings the company, a supplier, a store manager and two cashiers. As the administrator, make a **Supplier** if there is none, and on each person's **User** record give *Purchase User* to the one who will be your buyer and *Purchase Manager* to your approver. Sign in as the buyer and raise a Purchase Order over the amount. Then sign in as the approver, open the order, and under **Actions** press **Approve**. The order reads *Approved*, and it is submitted. A sandbox sends no mail, so you will not see the mail.

When you change something, run `ivn try` again. Each try is a new version. Once a field is installed, an update cannot change its type or make it newly required. Add a new field instead; `ivn try` reminds you if you forget.

### 6. Publish it to your customer

On My apps, **Publish**, then **To a customer**. In a terminal:

```bash
ivn publish --to retailer.ivendnext.com
```

`--to` takes a label too: `ivn publish --to "Acme live"`. On My apps, Publish lists your sites labeled *live* for you to tick.

Publishing S11 is free. It puts the version on your customer's shelf and prints the message to send their administrator, with the key in it. Nothing changes on their site until they install it. If you added that site with its key on **My sites**, **Install now** (or `ivn publish --to "Acme live" --install`) shows what installing it changes and installs it there in one press. If your app has a service we host, this is where its plan starts: see below.

## The customer installs it

Your customer's administrator, in iVendNext Desk:

1. Opens **App library** and presses **Open your shelf** at the top of the page.
2. Pastes the key from your message and presses **Open your shelf** again.
3. Presses **Install** on your app, reads what it will change, ticks **I agree** and presses **Install**.

That is the whole install: one consent and one press. Everything the app adds is on from that moment, for every store: its workflow, its fields, its service if it has one, its Desk buttons, and its till key on every store's till. Only the choices that belong to the customer stay off until the customer makes them, and the install screen lists them:

- someone to have a save rule's role;
- a fiscal reader's keys;
- a payer's clearing account;
- a pricing module's limit;
- a register book's warehouses;
- a till theme for a POS Profile that has none.

Then they give their staff the roles, on each person's **User** record. In S11 those are the roles a purchasing team has already, so there may be nothing to do.

Once you publish your next version, it shows on the same card within ten minutes, with **Update**, and asks for no key. The administrator presses **Update** once. When the update asks for something new, they first read what changes and tick **I agree**. To go back a version, see [Publish your app](publish.md).

If you list your app free for every retailer, there is no shelf and no key: they press **Install** on its card in the App library. Your next version reaches them the same way.

## What a listed app costs

To list your app for every retailer, press **Publish**, then **To everyone** on My apps, or run `ivn publish --public`. It asks you once for what goes on the app's card: title, one line, what it does, pictures, industries, price and guide link. Your repository's README is enough for the guide. The first version waits for one approval from us. See [Publish your app](publish.md).

- **Trying:** free.
- **An app with no service of ours,** like S11: free. We run nothing for it.
- **An app with a service we host,** per month: Starter $49, Standard $129, Managed $399. We bill monthly by card, and you can cancel at any month end.
- **One that runs only when called,** once it is listed in the App library: free, for all its copies, sandbox included. The billing stops at its next renewal, and we refund nothing already paid. Until it is listed, it pays its plan.
- **An app on your server:** nothing to us. Run the folder at any public https address.

On its card an app is free or needs a key. `ivn key <site>` makes a key for any app of your company, free or paid. For a paid app, you make each customer's key with it. You decide with each customer what you charge them.

## What an app may not do

An app may not do four things. When your app does one, the checker tells you in its words:

- **Wrong figures.** An app may not book a wrong money, tax, stock or fiscal figure. So the checker refuses a default or a precision on an existing field of a record that posts, a workflow state that writes one of the customer's existing fields, and numbering rules on the sale's records. It also refuses a field you add to a customer's record type without your prefix, because iVendNext could read that field as one of its flags.
- **A stopped till.** An app may not stop the till saving a sale, the day's close or a new customer. So the checker refuses a workflow on the till's records (POS Invoice, the day's opening and closing, Customer, and what the till books). It also refuses a required, unique or limited field on them, and a notification or a webhook condition that runs inside their save.
- **Data sent elsewhere.** An app may not send the customer's data somewhere they did not see. A webhook or a service reaches only an https address that the consent shows. Notifications go to a role, or to the address in a field of the record, which the consent shows, never to an address written in the manifest. The checker refuses a print format that loads from outside or runs raw queries, and a report that runs SQL.
- **Acting as someone else.** An app may not let someone act as someone else, or run code in the customer's saves or browser. So the checker refuses server scripts, client scripts, web pages, script reports, HTML fields and JavaScript in a display condition.

iVendNext itself checks everything else when the install saves it, and says what is wrong in its words. The full list, with the reason for each refusal, is [What an app may not do](../../contracts/pages/what_an_app_may_not_do.md).

## Where next

- [Samples](../../samples/): working apps to start from.
- [What customers need](../../needs/README.md): a customer's need, and the sample or recipe that answers it.
- [The extension points](map.md): everything an app can plug into, at the till and in Desk.
- [Publish your app](publish.md): listing it, going back a version, a build server, handing the app over.

Stuck, or found something wrong on this page? [Tell us](feedback.md#open-a-form).
