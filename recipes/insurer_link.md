# Write your insurer's link

Large insurers want to be asked while the patient is at the counter: is this member covered today, and do you approve these medicines? *Third-party payer* asks that question for you. This page is for an iVendNext Partner, or the CitiXsys Consulting Team, who connects one insurer to it. You write a small web service that takes three calls from the app and talks to the insurer in the insurer's own format. The till, the split, the claims and the waiting are already done.

**Reference implementation:** [`samples/s43_third_party_payer/`](../samples/s43_third_party_payer/README.md), *Third-party payer* 0.9.0. [`standin/insurer_service.py`](../samples/s43_third_party_payer/standin/insurer_service.py) is a whole service to copy: two of its methods, `decide` and `close`, are yours to fill in, and `returned` where the insurer wants to hear of a return.

## What the cashier sees

The cashier presses **Payer**, as for any plan. What the insurer answers becomes what the till says:

| The insurer | The cashier reads |
|---|---|
| approves | the insurer's share as the payer's part of the payment, and the rest for the patient to pay |
| approves a part | the same, and under it each medicine it does not pay, with the insurer's reason |
| refuses | *⟨Insurer⟩ did not approve: ⟨reason⟩.* The patient can pay it all |
| is still deciding | *Waiting for ⟨insurer⟩ to decide. Hold the sale, or press Payer again in a few minutes.* |
| does not answer in time | the till's own words: the payer cannot be reached, so the customer can pay it all, or hold the sale |

No answer is never a guess: the insurer's share is booked only when it was approved. The approval number is kept with the sale, goes on its claim, and can be a column of the claims file.

## Before you write anything, ask the insurer

- **The address and sign-in of a test system,** and test members: one approved, one refused, one approved in part.
- **How fast it answers.** The till waits five seconds for everything, and your service has about two of them. If the insurer's answer takes longer, answer *waiting* and let the cashier ask again.
- **What names a medicine:** the GTIN, or a drug code of the insurer's own. The app sends the GTIN and the store's item code; keep a list of your own if the insurer wants another.
- **What it needs besides:** a prescription number, the prescriber's licence, a diagnosis, your pharmacy's own number. A diagnosis is not in the question: see *Limits*.
- **How an approval is canceled, and by when.** And whether changed lines are a change to the approval or a cancel and a new one.
- **Whether it wants to hear of a return,** or takes it from the claim.
- **How long an approval stands.** The app cancels one whose sale is not finished an hour after the till last asked.
- **Whether one patient can have two approvals at once.** A held sale whose lines change before it is paid is a new question, and its first approval is canceled about an hour later.
- **Which numbers it must be unique by,** and how long they may be. `sale` and `ask` together name one question for good.
- **Where the data may be kept.** Members and prescriptions are health data: run your service in the country the law names.

## The three calls

