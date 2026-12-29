# S69: Consent (`pp_cns`)

This app keeps each customer's consent to be contacted, by purpose and channel, in iVendNext Desk. A consent records Given or Withdrawn and the date of each, where it came from (in store, the app, the website, a call, a paper form, an import), and what the customer saw and did. The evidence is attached and kept private. Changing a consent keeps its earlier values in its history. Each sender asks before it sends, by **reading** these records, once its owner switches it to do so. A customer with no record, or with a Withdrawn one, may not be contacted; a purpose that the retailer marks as needing no consent may always be. The app calls nothing outside: no service, no outside address, and it adds no field to the retailer's records.

![A consent recorded from the customer's form: the purpose and channel, given today in store, the signed form attached privately](screenshots/01_consent.png)

**Industries:** every industry

**When to use it:** a retailer sends offers, feedback requests or loyalty messages by SMS, WhatsApp or e-mail, or shares customers' details with partners, and must show each customer's consent by purpose under a data-protection law.

## Start from it

```bash
ivn new acme_consent --from s69
```

## What it installs

- **`PP CNS Consent`**: customer (with the customer's name, read only), purpose, channel (Email, SMS, WhatsApp, Phone call, Post, App notification, Data sharing), status (Given or Withdrawn; it starts empty, so nobody is a yes by oversight), given on, withdrawn on, source, evidence (an attachment, private) and what the customer saw and did. Each consent is named like `CNS-0000001`, never after the customer, and keeps its history.
- **`PP CNS Purpose`**: its name, *Needs no consent*, and what the customer is told. Four to start: *Offers and news*, *Feedback requests*, *Sharing with partners*, and *Service messages* (needs no consent).
- **Three save rules**, on from the install: one consent per customer, purpose and channel (*Open it and change its status instead*); a given consent has its date (*Fill in Given on, the date the customer gave this consent.*); a withdrawn consent has its date.
- **The report** *Consent given*, the customer's consents under the customer (*Consent*), and Data Import on consents.
- **The role `PP CNS Reader`** (*Consent reader*): reads consents and purposes, never writes, for a system that sends on the retailer's behalf.
- **`PP CNS Data Request`** (*Data request*, 0.2.0): a customer's request to see, correct or erase their data, or to stop all messages, with the date it arrived and the date to answer by. A Sales Manager moves it through the workflow *Received* → *Identity checked* → *Answered*, or *Refused*, and each step asks for what it needs: how the identity was checked, what was done, or why it was refused. The report *Open data requests* lists the open ones by the date to answer by, and the requests show under the customer. A request keeps the customer's ID only (as the kept sales do), never a copy of the name, and what was sent is attached as private. *Consent reader* never reads requests.
- **Rights:** Sales User records and changes consents and never deletes; Sales Manager also deletes and exports; a System Manager runs the one-time Data Import.

Withdrawn later, the consent's **Activity** keeps what it was:

![The consent withdrawn, with its history: Status from Given to Withdrawn, and the date](screenshots/02_history.png)

A data request, as the App library's copy shows it on release 26.12.0: store staff record it from the customer's form (its **Connections** tab, **+** beside *Data request* under *Consent*), and a Sales Manager moves it under **Actions**, each step refused until its note is written, with what to do next (*Write how the identity was checked, then save. If you pressed Check identity, choose it again under Actions.*). A customer already erased can still ask: the request is added from their own form, found by its ID (on their kept sales), keeps their ID only, and is answered with the erasure's date.

![A new data request: the customer, the request, how it arrived, the date received and the date to answer by](screenshots/03_data_request.png)

![An answered request to see the data: how the identity was checked, what was done, Closed ticked](screenshots/04_answered.png)

![Open data requests: the open requests, the soonest date to answer by first](screenshots/05_open_requests.png)

## Ask before you send

`ask.py` is the sender's whole check, standard library only: copy it unchanged.

```python
import ask
ok, why = ask.may_we_contact("https://retailer.example", f"{key}:{secret}", "CUST-0042", "Offers and news", "SMS")
# (True, "given") · (False, "withdrawn") · (False, "no record") · (True, "needs no consent") · (False, "no such purpose")
everyone, customers = ask.audience("https://retailer.example", f"{key}:{secret}", "Offers and news", "SMS")
```

It reads the purpose, then the customer's consent for that purpose and channel, newest first; a campaign's audience lets each customer's newest consent decide too. A read the site refuses raises `ReadFailed`: no answer, so the sender does not send. A purpose the site does not list stops a campaign (`LookupError`). On the command line it exits 0 only on yes. The key belongs to the sending system's user, which has `PP CNS Reader`. On a site that installed the App library's copy, set `CNS_PREFIX="IVENDNEXT CNS"`.

## What to change

What a partner usually changes:

- **The channels:** the `channel` options in `doctypes` (Customize Form does not change a record type that an installed app adds, and the app's next update puts its list back).
- **The sources:** the `source` options.
- **The starting purposes:** `records` (the retailer keeps them or adds more after the install; a purpose's name cannot change once saved, because senders ask by it).
- **The rules:** `save_rules` (for example a rule that asks for evidence on every given consent).
- **The prefix:** `CNS_PREFIX` in the environment of `ask.py`, after `ivn rename`.

More: the [recipe](../../recipes/consent.md).

**Who needs a licence:** a Desk user for each person who uses it. Customers: none.

**The customer sets:**

- the retailer's purposes, and what each tells the customer;
- who has Sales User, Sales Manager and *Consent reader*;
- the consents the retailer has today: a System Manager imports them with Data Import, once, before any sender asks, then deletes the Data Import.

## Adapt it for a retailer

A partner's version usually adds a sender (an SMS gateway or a campaign tool that calls `ask.audience` before each campaign), a customer-facing page in the chain's app that writes the customer's choices over the record API, or more channels and purposes. The prefix travels in the manifest (`ivn rename`) and in `CNS_PREFIX` for `ask.py`; the consents move with `tools/deploy/copy_records.py`.

## Run it

```bash
ivn check
ivn try
python3 -m unittest discover -s tests -p 'test_*.py'
python3 tests/canaries.py
```

## Versions

### 0.5.0
**An imported row with an empty Status is refused, never kept as a yes.** *Status* started as *Given*, and Data Import fills an empty cell with a field's default: a customer who never answered became a yes, dated the day of the import. *Status* now starts empty, on a new form too, and a save without it is refused (*Value missing for Consent: Status*); an API write must send it. Consents already made are not touched: the recipe says how to find those of an import. In a copy, write `"default": ""` on the field, as the manifest does, and an empty first line in its options: an update keeps a default that the new version only leaves out.

### 0.4.0
Words only: the app's description names its records and its role as a person reads them, no longer by their code names, and Desk's side menu heads the app's lists *Consent*. An update changes no field, rule or step.

### 0.3.0
Words only. Each of the five save rules that ask for a field now says what to fill in and, for a request, which step to choose again under **Actions**, never a bare *… is required.* An update writes the words on a site that has 0.2.0, each rule kept on or off as the retailer set it; no field changes, nothing is asked again. The recipe says how to answer a customer already erased who asks again.

### 0.2.0
The data requests register: *Data request*, its workflow (*Received*, *Identity checked*, *Answered*, *Refused*), three save rules, the report *Open data requests* and the requests under the customer. An update keeps every consent, purpose and rule as it was. For an erasure, the recipe's steps end with the till's own *Erase personal data* on the customer (version 16 sites), which keeps the sales.

### 0.1.0
First version: the consent and its purposes, three save rules, the report, the customer's consents, Data Import, the reader role, and `ask.py`.
