<!-- Source: ivendnext/iVendNext_PWA docs/extending/earn.md @ b36471ac3a54, copied unchanged except the links: its one home is there; a defect here is a defect there: report it through the feedback forms (feedback/README.md in this repository), and we take it to the product's board. -->
# Earn — what a sale earned with your app, after Pay and on the receipt

**Contract:** [`earn.v1.schema.json`](../extension_contracts/earn.v1.schema.json)
· samples: [`samples/earn/`](../extension_contracts/samples/earn/)
· stand-ins: [`standins/earn_service.py`](../extension_contracts/standins/earn_service.py)
(a gift card for a sale over a threshold; a monthly draw's entries)
· code: `business_logic/partner_earn.py` (`on_submit`, `run_sale`, `validate_answer`, `screen_state`,
`receipt_lines`), `api/partner_earn.py`, the block after Pay in `public/js/mpos_partner_earn.js`.

## 1. What it is

At every sale over a store's threshold the manager is asked *"Do I get the gift card?"*, and a draw's entries
for a walk-in are lost without anyone seeing it. With extension point **`earn`** your service says it, in your
own words, for this sale:

- **Asked after the sale is booked, at any door:** the till, the Desk, the API, and a sale the till took offline
  (asked when it syncs). Once per sale.
- **The screen after Pay** shows each line under the change as *⟨your label⟩: ⟨line⟩*, with a tick and the
  heading *Earned with this sale* for `earned`. While you are being asked it reads *⟨your label⟩: checking this
  sale…*.
- **The receipt and every reprint** print the same lines in the footer, before the register's own footer
  lines, on `mPOS Receipt` and the engine's 3" layout alike.
- **It never refuses, holds or changes a sale.** Your answer never adds a line, a discount or a payment, never
  writes the customer or a loyalty balance, and the till never waits for it.

Not asked on a return, a cancel, an order, a layaway plan or a quote: read `return.booked` and `sale.cancelled`
on your [event feed](event_feed.md) and take back what you gave by your own rule.

## 2. The declaration

A `Retail Extension Subscription` with point **`earn`**: your address, your secret, a label (what the
manager reads: *Gift card*, *Monthly draw*), a time to answer (3 seconds unless raised, at most 5), its POS
Profiles (none = every one) and `sequence` (the order apps are asked and shown). No settings. The down answer
is fixed (`nothing`): the sale stands and nothing prints for your app. Your address only (no module).

A [package manifest](package_install.md) declares it as it declares any subscription:

```json
{"key": "gift_card", "point": "earn", "label": "Gift card", "endpoint_url": "https://gifts.example/earn"}
```

**What you are sent, the consent the shop gives:** the booked sale once: its number, the store, the till's POS
Profile, the company, the currency, the language, the seller, the customer and customer group, the price list,
the coupon codes, the sale details, the lines (item, group, quantity, rate, amount, discount), the totals, the
POS day and terminal, and the names of the payment methods that paid it. No card data, lot or serial. The seller is in
that list, and sent, only if your app asks (`send_cashier`, section 3).

## 3. The call

A POST of `{"point": "earn/1", "context": …}` with the shop's secret, as every extension point
(`X-iVendNext-Point: earn/1`). The context is the [partner check](partner_check.md)'s own sale shape, with
`point: "earn"`, `call: "sale"`, `invoice` (keep it: it is how a return or a cancel on your event feed names
the sale), `walk_in` (`true` when nobody was named at the till: no customer, or the store's own anonymous
customer that a walk-in sale carries) and `paid_by`:

```json
{"v": 1, "point": "earn", "call": "sale", "stage": "sale", "invoice": "POS-INV-00042",
 "walk_in": false, "sale_ref": "POS-INV-00042", "store": "Mall Branch - NM", "pos_profile": "Mall Till 1",
 "company": "Northgate Market", "currency": "ZAR", "currency_exponent": 2, "lang": "en",
 "operator": "cashier@northgate.example", "customer": "CUST-0007", "customer_group": "Individual",
 "lines": [{"line_no": 1, "item_code": "SHOE-42", "qty_milli": 1000, "amount_minor": 120000, "…": "…"}],
 "totals": {"net_minor": 104348, "tax_minor": 15652, "discount_minor": 0, "grand_minor": 120000},
 "paid_by": ["Credit Card"], "…": "…"}
```

Money is in minor units with the currency's digits; quantity in thousandths. `totals.grand_minor` is the
sale's total before any rounding to the store's coin, so a basket earns the same paid in cash or by card; the
cash taken can differ from it by up to half a coin.
`operator` is `""` unless your app asks for the cashier's sign-in name (`send_cashier`, [Installing a manifest](package_install.md#what-your-service-is-told-about-people)).
The whole shape is the schema's `sale_context`.

## 4. Your answer

HTTP 2xx, a JSON object of at most 64 KB, one of:

```json
{"verdict": "earned", "lines": ["You earned 1 gift card, R100."]}
{"verdict": "none", "lines": ["Spend ZAR 301.00 more for one."]}
{"verdict": "none", "lines": ["No entries: no customer on this sale."]}
{"verdict": "none"}
```

`lines`: 1 to 3 lines of at most 48 plain characters (no markup). They print on the customer's receipt, so
write them in the customer's words (not an instruction to the cashier), and an amount with its currency
(`currency` in the call; the till prints your line as you send it). `earned` needs at least one line; `none`
with lines says why not, which is what makes a lost entry seen; `none` alone shows and prints nothing. Any
other key (an amount, say), a fourth line, a longer line or markup refuses **the whole answer**, which then
reads as no answer.

## 5. Slow, down or refused

The sale is never touched. The screen after Pay reads *⟨your label⟩: no answer.* and tells the cashier to have
the customer keep the receipt, whose number is how you find the sale; nothing prints for your
app, and the shop's **Retail Extension Log** has one row (the outcome and the line count, never your lines).
There is no retry. Register on the [event feed](event_feed.md) too, and a sale you did not answer still reaches
you (`sale.booked`, with its `invoice`, even when you were down): act on it (send the card by text, say), or
look it up when the customer brings the receipt.
All the apps of one sale have ten seconds together.

**The receipt does not wait for you.** A receipt printed before your answer lands (a register that prints at
once, or a sale taken offline) lacks your line; a reprint carries it. A till screen that has waited about twelve
seconds reads *⟨your label⟩: no answer yet.* with the same step.

## 6. Check your service

`tests/test_partner_earn.py` drives the two stand-ins through the product. To check your own service, run its
answer bytes through `partner_earn.validate_answer` (what the product does with every answer) and compare them
with the accepted and refused samples in `samples/earn/`, which pass or fail that same judge.
