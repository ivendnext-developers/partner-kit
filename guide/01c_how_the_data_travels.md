# 1c. How the data travels: loyalty and telecom plan integrations

This chapter shows how the data flows when your app links the till to an outside system, such as a loyalty system, a telecom company or an ERP. It answers four questions: which endpoint is called, by whom and with what data; how the answer gets back onto the sale; where each customer's account for the outside system is kept; and what happens when two chains use the same app in the same second. Two worked examples trace every hop: a loyalty system that the chain runs (sample S22), and a phone retailer that prices and activates mobile plans with a telecom company (sample S52). Both run on your laptop.

**Download:** [How the data travels](https://developer.ivendnext.com/downloads/how_the_data_travels.pdf) (PDF, this chapter to read offline or in a meeting). **New to iVendNext?** Read [1a. How it all works](01a_how_it_all_works.md) first.

**For:** a developer building a link between the till and someone else's system, who asks: *when the cashier sells, which endpoint is called, by whom, with what data; how does the answer get back onto the sale; where is each customer's account for that outside system kept; what happens when two chains use my app at the same second?*

**The one idea, again.** Calls go three ways ([chapter 1a, section 5](01a_how_it_all_works.md)): **(1)** your service calls the iVendNext API at the chain's address, with your app's key; **(2)** the chain's iVendNext calls your service at your one address, signed with that chain's secret; **(3)** your service calls the outside system with that chain's account for it. Every hop in the two examples is one of the three. The till never calls an outside system, and no answer of yours ever puts money on a sale: money enters the sale visibly, before payment, through the till's pricing ([chapter 3](03_ladder_and_never_list.md), rule 1).

## Example 1: a chain's loyalty system

A retail chain runs a loyalty system outside iVendNext, and keeps its members, their points and today's offers there. On every sale, the till should show the customer's points and offer. The member's reward should enter the sale before payment. After payment, the chain's loyalty system should hear what the customer earned.

**Built on sample S22** ([cash-back loyalty](../samples/s22_customer_loyalty/README.md)). Without its adapter, S22's service **is** the loyalty engine. It keeps its tiers, cash back and ledger as records in the chain's iVendNext, and it calls nothing outside. Its **opt-in adapter** (`service/outside.py`) adds the outside hop. When the chain's settings record names the address of its loyalty system, the Member key also asks that system for the customer's points and offer. After payment, the service posts each sale's earning to that system. With the address empty, S22 behaves exactly as shipped.

The till prices S22's tier: S22's daily background task moves each member to the customer group that the year's spend reaches. The adapter shows the chain's points and offer, and it keeps the chain's system informed. It does not move a customer's group to a tier that the chain's system decides. That would be one more call, from your service to the chain's iVendNext, on S22's pattern. **So S22 gives the reward.** In this example, the reward that reaches the sale is the tier's discount (a promotion the till prices) and Member cash spent from S22's ledger. The cashier sees the chain's points and today's offer, but the till does not apply them.

To let the chain's system decide the reward, combine the same doors. Your service moves the customer's group to the tier that the chain's system names, so the till's promotion prices it. The wallet's *what may this member spend* asks the chain's system for its balance. Both are calls that you add on S22's pattern, and you need no new door.

### The steps

1. **A sale is rung up.** The cashier puts the customer on the sale.
2. **The till prices the reward.** The reward enters the sale before payment. The member's tier is a customer group, and each tier's discount is an ordinary promotion for that group. The till prices it as the lines go on, online or offline. The customer sees the discount on the sale. The till makes no call for it.
3. **The cashier presses Member.** The till asks your service, which asks the chain's loyalty system for the customer's points and today's offer, and the till shows them in a message: the tier, the cash back, what reaches the next tier, the customer's points and the offer. The message adds nothing to the sale.
4. **At Pay, the member may spend cash back** (*Member cash*). The till's payments app asks your service, through the wallet door, what this member may spend on this sale, and takes it as a payment.
5. **The event feed reports the sale.** After payment, your service writes the cash back earned to the ledger (a record in the chain's iVendNext, named by its unique key). It posts the earning to the chain's loyalty system, once. A later return or cancellation takes back its share, in the ledger and in the chain's loyalty system alike.

### The picture

![Example 1, a chain's loyalty system, as a sequence across four parties: the till, the chain's iVendNext, your service (sample S22) and the chain's loyalty system outside iVendNext. Before payment: the cashier puts the customer on the sale, and the till prices the member's discount, from a promotion for the customer's group. The cashier presses Member: the till sends the sale's lines and customer, with no price; the chain's iVendNext calls your service at POST /lyl/member, signed with this chain's secret; your service reads the member, the ledger and the settings with the app's key; it asks the chain's loyalty system at POST /v1/members/lookup with this chain's loyalty account; the customer's points and offer come back, and the till shows them in a message, adding nothing to the sale. At Pay, the till's payments app asks your service through the wallet door what the member may spend. After payment, your service pulls the sale from the event feed, writes the Earn row named by its unique key, and posts the earning to the chain's loyalty system once, with an Idempotency-Key.](img/data-travels-loyalty.svg)

### Every hop of the loyalty link

| # | From | To | Endpoint | Data that crosses | Signed with | Kept where |
|---|---|---|---|---|---|---|
| 1 | Your service | The chain's iVendNext | `POST /api/method/ivendnext_mpos.api.feed.events` (the event feed's door, pulled every 30 seconds or each minute) | the chain's new customers, sales and returns, as events | the key of the app's user (`Authorization: token …`) | your note of handled events (a cache); the records stay in the chain's iVendNext |
| 2 | The till | The chain's iVendNext | the till's call when the cashier presses **Member** | the sale's lines, the customer | the cashier's session | nothing |
| 3 | The chain's iVendNext | Your service | `POST https://<your service>/lyl/member` (a remote till key) | `sale_ref`, store, POS Profile, company, currency, the cashier's login (sent empty to an app installed on release 27.1.0 or later, unless its manifest asks: [chapter 7](07_manifests.md)), the customer's id, each line's item code, quantity and unit. **No price, no payment** | `X-iVendNext-Signature`: HMAC-SHA256 with **this chain's** key secret, made at install | nothing |
| 4 | Your service | The chain's iVendNext | `GET /api/resource/PP LYL Member/<customer>`, the ledger and plans lists, `GET /api/resource/PP LYL Settings/Default` | the member, the balance, the plans, the chain's loyalty system's address and key | the key of the app's user | the chain's iVendNext (the records it keeps) |
| 5 | Your service | The chain's loyalty system | `POST <its address>/v1/members/lookup` (the stand-in's names; a real system has different names) | the customer's id | **this chain's** loyalty key, read in hop 4 | the loyalty system |
| 6 | Your service | The till (through the chain's iVendNext) | the answer to hop 3 | `{"message": {"title", "body", "level"}}`: the tier, the cash back, the customer's points, the offer | none (the answer to a signed call) | shown on the till; nothing on the sale |
| 7 | The chain's iVendNext | Your service | `POST https://<your service>/paygw/1/preview` and `/authorise` (the wallet door, *Member cash*) | the member, the amount due, the payment's reference | the wallet's secret | a *Redeem* ledger row in the chain's iVendNext |
| 8 | Your service | The chain's iVendNext | hop 1's feed brings *sale booked*; `GET /api/resource/POS Invoice/<sale>`, then `POST /api/resource/PP LYL Ledger` | the sale's totals and lines; the *Earn* row, named `POS Invoice:<sale>:earn` | the key of the app's user | the chain's iVendNext (the ledger) |
| 9 | Your service | The chain's loyalty system | `POST <its address>/v1/earn` with `Idempotency-Key: POS Invoice:<sale>:earn`; a return or a cancellation posts what it takes back, under the key of its row (`…:<return>:return`, `…:<sale>:cancel`) | the customer, the sale, its value, the cash back earned (negative for a return or a cancellation), the currency | **this chain's** loyalty key | the loyalty system |

The member's discount (step 2) crosses no hop: it is a promotion in the chain's iVendNext, priced by the till.

### The loyalty account for each chain

The chain keeps its loyalty system's address and key in **the chain's iVendNext**, in the app's settings record (`PP LYL Settings`, record `Default`: *Your own loyalty system's address* and *key*). Only the System Manager and the app's role read that record; a cashier never does. Your service reads it at the moment of each call, with the key of the chain whose signature the call carried, at that chain's address.

