# S69 — Consent (`pp_cns`)

A customer's consent to be contacted, by purpose and channel, kept in iVendNext Desk: Given or Withdrawn, the date of each, where it came from (in store, the app, the website, a call, a paper form, an import), what the customer saw and did, and the evidence attached and kept private. Changing a consent keeps its earlier values in its history. Each sender asks before it sends by **reading** these records, once its owner switches it to: a customer with no record, or a Withdrawn one, may not be contacted; a purpose the retailer marks as needing no consent may always be. The app calls nothing outside: no service, no outside address, and it adds no field to the retailer's records.

![A consent recorded from the customer's form: the purpose and channel, given today in store, the signed form attached privately](screenshots/01_consent.png)

**Industries:** every industry

**When to use it:** a retailer sends offers, feedback requests or loyalty messages by SMS, WhatsApp or e-mail, or shares customers' details with partners, and must show each customer's consent by purpose under a data-protection law.

## Start from it

```bash
ivn new acme_consent --from s69
```

## What it installs

- **`PP CNS Consent`**: customer (with the customer's name, read only), purpose, channel (Email, SMS, WhatsApp, Phone call, Post, App notification, Data sharing), status (Given or Withdrawn), given on, withdrawn on, source, evidence (an attachment, private) and what the customer saw and did. Named `CNS-0000001`, never after the customer. History kept.
- **`PP CNS Purpose`**: its name, *Needs no consent*, and what the customer is told. Four to start: *Offers and news*, *Feedback requests*, *Sharing with partners*, and *Service messages* (needs no consent).
- **Three save rules**, on from the install: one consent per customer, purpose and channel (*Open it and change its status instead*); a given consent has its date; a withdrawn consent has its date.
- **The report** *Consent given*, the customer's consents under the customer (*Consent*), and Data Import on consents.
- **The role `PP CNS Reader`** (*Consent reader*): reads consents and purposes, never writes, for a system that sends on the retailer's behalf.
- **Rights:** Sales User records and changes consents and never deletes; Sales Manager also deletes and exports; a System Manager runs the one-time Data Import.

Withdrawn later, the consent's **Activity** keeps what it was:

![The consent withdrawn, with its history: Status from Given to Withdrawn, and the date](screenshots/02_history.png)

## Ask before you send

`ask.py` is the sender's whole check, standard library only: copy it as it is.

```python
import ask
ok, why = ask.may_we_contact("https://retailer.example", f"{key}:{secret}", "CUST-0042", "Offers and news", "SMS")
# (True, "given") · (False, "withdrawn") · (False, "no record") · (True, "needs no consent") · (False, "no such purpose")
everyone, customers = ask.audience("https://retailer.example", f"{key}:{secret}", "Offers and news", "SMS")
```

It reads the purpose, then the customer's consent for that purpose and channel, newest first; a campaign's audience lets each customer's newest consent decide too. A read the site refuses raises `ReadFailed`: no answer, so the sender does not send. A purpose the site does not list stops a campaign (`LookupError`). On the command line it exits 0 only on yes. The key is the sending system's own user, holding `PP CNS Reader`. On a site that installed the App library's copy, set `CNS_PREFIX="IVENDNEXT CNS"`.

## What to change

What a partner usually changes:

- **The channels:** the `channel` options in `doctypes` (an installed app's own record type is not changed in Customize Form, and its next update puts its own list back).
- **The sources:** the `source` options.
- **The starting purposes:** `records` (the retailer keeps or adds its own after the install; a purpose's name is fixed once saved, as senders ask by it).
- **The rules:** `save_rules` (for example a rule that asks for evidence on every given consent).
- **The prefix:** `CNS_PREFIX` in the environment of `ask.py`, after `ivn rename`.

More: the [recipe](../../recipes/consent.md).

**The customer sets:** its purposes and what each tells the customer, who holds Sales User, Sales Manager and *Consent reader*, and the consents it holds today (Data Import by a System Manager, once, before any sender asks; then the Data Import deleted).

## Make it your own

A partner's version usually adds a sender of its own (an SMS gateway or a campaign tool that calls `ask.audience` before each campaign), a customer-facing page in the chain's app that writes the customer's own choices over the record API, or more channels and purposes. The prefix travels in the manifest (`ivn rename`) and in `CNS_PREFIX` for `ask.py`; the consents move with `tools/deploy/copy_records.py`.

## Run it

```bash
ivn check
ivn try
python3 -m unittest discover -s tests -p 'test_*.py'
python3 tests/canaries.py
```

## Versions

### 0.1.0
First version: the consent and its purposes, three save rules, the report, the customer's consents, Data Import, the reader role, and `ask.py`.
