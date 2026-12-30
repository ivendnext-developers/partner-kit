# Capture: a value at the scan, a code for a customer

![A warranty reference captured at the scan, and a one-time code before a new customer](../samples/s20_capture/screenshots/s20_flow.gif)

A capture is an extension point (a place where iVendNext calls your service and acts on its answer). The till calls your HTTPS service at a moment that the cashier did not choose, at one of four events:

- **On scan** of an item your filter names (its item group, or an item field that is set), **before** its line goes on the sale: you can let it on, put a value on the line (a warranty reference, a registration number), ask a yes/no question, or refuse it.
- **On customer add**, **before** the till creates a new customer: you can allow it, refuse it, or **challenge** it. To challenge, you send the customer a one-time code and the till shows a code field. The till creates the customer only after you say the code is right.
- **On customer select** (POS app from the train of 2026-10-16), when the cashier puts an **existing** customer on the sale: allow, refuse (the customer is taken off the sale), or challenge with a one-time code, as on customer add (step 5b).
- **On a quantity change** (POS build 2.0.0.654 on), when the quantity of a line your filter names changes: allow, confirm, refuse (the last allowed quantity goes back), or put a value on the line (step 5c).

From POS build 2.0.0.654 any of them may also answer with a **notice**: the sale goes on with no tap, and your sentence shows (step 6b).

This recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who builds a capture.

**Reference implementation:** `samples/s20_capture/` (*Warranty capture and a member code*): a warranty reference on every handset line, and a code by text message before the till adds a member.

**When to use it.** On scan, you **guide the cashier**, but you cannot stop the till from booking the sale. For a rule that must still apply when the till books the sale, use a check before payment (`recipes/rule_guard.md`). On customer add, the **server enforces** your answer on every way the till adds a customer: the till creates no customer until the server has recorded your answer for that cashier, that name and that phone. There are two exceptions, because the customer has already paid. The till creates a customer added offline when the sale syncs, and it creates the customer from the receipt's *add a contact* after a walk-in sale (one customer per paid sale). It never refuses these two, and it flags both on the *Sales to review* report. A customer made in iVendNext Desk or through another API does not pass this check. A rule that must never let a barred number in also needs a reconciliation that you run.

**The four rules, here.** **No answer** writes a customer field, and no answer moves money. The till sends no price, total or tender, and nothing you answer changes one. A value that you put on a line is only a note. A failed capture **never fails the scan**.

## Steps

1. Declare one service per event in your manifest, each at a separate address. The address then tells your service which secret to check the signature with, before it reads the body.

   ```json
   "extension_subscriptions": [
     {"key": "on_scan", "point": "capture", "label": "Warranty capture", "endpoint_url": "https://your.server/cap/scan",
      "timeout_seconds": 1.5, "down_answer": "allow_and_flag", "settings": {"event": "scan", "item_groups": ["iPhone", "iPad"]}},
     {"key": "on_customer", "point": "capture", "label": "Member code", "endpoint_url": "https://your.server/cap/customer",
      "timeout_seconds": 3, "send_customer_contact": 1, "settings": {"event": "customer_add"}}]
   ```

   - On scan: `item_groups` (a group names every group below it) and/or `item_field` (an Item field that is set); 1.5 seconds unless raised, 3 at most.
   - On customer add: 3 seconds unless raised, 10 at most.
   - **`"send_customer_contact": 1` on a service that reads the customer's phone or email,** on customer add or customer select. From release 27.1.0 a new install sends them only to a service that asks (one key for both). Without it the phone arrives empty: S20 would refuse every new customer, and no code would be sent. `"send_cashier": 1` does the same for the cashier's sign-in name, on any of the four events. Name every key a service needs: naming one turns the other off. Release 26.12.0 takes both keys and sends the fields as before.
   - `down_answer`: `allow_and_flag` (the default: the scan goes on, or the customer may be created, and the log row is flagged) or `refuse`.
   - Both are on from the install; each signing secret is handed back **once**.

