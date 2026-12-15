# A partner wallet at the till

A **partner wallet** is a balance that you keep for the retailer's customers (cash back, store credit, points with a money value). The customer spends it at the till as a separate payment method. With a customer on the sale, the cashier taps the wallet's tile, sees the balance and the most this sale may use, enters an amount, and the sale is paid. Nothing of yours runs inside the retailer's iVendNext: your service answers the till's questions over HTTPS.

**Reference implementation:** `samples/s22_customer_loyalty/` (*Member cash*): the cash back of a loyalty program that a customer keeps outside iVendNext, spent at the till ([its README](../samples/s22_customer_loyalty/README.md)).

**When to use it.** Use it when the customer wants to pay for a sale with a balance that they already keep, or that you keep for them. If the retailer's loyalty or gift cards do the job, configure them instead (chapter 4). The *Wallet* tender needs iVendNext Payments Core 2.1.0 or later, and a live wallet connection in its Remote Connector. With no live connection, a balance request stops with *"This wallet isn't set up at this store. Choose another tender."* A suspended or abandoned connection answers that the tender is not able to take payments. On your sandbox, ask partner management to add the Remote Connector ([the payment connector recipe](payment_connector.md)).

## The till's four questions

Your service answers four questions, each about one payment the till names by its reference:

| The till asks | You answer |
|---|---|
| **What may this sale use?** (preview) | whether this customer may pay with the wallet, the balance, and the most this sale may take. Nothing moves. |
| **Take this much** (`authorise`) | approved with the amount taken, or declined with a reason. The same reference asked twice is one charge. |
| **Give it back** (`reverse`: the whole payment; `refund`: part or all of it, under the refund's reference) | approved with the amount given back. Never more than was paid. |
| **What happened to this reference?** (status) | the answer about exactly that payment or refund, or *never received*. Never the answer about another one. |

The till checks several things before it asks you: a customer on the sale, an amount within the most your preview allowed, and two wallets together never above what is due. A return pays the wallet's share back to the wallet first. The till never offers the wallet offline.

## Steps

Do all of this on your sandbox, on its screens, as the site's administrator. Ask partner management (partners@citixsys.com) to install the payments Remote Connector on your sandbox site: a new sandbox site carries iVendNext Payments Core but not the Remote Connector. Ask also to switch on its payments test mode. Without test mode, the sandbox refuses a sandbox certificate (step 3), and a *test* account cannot go live (step 7).

1. **Write your service.** Copy S22's `service/wallet.py` and its signed route in `service/app.py`, and point them at your balance. Key every money write on the reference, so a repeated call is one charge. Keep one customer's balance to one till at a time. S22 uses a file lock for each member, which works only while one host answers. Two hosts behind a load balancer need a lock they share, such as your database's.
2. **Sign your sandbox certificate** with [the sandbox certificate tool](../tools/sandbox_cert/README.md): your declaration (what your wallet does), your partner name and the connector's name, signed with the published sandbox key. The declaration's markets must include the two-letter country of each retailer company that will take it, or go-live refuses (the sandbox's site is a US company).
3. **Remote Connector → New.** Paste the certificate, your service's **bare address** (`https://<service>`: iVendNext adds `/paygw/1/<verb>` itself, so an address ending in `/paygw/1` doubles it and every call answers 404) and a signing secret you choose. Save. The form shows the **site id**.
4. **Give your service** the secret, the site id and a merchant reference you choose, and restart it.
5. **Payment Account**, then **Payment Connection**.
   - The Payment Account has the provider (your connector), environment *test*, the retailer's currency, the merchant reference, and a **liability ledger account** for the balance. Going live refuses an account without one.
   - The Payment Connection has rail *wallet*, and *Certification required* set to *not required* on a sandbox. If a test already ran, the approver ticks *Change acknowledged*.
6. **Test connection.** It must pass. For two minutes after your service starts, S22 answers *Inconclusive* on purpose, because a write from before the restart may still arrive. Wait and press it again.
7. **Go live.** The payments app makes the wallet's payment method and names any till that still lacks it; it does not add the method to a till. Put the payment method on each till's POS Profile; where that POS Profile links a payment template, the till offers only the template's methods, so add it there too.
8. **Allow the wallet in returns** on the till's payment methods, and at least one other method too: a refund pays the wallet's part back first and the rest another way.
9. **A contact number, if needed.** Ask for one only if your wallet asks the customer's phone. A declaration with `payer_required: true` tells the till that the customer approves on their phone. So the till refuses the wallet for a customer with no mobile number or email on record, and takes nothing. The reference implementation's walk saw exactly that. A wallet that asks nothing of the phone declares `false`, as S22 does. CitiXsys's payments team walked a wallet declaring `false` on our test site, with a customer who had a phone on record. Nobody has tried it with a customer who has no contact at all.

### When your service is down

The till says the wallet did not answer, and the cashier takes another payment (the product's wallet page says so; not yet walked). If you also run a **check before payment** that runs before every sale ([recipe](rule_guard.md)), its declared down answer decides the rest: *refuse* stops **every** sale at every till while your service is down, wallet or not. That is the retailer's choice to make, with you.

## Certification

On your sandbox, the **Run the conformance kit** button on the Payment Connection sends test payments to your connector. It gives you a report to download and send to CitiXsys. **CERTIFIED** means every scenario the kit drove passed; **REFUSED** names the one that failed. Today a production certificate needs a **CERTIFIED** report. ⚠ A connector like S22's answers the kit's test verbs (`induce`, `settle`) with 403, as a live connector does. It gets an **INCOMPLETE** report, which does not qualify. **Ask CitiXsys** whether a wallet that refuses the test verbs has another route, before you plan on a production certificate.

CitiXsys issues a production certificate from your report. You never sign one yourself.

## What is proven, and what is not

- **Walked on a sandbox till** (2026-10-12), with CitiXsys's private reference implementation that S22 is adapted from:
  - the preview, and the most the sale may use (there, the balance, below the 50 % cap);
  - an amount over it, refused by the till;
  - a sale paid with the wallet and cash;
  - a partial return that paid the wallet's part back first.
- **Not walked** with the reference implementation:
  - `reverse` from a till (the payments team walked it on our test site with their test wallet);
  - the conformance kit against a wallet;
  - the percentage cap itself;
  - the till's *did not answer* sheet (with the service down, that walk's check before payment refused the sale first).
- **S22's copy** has run only in its laptop tests.

## Technical notes

### The partner starter note

*A copy of CitiXsys Payments: the partner sandbox runbook, §4, written for this kit. Its one home is there; a defect here is a defect there: report it on the [feedback forms](../feedback/README.md).*

> **Building a payment connector: three things to get right before your first test**
>
> 1. **Name your connector in every call you make to us.** Send a `User-Agent` header such as `acme-pay-connector/1.2`. Some network edges refuse a request that carries a programming language's default signature, and your callback is then lost without an error. The payment is still found by our next status check, but more slowly.
> 2. **Your callbacks are signed exactly as our calls to you are.** Use the same secret and the same signature headers, and the callback address your sandbox shows on the connector's screen. A callback with a bad signature is refused with 401 and changes nothing. A callback about one of the test kit's payments is answered 422 *unknown reference*: expected, not an alarm.
> 3. **Reversing a payment twice must be safe.** We may send `reverse` for the same payment more than once, for example after a lost answer. Treat it as idempotent by (`site`, `reference`): the second request answers with the first result and moves no more money.
>
> **Then certify on your sandbox:** register the connector, press **Test connection**, then **Run the conformance kit**, and send us the downloaded report. We check its seal; you do not need us to run anything.
>
> **Technical notes**
>
> - **Your sandbox certificate.** `{"v": 1, "kid": "test-1", "payload": P, "signature": S}`, where `P` is `{"provider_key": "remote_<partner>_<connector>", "partner": "<partner>", "connector": "<connector>", "declaration": {…}, "issued": "YYYY-MM-DDTHH:MM:SSZ"}` (partner and connector: lowercase letters and digits, 2–24 characters), and `S` is the base64 Ed25519 signature over `json.dumps(P, sort_keys=True, separators=(",", ":"), ensure_ascii=True)` made with the sandbox key below. The declaration's fields are in the `paygw/1` contract.
> - **The sandbox signing key** (private half, base64): the value of `SANDBOX_PRIVATE_KEY` in [`tools/sandbox_cert/sign_sandbox_cert.py`](../tools/sandbox_cert/sign_sandbox_cert.py). It is public on purpose. It is accepted only on a CitiXsys sandbox, and every production site refuses it.
> - **A production certificate** is issued by CitiXsys from your sealed report. You never sign one yourself.

The kit names the key's place instead of printing it twice, so the two can never disagree; [the tool](../tools/sandbox_cert/README.md) signs with it.

### The wire

⚠ **The wallet page shows the till's side.** The kit's copy of the product's wallet page, [`contracts/pages/wallet.md`](../contracts/pages/wallet.md), describes the till's side, not the wire that your service answers:

- Its message tables leave out `site` and `verb`, which every call to your service carries (with `v`).
- They leave out `merchant`, which `preview`, `authorise` and `refund` carry. `reverse` does not carry it. `status` carries it only on the retailer's *Test connection*, where you should check it. Never refuse a `reverse` or a till's status question because `merchant` is missing.
- The customer arrives on `authorise` as `payer.party`.
- Every answer must name its `site`, or it is refused.

The gateway contract is in the kit: [`contracts/pages/paygw.md`](../contracts/pages/paygw.md), revision 1.0, whose §3a is the wallet profile (`wallet/1`). S22's `service/wallet.py` answers it, and so does the payments team's stand-in connector (`contracts/paygw/partner_stub.py`, profile `wallet`). Money is in the currency's minor units, with `currency_exponent` on every money call. Every call is signed (base64 HMAC-SHA256 of `<timestamp>.<raw body>`, the till key's scheme) and carries its verb inside the signed body, so a body signed for one verb is refused on another route. The opening comment of `service/wallet.py` gives S22's answers, and why each has its shape.

### What S22's tests check

Each is a laptop test with a canary that goes red when its rule is broken (`tests/canaries.py`):

- the cap;
- one charge for each reference;
- never more than the balance;
- a refund never more than the payment has left, in several parts, each answered separately;
- reversing twice is safe;
- status about the asked reference only, and *never received* only when it was not;
- a write that may still arrive is never *never received*;
- the lock;
- the route stays off until its secret is set, and its signature is checked;
- a sale paid with the wallet earns nothing unless the settings say so.