**Accounts never cross chains.** Your service never chooses an account. The call names its chain, and that chain's secret signs it. The chain's row in your connections store gives that chain's address and key. That key can read only that chain's settings, which have that chain's loyalty account. No path leads from a call of chain A to chain B's account.

### Two chains, same app, same second

Two cashiers at two chains press Member in the same second. They are two separate calls, answered by two copies of your service at once (a hosted function runs up to 10 copies). What differs per call:

| | Chain A's press | Chain B's press |
|---|---|---|
| The site the call names (`X-iVendNext-Site`) | chain A's | chain B's |
| The secret that signs it | chain A's Member key secret | chain B's |
| The key your service reads iVendNext with | chain A's app user's key | chain B's |
| The loyalty account used | chain A's (from its settings) | chain B's (from its settings) |
| The address the answer goes back to | chain A's till, as the answer to chain A's call | chain B's till |

**What the service keeps between calls:** nothing about a sale or a member. It keeps the connections store (`service/shops.py` in the app template; one row for each chain: its address, the secrets its install handed over, and its app user's key), and each chain's note of handled feed events, in a folder for each chain. The service reads everything else again at each call. S22's tests check this with two chains that share a customer's name ([*One service for many retailers*](../samples/s22_customer_loyalty/README.md)).

### When the loyalty link fails

- **The loyalty system is slow or down.** The Member key answers anyway (S22 waits at most 0.8 seconds for it, inside the till's 3), with the tier and cash back from the chain's iVendNext and *"The loyalty system is not answering."* Nothing on the sale changes, because the discount was the till's. After payment, the post of the earning fails, so the feed event stays undone. Your service tries it again on the next pass, with the same idempotency key.
- **The till is offline.** The till still prices the member's discount (the promotion is on the till). The till dims the Member key and Member cash. The sale syncs when the till is back, and the feed then brings it to your service like any other sale.
- **A late answer from the loyalty system.** If it answers after the sale is paid, nothing waits for it: the till never kept the sale waiting. The earning reaches the loyalty system on a later pass, and the idempotency key makes a late or repeated post count once.
- **The earning post fails after payment.** The *Earn* row is already in the chain's iVendNext (the ledger is the record). If the loyalty system did not answer, your service tries the post again on the next pass, with the same key. If the loyalty system refused it permanently (it does not know the member, or the key was withdrawn: a refusal other than *too many requests*), your service writes the refusal's status code to its log and marks the event done. It does not retry it on every pass. Fix the cause, then post the sale again from the ledger.

### Run the loyalty example yourself

The tests run the chain's loyalty system as a stand-in web server on your laptop:

```bash
python3 -m unittest discover -s samples/s22_customer_loyalty/tests -p 'test_*.py'
```

`tests/test_adapter.py` runs the chain's loyalty system as a stand-in web server on your laptop (`tests/standin_loyalty.py`) and drives the Member key and the earning through it: switched off, nothing is called; switched on, the customer's points and offer appear and each sale is posted once; with the loyalty system down, the key says so and the feed retries. The canaries break each rule and expect a test to fail:

```bash
python3 samples/s22_customer_loyalty/tests/canaries.py test_adapter
```

To watch the hops against your test site: start the stand-in (port 8156, key `chain-loyalty-key`), put `http://127.0.0.1:8156` and that key in `PP LYL Settings` (*Your own loyalty system's address* and *key*), and run S22's service in local mode (`IVN_LOCAL=1`: plain http is accepted only to this machine, and only then), as its README says:

```bash
python3 samples/s22_customer_loyalty/tests/standin_loyalty.py
```

```bash
IVN_LOCAL=1 python3 samples/s22_customer_loyalty/service/app.py samples/s22_customer_loyalty/service/.env.local
```

## Example 2: a phone retailer's mobile plans from a telecom company

A phone retailer sells mobile plans from a telecom company. The plans and their prices are the telecom company's. Each retailer has a separate account with the telecom company, with prices for that account. The cashier must see the plans for the phone that the customer is buying. The plan's price must be a line on the sale before payment. The telecom company must confirm the plan for this customer before money moves. After payment, your service must activate the plan and write its number back.

**Built on sample S52** ([phone plans from a telecom company](../samples/s52_phone_plans/README.md)), with a stand-in telecom company that runs on your laptop.

### The steps

1. **The cashier scans the phone** and opens the plan sheet (the **Plans** key).
2. **Your service asks the telecom API** for the plans and prices for that phone and that customer, with this retailer's telecom account, and the till shows them. The till adds nothing to the sale.
3. **The cashier adds the plan as an item.** The item is priced from a price list that your service keeps in sync with the telecom company. No till door adds a priced line by itself: the till key, the capture at the scan and the partner page carry no money, and the price door only takes money off. So the plan is an ordinary item of the retailer's. Its price comes from the retailer's price list, which your service writes from the telecom company's prices for this account.
4. **At Pay, the check confirms the plan.** The app's check confirms the plan and its price with the telecom company for that customer: the plan fits a phone on the sale, the customer may take it, and its price is still valid. If not, the till refuses the sale in plain words, and the cashier reads why. A sale that the cashier rang with no customer reaches the check with the store's walk-in customer on it (the till puts its POS Profile's default customer there). The retailer names its walk-in customers in the app's settings, and the check refuses a plan for one of them: *"A phone plan needs the customer on the sale. Add them, then press Pay."*
5. **Your service activates the plan** after payment, with the telecom company. A plan on an order is activated once, at the hand-over: the till books the order, each change of it and the hand-over as documents of their own, with the same lines. The row is then under the hand-over's invoice, not the order. It writes the activation number back to a **PP TEL Activation** row that the app adds, named by the sale and its line, and linked to the sale and the customer. Staff find it in the PP TEL Activation list, filtered by *Sale* (below). They also find it in the sale's and the customer's Connections, *Phone plans*, where those forms open for them.

![The PP TEL Activation list in Desk on our test bench: one row, ACC-PSINV-2026-12468:2, for sale ACC-PSINV-2026-12468, status Activated, activation number ACT-NORTH-00001, written by the service from the event feed a minute after the sale was paid.](img/1c-telecom-activation.png)

### The picture

![Example 2, a phone retailer and a telecom company, as a sequence across four parties: the till, the retailer's iVendNext, your service (sample S52) and the telecom company. Before any sale, on each pass, your service reads the plans from the telecom company with this retailer's account at GET /v1/plans and writes their prices to the retailer's price list as Item Price rows. At the till: the cashier scans the phone and presses Plans; the till sends the sale's lines and customer, no price; the retailer's iVendNext calls your service at POST /tel/plans, signed with this retailer's Plans secret; your service reads the retailer's telecom account from PP TEL Settings with the app's key; it asks the telecom company at POST /v1/offers for the plans for this phone and customer; the till shows them in a message and nothing is added. The cashier adds the chosen plan's item, priced from the list. At Pay, the retailer's iVendNext sends your service the priced transaction at POST /tel/check; your service asks the telecom company again whether the plan is still offered to this customer at this price, and answers allow or refuse in plain words. After payment, your service pulls the sale from the event feed, activates the plan at POST /v1/activations with the retailer's site, the sale and its line as the Idempotency-Key, and writes the activation number to a PP TEL Activation row listed under the sale.](img/data-travels-telecom.svg)

### Every hop of the telecom link

| # | From | To | Endpoint | Data that crosses | Signed with | Kept where |
|---|---|---|---|---|---|---|
| 0a | Your service | The telecom company | `GET /v1/plans` (each pass: a minute on hosting) | the account's plans: code, name, price, the phones each fits | **this retailer's** telecom account and key | the telecom company |
| 0b | Your service | The retailer's iVendNext | `GET` and `PUT`/`POST /api/resource/Item Price` on the settings' price list | each plan's price, where it differs | the key of the app's user | the retailer's price list |
| 1 | The till | The retailer's iVendNext | the till's call when the cashier presses **Plans** | the sale's lines, the customer | the cashier's session | nothing |
| 2 | The retailer's iVendNext | Your service | `POST https://<your service>/tel/plans` (a remote till key) | `sale_ref`, store, POS Profile, company, currency, the cashier's login (sent empty to an app installed on release 27.1.0 or later, unless its manifest asks: [chapter 7](07_manifests.md)), the customer's id, each line's item code, quantity and unit. **No price** | HMAC-SHA256 with **this retailer's** Plans secret | nothing |
| 3 | Your service | The retailer's iVendNext | `GET /api/resource/PP TEL Settings/Default` | the retailer's telecom account and key, the plans' item group, the price list | the key of the app's user | the retailer's iVendNext |
| 4 | Your service | The telecom company | `POST /v1/offers` | every item code on the sale (the telecom company says which are phones), the customer's id | **this retailer's** telecom account and key, read in hop 3 | nothing |
| 5 | Your service | The till (through the retailer's iVendNext) | the answer to hop 2 | `{"message": …}`: each plan's name, price and code | none | shown on the till; nothing on the sale |
| 6 | The till | no call | the cashier adds the plan's item | the plan, priced from the price list (hop 0b) | none | the sale, as a line |
| 7 | The retailer's iVendNext | Your service | `POST https://<your service>/tel/check` (the check before payment, `check/1`) | the **priced** transaction: each line's item code, item group, quantity, unit, price, amount, discount and captured values; the sale's totals; the customer and customer group; the store, POS Profile, POS day and terminal; the cashier's login (sent empty to an app installed on release 27.1.0 or later, unless its manifest asks: [chapter 7](07_manifests.md)); the price list, coupons and the tenders offered; the currency. No card data | HMAC-SHA256 with **this retailer's** check secret | the retailer's iVendNext stores the answer against the transaction's fingerprint (your service keeps nothing), and asks again about a transaction that changed |
| 8 | Your service | The telecom company | `POST /v1/offers` | every item code on the sale other than the plans (the telecom company says which are phones), the customer's id | **this retailer's** telecom account | nothing |
| 9 | Your service | The retailer's iVendNext | the answer to hop 7 | `{"verdict": "allow"}` or `{"verdict": "refuse", "reason": "…"}` | none | the till: the payment sheet, or the reason |
| 10 | Your service | The retailer's iVendNext | the event feed's door, then `GET /api/resource/POS Invoice/<sale>` | *sale booked*; the sale's lines, item groups, serial numbers, customer | the key of the app's user | your note of handled events (a cache) |
| 11 | Your service | The telecom company | `POST /v1/activations` with `Idempotency-Key: <retailer's site>/<sale>:<line>` | the plan, the phone, its serial number (each plan with the serial of its phone, on a line of several), the customer, the sale's name | **this retailer's** telecom account | the telecom company |
| 12 | Your service | The retailer's iVendNext | `POST`, then `PUT /api/resource/PP TEL Activation/<sale>:<line>` | *Pending*, then *Activated* with the number (or *Failed* with the telecom company's sentence) | the key of the app's user | the retailer's iVendNext, under the sale |

### The telecom account for each retailer

The retailer keeps its telecom account and key in **its iVendNext**, in the app's settings record **PP TEL Settings** (record `Default`), with the item group of its plans and the price list they are sold from. A System Manager types them in Desk. Only the System Manager and the app's role (**PP TEL Integration**) read the record; a cashier never does. The key is an ordinary text field, and those two roles can read it whole: the app adds no extra encryption. Your service reads it at the moment of each call (hop 3), with the key of the retailer whose signature the call carried, at that retailer's address.

We proved this route on our test bench (run `pp-20261028T170105Z-24298`, the *Technical notes*). The app's user, which the install made and which has only the app's role, read the account and key whole through the record API. A cashier could not read the record. Two routes that look shorter do not work. A *password* field read through the record API comes back masked. Reading a password whole (`get_password`) is for a System Manager, and the app's user never is one. The secrets that the install hands your service at connect belong to the install (the till key's, the check's and the key of the app's user), and a retailer cannot add its telecom key to them.

**Accounts never cross retailers.** Your service never chooses an account. The signature covers the call's body. The site header only picks which chain's secret checks it, so a call that names another chain's site fails the check. The account comes from the settings record, which your service reads with the key of the retailer that the call's signature matched, at that retailer's address. The activation's idempotency key starts with the retailer's site. So the same sale name at two retailers is never one activation, however a telecom company scopes its keys.

### Two chains, same app, same second

![Two chains use the same telecom app in the same second. Chain A's cashier and chain B's cashier each press Plans. Chain A's call names chain A's site and is signed with chain A's secret; chain B's names chain B's site and is signed with chain B's secret. Two copies of your one service answer them at once. Each copy finds the chain in its connections store by the site the call names, checks the signature with that chain's secret, reads that chain's telecom account from that chain's settings record with that chain's key, and calls the telecom company with that account. Chain A gets account A's plans and prices back on chain A's till; chain B gets account B's on chain B's. The service keeps nothing between calls but the connections store, one row for each chain.](img/data-travels-two-chains.svg)

| | Chain A's press | Chain B's press |
|---|---|---|
| The site the call names (`X-iVendNext-Site`) | chain A's | chain B's |
| The secret that signs it | chain A's Plans secret | chain B's |
| The key your service reads iVendNext with | chain A's app user's key | chain B's |
| The telecom account used | account A, from chain A's settings | account B, from chain B's settings |
| The address the answer goes back to | chain A's till, as the answer to chain A's call | chain B's till |

**What the service keeps between calls:** the connections store and each chain's note of handled feed events. The connections store has one row for each chain. On CitiXsys App Hosting, it is an encrypted table that belongs to the app; on your server, it is a file that only the app's user can read. The service keeps no account, price or sale, so a retailer that changes its telecom account in Desk gets answers from the new account at its next press. S52's tests run two retailers at the same moment, with 24 calls on threads released together. They check that every answer carries only the prices of its account, and that the telecom company saw each account exactly as often as that account's retailer called (`tests/test_service.py`, *TwoRetailersAtOnce*).

### When the telecom link fails

- **A wrong or withdrawn telecom key.** Plans says that the telecom company is not answering, and Pay refuses a sale with a plan. After payment, the activation waits (*Pending*), and your service tries it again on every pass until the retailer fixes its key in PP TEL Settings. Your service never marks it *Failed* for this reason.
- **The telecom company is slow or down.** Plans says *"Telecom company not answering … Nothing was added to the sale."* At Pay, the check refuses a sale with a plan in plain words (*"The telecom company is not answering, so the plan can't be confirmed. Try again, or take the plan off the sale."*), inside the till's 3 seconds. A sale without a plan is never delayed, because the check does not ask the telecom company.
- **When the check cannot be asked.** If your service is down or the till is offline, the till applies the check's declared down answer to every sale on that till. S52 declares *allow and flag*: sales go on, and the *Sales to review* report flags every sale on that till in that time, with a plan or not. The activation after payment still asks the telecom company. The till dims the Plans key offline. (A check whose down answer is *refuse* stops every sale on the till while the till cannot ask it. Do not choose it for a check that only some sales need.)
- **The price changed after the last sync.** If the telecom company's price moved after your service wrote the price list, the check refuses with the new price. The price list catches up on the next pass (a minute on hosting), and then the cashier takes the plan off and adds it again. The price belongs to the account, and it is the same for every customer of this retailer: the check confirms with the telecom company that this customer may take the plan, at this price. A telecom company that prices each customer differently needs another way to put its price on the line: an extension point to request.
- **A late answer from the telecom company.** This is an activation whose answer was lost, or came after the sale was paid. The activation row stays *Pending*, and the feed event stays undone. The next pass asks again with the **same** idempotency key, and the telecom company answers with the same number. There is one activation, never two.
- **The activation fails after payment** (the telecom company refuses it). The row says *Failed*, with the telecom company's sentence, and it is listed under the sale. Nothing retries it. The app does not undo the money: the store settles it with the customer (a return refunds the plan's line).
- **A return, or an exchange.** Your service does not send a return to the telecom company, because canceling a plan is the telecom company's process. Pay refuses a plan sold in an exchange (a return that also sells new lines): *"Sell a plan on its own sale, not in an exchange."*

### Run the telecom example yourself

The tests start the stand-in telecom company as a web server on your laptop and call the service the way the till signs its calls:

```bash
python3 -m unittest discover -s samples/s52_phone_plans/tests -p 'test_*.py'
```

```bash
python3 samples/s52_phone_plans/tests/canaries.py
```

To watch the hops, start the stand-in telecom company alone (port 8154, two accounts, `standin/accounts.json`), then run the service against your test site, for one retailer (the sample's README has the env file's names):

```bash
python3 samples/s52_phone_plans/standin/telecom_api.py
```

```bash
python3 samples/s52_phone_plans/service/app.py samples/s52_phone_plans/service/.env.local
```

For two retailers on your laptop, run the service in the app template's local mode (`IVN_LOCAL=1`, [the template's README](../tools/app_template/README.md#local-mode-many-retailers-on-your-laptop)) and connect two local sites.

## What both outside systems share

- **The till never calls the outside system.** The chain's iVendNext calls your service, your service calls the outside system, and the answer comes back the same way.
- **Money enters the sale before payment.** It enters through the till's pricing: a promotion (loyalty), or a price list that your service keeps in sync (telecom). Your answers carry messages and verdicts, never money.
- **The outside account is the chain's.** The chain keeps it in its iVendNext, and your service reads it with that chain's key at the moment of each call.
- **A record of the retailer's is asked for by its fields, never opened by its name.** `GET /api/resource/POS Invoice/<sale>` answers with the whole sale, the customer's phone, e-mail and address among it. Ask the list instead, with the name as the filter ([S63](../samples/s63_room_charge/README.md), `rows_of`): the fields you use, the rows of one table in each read (`payments.amount as paid`), and `limit_page_length=0`, because a list answers 20 rows. Then check that each field came back: the site leaves out one that your app may not read.
- **After payment, the feed takes over.** Your service pulls the sale, does the outside work once (with an idempotency key that it derives from the sale), and writes the result to the chain's records. S52's key also names the retailer's site, because one telecom company serves many retailers. S22's key names the ledger row only, because the loyalty system belongs to the chain and hears from one chain. A loyalty service shared by several chains would need the site in its key too.

**Next:** [*What you can use*](../site/pages/map.md), the developer's map of every endpoint, record type and screen.

## Technical notes

- **The doors:** a remote till key ([contract](../contracts/pages/remote_till_key.md)): no price is sent and no answer carries money; the check before payment ([contract](../contracts/pages/partner_check.md)): the server prices the transaction, iVendNext stores the answer against its fingerprint, and the down answer applies when iVendNext cannot ask the service, offline included; the wallet door ([contract](../contracts/pages/wallet.md)); the event feed ([contract](../contracts/pages/event_feed.md)); the price door only takes money off ([contract](../contracts/pages/price.md)); the capture and the partner page carry no money ([capture](../contracts/pages/partner_capture.md), [partner page](../contracts/pages/partner_page.md)).
- **The settings route:** a field limited to roles (`read_roles`, [chapter 7](07_manifests.md)) would narrow it further; S22 and S52 give the whole settings record to the System Manager and the app's role only, through the record's permission rows.
- **The bench run** (our test bench, POS app 2.1.0 at the till app's commit `60147699c`, 2026-10-28, run `pp-20261028T170105Z-24298`):
  - S52's manifest installed. The install made the app's user, `pp_tel@integration.invalid`, with only *PP TEL Integration*. That user read the telecom account and key whole from PP TEL Settings, and a cashier could not read the record.
  - The service wrote the plans' prices (25.00, 35.00, 50.00) for account North. The Plans key, pressed through the till's call and answered over HTTPS, listed S and M for the phone, and not L.
  - The check confirmed a sale of the phone and Plan S at 25.00 at Pay, its card push passed, and it booked (`ACC-PSINV-2026-12468`).
  - The check refused a plan on a sale with only the walk-in customer, a price that the telecom company had moved by 0.50 (*"M 50 GB is now ZAR 35.50 …"*), and a telecom company that was down, while Plans said it was not answering.
  - After payment, the service read the real event feed and wrote *Activated*, `ACT-NORTH-00001`, to the sale's PP TEL Activation row. Every POS day that the run opened was closed (0 open).
  - The run's first try found that a till puts its walk-in customer on a sale that has none. The *walk-in customers* setting now covers this. We did not photograph the till's screens (the plan sheet, the plan's line) on this run.
- **S22's adapter** has run on the laptop only (its tests and canaries, against the stand-in). S22's bench proof (2026-10-09) is older than the adapter.
- **The samples:** [S22](../samples/s22_customer_loyalty/README.md) (its adapter: `service/outside.py`, `tests/test_adapter.py`) · [S52](../samples/s52_phone_plans/README.md). The template's handshake: [the app template](../tools/app_template/README.md).