The app sends each call as a POST of JSON to your https address: `⟨address⟩/ask`, `/cancel` and `/return`. Each is signed as every call of the kit's (`X-iVendNext-Timestamp`, `X-iVendNext-Signature`) with the key on the insurer link; the stand-in's `signed` checks it. Every call carries `v` (1), `call`, `insurer` (the *Insurer code* on the link, when you serve several), `site` (the retailer's) and `sale`. Money is a whole number of the currency's smallest unit (`currency_exponent` digits).

### `ask`: does the insurer approve these lines?

```json
{"v": 1, "call": "ask", "insurer": "KM", "site": "chain.example", "sale": "KM-3f9a1c", "ask": 1,
 "date": "2026-12-31", "store": "Riverside Pharmacy", "plan": "Kingsmead Silver",
 "member": {"number": "KM-000123", "card_serial": null, "policy_number": "POL-9"},
 "prescription": {"reference": "RX-1", "prescriber": "Dr A", "prescriber_licence": "L-9"},
 "approval": null, "request": null, "currency": "KES", "currency_exponent": 2,
 "lines": [{"line": "L1", "item_code": "AMOX-500", "gtin": "06001234567895", "qty": 2, "uom": "Nos",
            "conversion_factor": 1, "amount_minor": 24000, "payer_share_minor": 19200}]}
```

| Key | What it is |
|---|---|
| `sale`, `ask` | the question's name. The same two are the same question. A higher `ask` for a sale is a new question, because the lines, the member or the prescription changed. A sale taken up from hold keeps its name |
| `approval` | the number you gave this sale before and that this question replaces; `null` when there is none |
| `request` | your own number from an answer *waiting* to this same question; else `null` |
| `prescription` | what the store's payer settings send; `null` when they send none |
| `lines` | only what the plan pays part of. What the patient pays in full is not sent |
| `qty` | how much of the line the plan covers, in `uom` (`conversion_factor` stock units each) |
| `amount_minor` | what the whole line costs, after discounts and with tax |
| `payer_share_minor` | what the plan's own rules make the insurer's share: what you claim. A plan with no co-pay asks for all of it |

Answer one of these, with HTTP status 200. Anything else, another status or a slow answer included, counts as no answer:

```json
{"state": "approved", "approval": "A-55120", "lines": [
   {"line": "L1", "share_minor": 19200},
   {"line": "L2", "share_minor": 0, "sentence": "it needs a letter from the doctor"}]}
{"state": "refused", "sentence": "the cover of this member has ended"}
{"state": "waiting", "request": "RQ-7781"}
```

- **`approved`** answers every line asked, once. `share_minor` is what the insurer pays, from 0 to the line's `amount_minor`: it can be more or less than you asked, and it is what the insurer is billed. Add `qty` when it approves fewer units, and a `sentence` when it pays less. `approval` has 1 to 40 characters, with no `;`, `<` or `>`.
- **`sentence`** is read out by a cashier. Use the insurer's reason in plain words, not its code, with at most 100 characters. The till puts the insurer's name before it: write *the cover of this member has ended*, with a small letter and no full stop.
- **A passing fault is not `refused`.** Answer with an error, and the till says that the payer cannot be reached.

### `cancel`: this approval is not used

The sale was canceled, or never finished. It carries `ask` and `approval` (`null` when your answer was lost on the way). Answer `{"state": "cancelled"}` once the insurer knows, also when there was nothing to cancel.

### `return`: goods of an approved sale came back

It carries `ask`, `approval`, `return` (the return's own number), `lines` (`line`, `qty` and `back_minor` of each), `back_minor` and `left_minor`, what is left of the insurer's share after every return so far. 0 means that all of it came back. Answer `{"state": "noted"}`.

`cancel` and `return` come from a pass that runs every 15 minutes, so nobody waits for them and you have ten seconds. If you do not answer, the next pass sends them again: a cancel for a month, a return for three days.

## The four promises

Your service keeps these, or an insurer ends up with two approvals for one sale:

1. **The same `sale` and `ask` never make a second approval.** Write the question down before you ask the insurer, and answer it as you did the first time. One you answered *waiting* may be decided since. A sale is one site's own: note `site` with it.
2. **A higher `ask` replaces the lower:** close the approval that you gave for it, or change that one if your insurer can. A changed approval may keep its number, and is then not closed.
3. **A `cancel` closes its `ask` and every lower one,** also one you never saw, and never a higher one. Answer an `ask` that it closed, or an older one that comes late, with `refused`, not with an error. Close whatever you opened with the insurer for that sale: also a request it is still deciding, and one whose answer you never got.
4. **A repeated `cancel` or `return` answers as the first did,** and counts once.

Work on one sale at a time, so that two calls for it never cross.

## Steps

1. Copy `standin/insurer_service.py`. Keep `sales` in a database, take out the two `/standin/` paths, and fill in `decide` and `close`.
2. Check it: this runs the four promises against your service, on the insurer's test system.

   ```bash
   INSURER_URL=https://your.server INSURER_KEY=… INSURER_MEMBER=… INSURER_GTIN=… INSURER_CURRENCY=… \
     python3 samples/s43_third_party_payer/tests/test_promises.py
   ```

   It asks for 8.00 of one item of 10.00, so give it a member and a GTIN that your test system approves. Set `INSURER_CODE` when you serve several insurers. It gives each answer three seconds.

3. In the store's Desk, an administrator adds an **Insurer link**: *Kind* Service, with your address and a key that you both keep. Then the plan names it in **Ask the insurer through**.
4. If the insurer needs the prescription, the administrator adds it to the payer service's settings ([the recipe](third_party_payer.md), step 2) and gives consent again.
5. Sell on it once for each answer: approved, in part, refused, waiting, and with your service switched off.

To try the store's side with no service at all, choose the *Kind* **Practice insurer**. It asks nobody: the member number's last two digits decide. 00 is refused, 01 is approved in part, 02 takes 20 seconds, 03 does not answer, and any other is approved.

## Limits

- **A diagnosis is not sent,** nor the patient's name or date of birth. If your insurer needs one, change `service/app.py` (`approve`) in a copy of the sample.
- **One insurer for a plan.** Two insurers on one sale are not supported.
- **A refusal can be asked again** with another press of **Payer**: it is a new question. A part approval is kept while the lines stay the same; to ask again, change a line.
- **A sale on hold for more than an hour** loses its approval and is asked again when the cashier takes it up. One that is still *waiting* keeps its place for a day.
- **Never offline,** as every payer sale is.
