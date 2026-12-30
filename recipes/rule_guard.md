# A rule checked before payment

![A members-only sale refused at Pay, a member's larger sale asking for ID, then paid](../samples/s18_rule_guard/screenshots/s18_flow.gif)

A check before payment is the last decision on a sale before the till takes money. When the cashier presses **Checkout**, the iVendNext POS server prices the sale itself and asks your HTTPS service what to do. Your service can allow the sale, refuse it in your words, or ask the cashier a yes/no question. Examples: *members-only items*, *a prescription number for pharmacy items*, *ID above a sale amount*. This recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, building one.

**Reference implementation:** `samples/s18_rule_guard/` (*Members-only items*). It refuses a sale that has a members-only item for a customer who is not a member. It asks the cashier for ID above the retailer's limit.

**When to use it.** Use it for a rule that must apply **when the sale is booked**, whatever the till did. The till's screens show your sentence, so **you ship no screen**. For a rule about the moment an item is scanned (a beep, a yes/no before the line goes on), use a capture on scan instead (`recipes/capture.md`). A capture shapes the cashier's flow. A check before payment is enforced by the server at every door that moves money.

**The four rules, here.** Your answer **never moves money**: no price, no line, no payment. It changes nothing in the retailer's iVendNext. It is **safe to ask twice**: the same sale gets the same answer. It never decides after the till takes money: once a card is charged, nothing is refused.

**Who needs a licence** for *Members-only items*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for the managers who set it up. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Declare it in your manifest** (`recipes/manifest.md`, `guide/07_manifests.md`):

   ```json
   "extension_subscriptions": [{"key": "guard", "point": "check", "label": "Member rule guard",
                                "endpoint_url": "https://your.server/rgd/check", "timeout_seconds": 3}]
   ```

   - `label` is what the cashier reads when your service is down (*"Member rule guard did not answer. …"*).
   - `down_answer`: what the till does when your service is down, slow, or sends an answer the till cannot use. One of:
     - `allow_and_flag` (the default): the sale goes on, and iVendNext flags it on the *Sales to review* report;
     - `refuse`: no sale until you answer;
     - `ask`: the cashier decides.

     A customer whose rule must apply even in an outage chooses `refuse` on the record.
   - `timeout_seconds`: 3 unless you raise it, 10 at most. Ten seconds is the most one pass of a POS Profile's checks makes a cashier wait.
   - The service is on from the moment of install, for every POS Profile. A manager's approval (`may_approve`) is the retailer's choice, never the manifest's. The signing secret is handed back **once**, at install.

2. **What the retailer does after install.** Nothing is needed: the consent the administrator gave at install lists every field that is sent. A retailer who wants the check on some tills only opens your service (*Retail Extension Subscription*) and chooses the POS Profiles it answers.

3. **Check every call's signature.** Your service checks that every call comes from the retailer's site. One POST per Pay, body `{"point": "check/1", "context": {…}}`, with `X-iVendNext-Timestamp` and `X-iVendNext-Signature` = base64 HMAC-SHA256 of `<timestamp>.<raw body>` with the secret. Check it over the raw bytes before you decide anything, and refuse a timestamp more than five minutes from yours (`samples/s18_rule_guard/rule.py`, `verify`).

4. **Decide from what you are sent.** The context is the sale as the **server** priced it:
   - each line's item code, item group, quantity in thousandths, and money in whole minor units (`currency_exponent` says how many digits);
   - the sale's totals;
   - the customer and their customer group;
   - the coupon codes;
   - the sale details the cashier captured;
   - the tenders offered.

   From release 27.1.0 more facts come with a sale that has them:
   - `exchange_of`, on an exchange: what the customer gives back for these goods. It has the original sale's `invoice`, `channel` and `paid_by`, and the `lines` coming back, with quantities and amounts below zero. The till asks about the new goods first and about the return a moment later, so without it a fair swap by a customer at a limit looks like one item too many. It is there only while that return is still to be booked.
   - `changes_order`, when an order is changed: the name of the order (its POS Invoice) that this one replaces. That order still stands when you are asked.
   - `promotions`, each promotion on the sale: its record's name and the line it is on (0: the whole sale). A promotion on two lines comes twice.
   - `coupons`, each coupon that took something off: its record's name, as in `coupon_codes`, and its own serial number, empty where it has none.

   From the same release each line carries `list_minor`, the item's own list price for one unit, on a sale, on a return and on `exchange_of`'s lines. Compare it with `rate_minor` to know whether a line was sold for less than its list: a price that the cashier typed has `discount_minor` 0. An item with no list price reads the price it is sold at, and a pricing rule's free article reads 0 ([the check page](../contracts/pages/partner_check.md)).

   The cashier's sign-in name, `operator`, goes the other way: from that release an app installed new is sent it empty, unless its manifest says `"send_cashier": 1` on the check.

   A site on release 26.12.0 sends none of these, `list_minor` included, so do not depend on them. **Ignore a key that you do not know:** a service that holds the call to a strict copy of an older contract rejects every sale and every return from release 27.1.0 on (each line has `list_minor`), and the till goes by your down answer.

   **A limit for each customer.** Judge what your records say the customer holds, plus the lines of `exchange_of`, plus this sale's lines: a customer who holds 4 bottles of an allowance of 4 and swaps one is at 4 − 1 + 1 = 4. Take a line off only when your count still holds the sale that `exchange_of.invoice` names: a bottle from an earlier trip makes no room on this one. For goods handed over later, that invoice is the hand-over (mode `Delivery`): if you count the order, match the hand-over's `custom_deliver_against`. Leave out the order that `changes_order` names, or you count it twice. S36's `dutyfree.py` does both ([its recipe](duty_free_allowance.md)).

   The call never carries the till's figures, and never a card. It also names the POS day and its terminal (`pos_opening`, `pos_terminal`), so one rule can apply to one terminal without a POS Profile for each terminal.

   ```python
   if not member and any(line["item_code"] in members_only for line in ctx["lines"]):
       return {"verdict": "refuse", "reason": "WINE-RESERVE is for members only. Add the member's customer to the sale first."}
   if ctx["totals"]["grand_minor"] >= round(limit * 10 ** ctx["currency_exponent"]):
       return {"verdict": "ask", "question": "This sale is 5,000.00 AED or more. Has the customer shown ID?"}
   return {"verdict": "allow"}
   ```

   Every sentence is plain text of 1 to 140 characters: no `<` or `>`, no control characters. One bad key or value refuses your **whole** answer, and your down answer applies.

   **Where to keep the retailer's rule.** The call carries the sale, not your rule. So a service that answers many retailers keeps each retailer's rule **in that retailer's iVendNext**. S18's manifest adds a record type, `PP RGD Rule`, with one rule in each record: a members-only item, a members-only item group, a member customer group, or the amount at or above which the cashier asks for ID. It also adds a feed that names a separate user for the app, made by the install.

   The site connects the service after the install or an update. (The retailer presses *Connect again* only if the site could not reach the app, or a key was lost or changed.) The service then has that user's key (`user:<email>`). Only after the call's signature **checks out**, it reads the switched-on records with one call (`GET /api/resource/PP RGD Rule`, every switched-on record, no page limit). It keeps them a minute, so a changed rule applies within a minute (`service/app.py`, `rules_for`; `rule.py`, `rules_of`).

   If your service cannot read the site, treat that as your service being down: answer 503, and the retailer's down answer applies. Do the same when the site has not yet handed over the app's key, or refuses it: answer 403, never a `refuse` of your own. A `refuse` is a real answer, so the retailer who chose to let sales go on when your service is down would sell nothing. What you can answer without a read stays your answer (a sale with no coupon goes on; one with no boarding pass is refused). Give the test call (`X-iVendNext-Test: 1`) the same 403, after reading what a sale would make you read, so a key it refuses, or a right taken away, shows too (the app template's `testcall.answer` takes those reads; `readable` in `samples/s46_payment_method_rules/service/app.py` is the shortest; the contract's *do no work* means that a test call books and writes nothing, and a read is fine): **Test connection** on the check's record then no longer passes, and for an app that CitiXsys hosts it tells the administrator to press **Connect again**. On your own server, correct the site's key in your settings. On release 26.12.0 the till cannot say it: under `refuse` the cashier reads only that the check did not answer, so say in your app's set-up words where to look. From release 27.1.0 a 401 or a 403 of yours reads, under `refuse`, *⟨your label⟩ is not connected. Ask your administrator to connect it again.*, and under `ask` the same with *Continue anyway?*

   ⚠ **A right that was taken away does not always bring an error.** For most record types the site answers 403. For Item, Item Group, Company, User, UOM and Currency, which any signed-in user may pick in a field, it answers 200: the rows come back with the name and a few words (an item's name, group and description) and **without every other field you asked for**. `row.get("your_field")` then reads as *not set*: no age limit, no recipe, no share of its own. An empty field is there, as `null`. So ask it once, where your service makes its list reads, and take a missing field for a refused right, a 403 like the others:

   ```python
   if gone := asked.left_out(rows, fields):          # tools/app_template/service/asked.py
       raise KeyRefused(f"GET {doctype} -> no {gone[0]}: the app's role may not read it")
   ```

   In the test call, read any one item with a field that you need: a read for a record that is not there comes back empty, right or no right. A 403 on a record type is a refused right: do not carry on as if the site had no such records. If your check answers from what a schedule kept (S91), note beside it that the site refused the last pass, and answer 403 until one goes through.

   If your check makes several reads one after another, keep the connection open between them (`keepopen.py` in the app template; `samples/s39_pharmacy_counter`). A new connection costs two or three round trips before its first read, and from another continent six of them are most of the till's wait.

   For a return, the members-only rule judges only the items it sells (lines with a positive `qty_milli`: an exchange rung without its sale), with no ID question. It never judges what the return takes back, and a return that sells nothing reads nothing.

5. **What the cashier sees, and what books.**

   | Your answer | The till | The booking |
   |---|---|---|
   | `allow` | the payment sheet opens | books as always |
   | `refuse` + `reason` | *"This sale can't be paid"* and your sentence; back to the sale | **nothing is paid**: the door before any money (the card push; a gift card, store credit or cash at the booking) refuses a sale without an allowing answer for exactly this sale, with *"The sale changed after the check. Go back to the basket and tap Checkout again."* |
   | `ask` + `question` | Yes / No; *No* goes back to the sale | paid only after the cashier's Yes |
   | `allow` + `exclude_tenders` + `reason` | those tenders drawn dimmed, *"Not for this sale: …"* | refused for an excluded tender |

   If the sale changes after your answer (a line added, a price changed), the till refuses it before any money moves. The cashier goes back to the basket and taps **Checkout** again, and the till asks you again. At a split payment, a refund or an exchange the words are *Press Pay again.*, and at an order or a layaway plan *The check no longer fits this order. Try again.* ([every case](../contracts/pages/partner_check.md)). Once a card is charged, nothing is refused: the sale books, and iVendNext flags it.

   On the till: the refusal ![the sale cannot be paid](../samples/s18_rule_guard/screenshots/02_this_sale_cant_be_paid.png), the question ![asks for ID](../samples/s18_rule_guard/screenshots/04_asks_for_id.png), and the sale paid after *Yes* ![paid and booked](../samples/s18_rule_guard/screenshots/06_paid_and_booked.png). On the phone: the refusal ![phone: cannot be paid](../samples/s18_rule_guard/screenshots/07_phone_this_sale_cant_be_paid.png) and the question ![phone: asks for ID](../samples/s18_rule_guard/screenshots/08_phone_asks_for_id.png).

6. **When your service is down or slow.** The till waits your timeout, then applies your declared down answer. With `refuse` the cashier reads *"⟨label⟩ did not answer. This sale can't be paid until it does. Try again, or get a manager."*; with `allow_and_flag` the sale books, and iVendNext flags the round on the *Extension Log*. Offline, the till applies the down answer from its start-of-day snapshot. iVendNext flags the sale when it syncs, and never refuses it.

   **A sale or a refund sent to another till.** The till that rings the sale up asks you when it takes the payment, like any sale, if your check covers that till's POS Profile. The till that sends the sale asks you too where your check is on, because it sends the sale from its payment screen. So one sale can reach you twice. A refund sent to a till never reaches you there: that till does not pay it out while your check is on. The cashier voids it and refunds the sale from Returns, where you are asked.

7. **Test it.** Unit-test your rule and your service on your laptop with calls signed the way iVendNext signs them (`samples/s18_rule_guard/tests/`), and check every answer against the contract. Then press Checkout on a sandbox. The money kit (`tools/moneykit/`) rings every test sale through your check: an allowed sale must book exactly as without it, and a refused one must book nothing.

## When more than one app checks the sale

A store may have several apps that check one Pay. From release 27.1.0 (build 2.1.0.798) the till asks every check at an address in scope **at once** and reads the answers in each check's `sequence`; before it, they were asked one after the other and their times added up.

- **Pay waits for the slowest check, not the sum.** With two checks of a second each, the check at Pay took 2.1 seconds in turn and 1.1 seconds together (in our test, with two stand-in checks).
- **The first refusal in `sequence` is the one the cashier reads**, whichever check answered first.
- **Your service may be asked about a sale another check refuses.** Write nothing when you are asked: a counter or a used coupon would count a sale that never went through.
- **Every sale at the store waits for your answer.** Our own two checks take a third to half a second each. Answer from what you hold and the context you are sent, and call nothing slow, and aim to answer within half a second. The time to answer you declare (3 seconds unless raised, 10 at most) is the limit, never the target.

## A coupon, and what the check receives for it

A coupon is **configuration**, not something your service owns: iVendNext makes a *Coupon* record in Desk (or a configuration script makes it over the record API). Your check only reads what the sale carries. A partner who has not seen a coupon may miss three things:

- **A coupon works only once it is set up.** iVendNext refuses it until then:
  - it must list what it applies to (`table_get_items`: an Item, an Item Group or a Brand), or iVendNext answers *"Coupon is not setup."*;
  - it must name the stores where it applies;
  - its applicability must have exactly seven day rows, or iVendNext answers *"Missing day in Coupon applicability."*

  Set a `trigger_quantity` for the quantity that earns it. An **item group matches exactly**: a parent group, or "all items", does not reach its children. So a coupon for the whole catalog lists every leaf group.
- **Single use comes first.** *Apply Once Per Customer* is the product's rule, and it applies before your check. iVendNext refuses the coupon to a customer who already used it (*"The coupon is restricted to a single use per customer"*), so no coupon reaches your check and the sale goes on at full price. ⚠ The field is **hidden** on the Coupon form: a retailer shows it with *Customize Form*. It counts every coupon row for the customer, including a draft or a canceled sale. A "first purchase only" rule is not the same: it refuses a customer who has bought anything before, with or without this coupon (sample S32).
- **What `coupon_codes` carries.** It is a sorted list of text, empty when the sale has no coupon. For each coupon on the sale, it has the coupon record's **ID**: its name, the `id` it was created with (if it has none, its serial number). That is not the same field as its `coupon_code`. The list also has the sale's `coupon_code` field when it is set. On iVendNext POS the engine always fills the record's name and the till never sets `coupon_code`, so in practice each entry is a coupon's record name (read at the pins of 2026-10-17; S32's bench recorded only names). So compare against the coupon's ID, not against a code a cashier types or a discount rate. ([The check page](../contracts/pages/partner_check.md) lists the field.)

S18's rule does not read coupons. **Sample S32** (*Coupon rules*, [recipe](coupon_rules.md)) does: the retailer writes one rule per coupon (first purchase only; only for one customer group; a sale needed for each use) and the check refuses a coupon its rule does not allow.

## What iVendNext needs from you, and what it checks

| You give | iVendNext checks |
|---|---|
| an **HTTPS** address its server trusts (a real certificate) | the address is consented; a private address is refused on a customer's site |
| a signature check on every call | nothing: the check is yours to do |
| an answer within your timeout | your declared down answer applies otherwise, and one log row is written (no body, no secret) |
| plain sentences of 1 to 140 characters | the whole answer is judged; one bad value refuses all of it |

## Technical notes

### What was proven where

- The coupon section: read in the product at the heads of 2026-10-10 (the value `coupon_codes` carries; the engine's *Coupon is not setup* and single-use rules) and measured on a test site while building a loyalty service; re-read at the bench's pins of 2026-10-17 (the hidden *Apply Once Per Customer*). Run as a check on our bench by S32 on 2026-10-18 (its recipe).

- **Screenshots** (our test bench, 2026-10-10, the iVendNext POS app `87812e141`, the kit's demo site *Demo Retail*). Frames: the till's counter frame, 1440 wide, light mode, and the phone frame, a 390 × 844 phone viewport. the cashier *Thabo Nkosi* pressed Checkout for a walk-in (refused), then for the bench's member *PP SET5 Member* (asked, *Yes*, booked as `ACC-PSINV-2026-08670` on the simulated card); on the phone the same refusal and question. A real browser drove the till; the checks below drove its calls.

Proven on our test bench on 2026-10-08 (iVendNext POS app at `577a8d41`), checks: install, the payment door and the failure cases, uninstall.

- Install, step 1. **On the bench,** with the sample's earlier build: the manifest installed with *May ask for a manager's approval* off, down answer `refuse`, 3 seconds, and the secret was handed back once, as `pp_rgd:sub:guard`. Limited to one POS Profile, the product selected it for that profile and no other.
- The till's payment door, step 5. **On the bench**, as the cashier, over HTTPS (the till's calls: `check_before_tender`, `confirm_check`, the card push, `submit_tender`):

  | Case | Result |
  |---|---|
  | A walk-in buys the members-only item | the check returns the service's sentence; the till refuses the card push for the same sale before any money moves, with *"The sale changed after the check. Press Pay again."* (that build's words); **0 POS Invoices** (counted before and after) |
  | A member's sale of 300.00 ZAR (the ID limit 250) | the cashier is asked *"This sale is 250.00 ZAR or more. Has the customer shown ID?"*; before the Yes the push is refused and nothing books; after the Yes the push passes and **one** sale books |
  | A member buys the item | allowed; the push passes; it books |
  | What the service received | the sale as the server priced it, three calls, money in minor units (a 100.00 ZAR sale: `grand_minor` 10000, `tax_minor` 1304); every call matches the published contract (the sample's test replays them) |

- Down, slow or not a valid answer, step 6. **On the bench**, each case under both declared down answers:

  | Case | Down answer `refuse` | Down answer `allow_and_flag` | The log |
  |---|---|---|---|
  | slower than the deadline (the service waits 5 s) | *"Member rule guard did not answer. This sale can't be paid until it does. Try again, or get a manager."*; the push refused; 0 POS Invoices; **3.1 s** (the deadline, not the service's 5 s) | the sale books; the round flagged | `timeout`, flagged |
  | down (nothing listens) | the same | the same | `unreachable`, flagged |
  | not JSON · a refusal without its reason | the same | the same | `answer refused`, flagged |

  **The canary** (a check that must fail if the proof is wrong): the same slow answer, with the deadline lifted for one check, comes back as the service's refusal, not flagged. So the deadline refused it.

- The signature check, step 3: the laptop tests refuse a wrong secret, a changed body and an old timestamp; with the check removed they go RED (a mutation run: every mutant killed).
- **Card sales.** The booking never refuses a card sale whose check does not pass. The card is charged by then, so the sale books, and iVendNext flags it on the *Sales to review* report. The refusal happens at the card push, before any money moves; that is the door this proof uses. A sale settled first by cash, a gift card or store credit is refused at the booking itself (the product's code; not run on our bench).

### The money kit

When a check is switched on, the money kit rings every test sale through the till's check round (`tools/moneykit/till.py`): the check, the cashier's Yes to a question, then the check at the card push. Its label for this sample switches S18 on for the kit's till, so **every** test sale goes through the check. An allowed or asked sale must book exactly as without the check. A member's sale of the probe item books. A walk-in's sale is refused and books nothing.

Results, **GREEN** on 2026-10-08: every one of the 69 baseline sales booked exactly as the baseline through the check round. The member's sale booked at its price, and the walk-in's sale was refused and booked nothing. With S18 left off, the same walk-in sale booked, and the label went RED, as its canary must.