2. **What the retailer does after install.** Nothing to switch on: the services are on for every store. For a value on the line, iVendNext keeps an **active line attribute** (*Transaction Item Attribute*) and tells you its name.

3. **Check that every call is the retailer's.** Use the same signature as every extension point (base64 HMAC-SHA256 of `<timestamp>.<raw body>`), with **each subscription's secret**, over the raw bytes, before you parse anything (`samples/s20_capture/service/app.py`).

4. **On scan: answer from the scan's values.** You receive the line's item code, item group, quantity in thousandths, unit, batch, serial and the code scanned. You receive **no line id**, because the line does not exist until your answer lets it on. Two units of one model scanned by their item barcode look the same, so S20 makes a new reference for every scan. A value for the line:

   ```json
   {"verdict": "allow", "line_attributes": [{"name": "Warranty ref", "value": "WR-3F9A0C21B7"}]}
   ```

   The cashier sees it on a confirm sheet first. On *Add with these details*, the value goes on that line, and the line stays separate (a later scan of the same item never merges into it).

5. **On customer add:** refuse, allow or challenge.

   ```json
   {"verdict": "challenge", "prompt": "Ask the customer for the 6-digit code we just sent.", "length": 6}
   ```

   Keep the code against `context.challenge_id` and send it to the customer through your gateway (S20 posts it to `CAP_MESSAGE_URL`, your SMS or WhatsApp provider). The till sends what the customer reads out as `{"event": "verify", "challenge_id": …, "code": …}`; you answer `{"verdict": "ok"}` or `{"verdict": "refuse", "reason": "That code is not right."}`. **The product counts the tries**: three wrong codes end the check, and a challenge lasts ten minutes. Keep your codes for at most ten minutes too.

5b. **On customer select:** the same three answers. Here the server also stops the payment until you answer. Declare a third service with `"settings": {"event": "customer_select"}` (3 seconds unless raised, 10 at most). The till sends you the store and POS Profile, the customer's id, name and customer group, the cashier, and the customer's phone and email (from release 27.1.0 an app installed new is sent these last three only where its service asks: step 1). It sends no price, total or tender. `{"verdict": "refuse", "reason": "This customer buys at the Sandton store only."}` shows your sentence and takes the customer off the sale, which goes on without one or with another. While a select service is switched on, **every way to charge or book** the sale refuses until the server has recorded your *allow*, or a checked code, for that cashier, that customer, that POS Profile and your service. The booking uses up that answer, so one check pays one sale. The till never asks you about the store's walk-in customer, nor about a customer that this cashier added in the last ten minutes while a customer-add service is on. The till refuses a payment pressed before your answer arrives, with *"This customer has not been checked. Pick them again, or sell without a customer."* Offline, the till does not ask you: the declared down answer applies, and iVendNext flags a sale paid offline with a customer you were not asked about when it syncs. The product's [capture page](../contracts/pages/partner_capture.md) has the request, the answers and every sentence.

5c. **On a quantity change:** judge the new quantity (POS build 2.0.0.654 on). Declare a service with `"settings": {"event": "qty_change", "item_groups": ["iPad"]}`. It takes the scan's filter and rules. Name a group sold without serial numbers or lots, because the till never asks about a serial- or lot-tracked line. It waits 1.5 seconds unless raised, 3 at most. For a burst of presses, the till asks **once, 600 ms after the last**, with the final quantity. The till sends you its id for the line (`line.line_ref`, stable while the sale stays on the till), its last allowed quantity (`qty_milli_answered`) and the new one (`qty_milli`), in thousandths; judge the new one:

   ```json
   {"verdict": "confirm", "question": "4 of iPad Air 64GB on one line. Has a manager agreed to more than 3?"}
   ```

   *allow* keeps the new quantity (values may go on the line, never on the sale); *confirm* beeps and asks; *refuse* shows your sentence. A refusal or a *No* puts back the **last allowed** quantity, never the one just before the change. **Pay**, **Hold**, **Save as quote**, a layaway plan, an order and an exchange's settle each ask about any line not yet allowed first, and wait. The till never asks about these (version 1):

   - a serial- or lot-tracked line, or a weighed line;
   - a return's quantities, or an order's change;
   - an offer's companion item;
   - a set, or a gift card.

   A sale put on *Hold*, parked or converted comes back rebuilt, each line at the quantity it arrives with. Offline, or when your answer never comes, the declared down answer applies. With `allow_and_flag`, iVendNext flags the change when the sale is paid online or synced. S20's *Handset count* is a worked service (`capture.on_qty`, on *iPad*): up to three on a line allowed, four or five asked about, more refused.

6. **What the cashier sees.**

   | Your answer | The till |
   |---|---|
   | scan · `allow` with values | a confirm sheet, then the item with your value on its line |
   | scan · `confirm` + `question` | a beep and the question; *No* leaves the item off |
   | scan · `refuse` + `reason` | *"This item can't be added"* and your sentence |
   | customer · `refuse` + `reason` | *"This customer can't be added"* and your sentence |
   | customer · `challenge` | a code field with your prompt; a wrong code: your reason and *"⟨n⟩ tries left."* |
   | a create without your recorded answer | the server refuses it with *"Check the customer's code first."*, and the till then asks you |
   | quantity change · `confirm` + `question` | a beep and the question; *No* puts back the last allowed quantity |
   | quantity change · `refuse` + `reason` | your sentence, and the last allowed quantity back on the line |
   | scan · `notice` + `message` | the item goes on; *"⟨label⟩: your sentence"* shows for 8 s (POS build 2.0.0.654 on) |

   On the till: the scan's confirmation ![warranty capture](../samples/s20_capture/screenshots/01_warranty_capture_sheet.png) and the line carrying the reference ![the line](../samples/s20_capture/screenshots/02_the_line_carries_the_reference.png); the code sheet for a new customer ![member code](../samples/s20_capture/screenshots/03_member_code_sheet.png), a wrong code ![wrong code](../samples/s20_capture/screenshots/04_a_wrong_code.png), and the customer created after the right one ![customer created](../samples/s20_capture/screenshots/05_customer_created_and_attached.png). On the phone: the capture sheet ![phone: warranty capture](../samples/s20_capture/screenshots/06_phone_warranty_capture_sheet.png) and the customer attached ![phone: customer attached](../samples/s20_capture/screenshots/07_phone_customer_attached.png).

6b. **Warn without stopping: `notice`** (POS build 2.0.0.654 on). `{"verdict": "notice", "message": "MILK-1: sell batch B-1102 first. It expires 2026-11-02."}` is *allow* plus a sentence. The item goes on (or the till creates the customer, or the customer stays on the sale, or the quantity stands) with no tap, and the till shows *"⟨label⟩: your sentence"* below its warnings for 8 seconds; under the camera, in the run's pause with *Got it*. Use it for what the cashier should know but need not answer: a shorter-dated batch in stock, points about to expire, a promotion one unit away. Something that must stop the cashier, such as a recall, is a *confirm* or a *refuse*. Bounds: the till's warning wins over your notice, in either order; a second notice replaces the first; the camera's pause names your label, not the item, so name the item in your sentence; the sentence is never logged. A notice is never a down answer, and offline you are not asked. **An older build refuses `notice`** as an unknown answer and applies your down answer (with `refuse` declared, the till blocks the item). Do not send it to a retailer before build 2.0.0.654. S23's *Warn of a shorter-dated batch* is a worked service ([`samples/s23_till_guard`](../samples/s23_till_guard/README.md)).

6c. **Point the cashier at your page** (POS version 2.1.0.669 on). A scan or customer-select service whose settings name a [partner page](partner_page.md) that the retailer placed on the till (`"page": "<that page subscription's ID>"`, its record name in iVendNext Desk, never its label) gets a button on each `notice` it sends, *Open ⟨the key's caption⟩*, which presses that page's key for the cashier once the item's pricing settles. Only beside a notice, never on *allow*, *confirm*, *refuse*, a challenge or a down answer; on the counter and the tablet, for an item added on the Sell screen or a customer put on the sale from its scan box. ⚠ Your package cannot name the page: the checker refuses it (*"A package cannot name a page in a capture's settings. The shop sets page after the install."*), because the retailer's install makes the ID. Your recipe tells the retailer to install both apps, place the page's key in POS Studio > Apps (from release 27.1.0 the install does it), then type the ID into `page` on the capture's settings in iVendNext Desk. iVendNext refuses a `page` on customer add or a quantity change when the subscription is saved. Another app's scan service may serve the same POS Profile: between two that allow an item, the first notice in `sequence` speaks, with its page. The rules in full: the [capture page](../contracts/pages/partner_capture.md), section 3, *A button that opens your page*; to keep Pay waiting until your page has done its work, pair it with a check (the [partner page](../contracts/pages/partner_page.md), *Holding Pay until the slot is booked*).

7. **When your service is down or slow.** On scan, `allow_and_flag` lets the line on and flags it; `refuse` keeps the item off. On customer add, `refuse` reads *"⟨label⟩ did not answer. The customer can't be added until it does."* The scan never fails because of you: a capture that cannot run applies your declared answer.

8. **Test it.** Unit-test the core and the service with calls signed the way iVendNext signs them (`samples/s20_capture/tests/`), and check every answer against the contract. Then scan and add a customer on a sandbox.

## Technical notes

### What was proven where

- **Screenshots** (our test bench, 2026-10-10, the iVendNext POS app `87812e141`, the kit's demo site *Demo Retail*; frames: the till's counter frame, 1440 wide, light mode, and the phone frame, a 390 × 844 phone viewport): the bench's handset item scanned; a new customer (*Nandi Zungu*, a made-up phone number) asked for the code the sample's stand-in gateway had sent, a wrong code first, then the right one (typed from the stand-in's file; it is in no picture). A real browser drove the till; the checks below drove its calls.

Proven on our test bench on 2026-10-08 (iVendNext POS app at `577a8d41`), **16 of 16** checks, over HTTPS, through the calls that the till makes as the cashier (`api.mpos_cart.scan`, `api.capture.customer_add`, `api.capture.verify`, `api.customer.quick_create`):

| Case | Result |
|---|---|
| Install | two services, one per event; each secret handed back once |
| A handset of the named groups scanned | the service's reference arrives as a value of the retailer's attribute (`{"transaction_item_attribute": "Warranty ref", "attribute_value": "WR-CED7D457F2"}`); the product hands it to the till in that shape |
| An item outside the groups | nobody is called, no log row |
| The service down · the capture itself failing | the scan still finds the item and the line goes on, flagged (`allow_and_flag`) |
| A new customer without a phone · with a barred phone | refused in the service's words |
| A new phone | challenged: *"Ask the customer for the 6-digit code we just sent."*, a code sent to that phone |
| A wrong code | refused, *two tries left* |
| The create before the right code | the server refuses it with *"Check the customer's code first."*, and makes no customer |
| The right code | *ok*, with the create's token |
| That token offered for **another name** | refused, and no customer of that name |
| The create with the token | the customer is created, name and phone as typed |
| The same phone again | challenged again (no phone skips the code) |
| Three wrong codes | the check ends; even the right code is then refused (*"This code check has ended. Add the customer again."*) |

The captured reference on a **booked** sale: the booked line carries the service's reference; every other sale as the baseline. With S20 left off, the line carries none.

Not run here: a quantity change or a notice on a till (both walked by the product on a POS train, counter, phone and tablet frames; S20's quantity service and S23's notice run in their laptop tests); a customer added offline (created at sync, flagged) and the receipt's contact after payment; a *confirm* or *refuse* on scan; the camera's pause.
