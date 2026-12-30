<!-- Source: ivendnext/iVendNext_PWA docs/extending/partner_page.md @ b36471ac3a54, copied unchanged except the links: its one home is there; a defect here is a defect there: report it through the feedback forms (feedback/README.md in this repository), and we take it to the product's board. -->
# Partner page

**Contract:** [`partner_page.v1.schema.json`](../extension_contracts/partner_page.v1.schema.json)
· samples: [`samples/partner_page/`](../extension_contracts/samples/partner_page/)
· code: `business_logic/partner_page.py` (`validate_declaration`, `address_problem`, `sign_context`,
`submit`, `desk_context`), `business_logic/partner_point.py` (`validate_subscription`),
`business_logic/app_button.py` (`validate_result`, which judges the answer).

## 1. What it is and when it fires

Your own page, inside our frame: a delivery partner's order board in a sheet over the sale on the till
(counter and tablet), a console in Desk at `/app/partner-page/<page>`, a driver's run on their own phone at
`/delivery`, or a checklist on the Handheld. (A link that begins `/app/` works on
every release. A release that serves Desk at `/desk` sends it on to the same address under `/desk/` and keeps
its query.) Your page learns who is looking
at what from a **signed context** in its address, good for 15 minutes, and on the till your server may
**answer once** — a message, Sale Attribute rows, or both — which the cashier confirms like any till key.

It fires when the cashier presses the page's key on the till, when a Desk user opens the page (a link
or shortcut the shop adds, or a [Desk action's](desk_action.md) `open_page` answer), when a person signs in at
the page's short address, or when it is opened on the Handheld.

### People who never open the Desk

A driver, an installer or a manager doing one job on their own phone needs your page, not the Desk. Place the
page on Desk, name their role in `page_roles`, and give the page a **short address** (`page_route`, such as
`/delivery`). They sign in on the shop's own site and land on it. With several pages they land on a list, also at
`/app-pages`; a page with no short address opens at `/app-pages/<page>`.

**Who may open an app page:** anyone signed in who holds one of the page's roles. A person
outside the Desk also needs *Is Limited User* ticked on their login.

| The person | Opens it |
|---|---|
| a cashier on the till | as a till key, with no role needed |
| a Handheld user | on the Handheld, when the page is placed there and its version lists app pages |
| a Desk user | in Desk, or at its short address |
| a **Limited user**: opens app pages and never the Desk | at its short address |

The short address, the Handheld placement and *Is Limited User* come with release 27.1.0.

The shop makes a Limited user by giving the login your page's role and ticking **Is Limited User** on the User record.
A role your manifest names only for a page with a short address is created without Desk access, and a person with
no other role can never open the Desk. ⚠ A role an earlier version of your app already made keeps the Desk access
it was made with: the shop clears *Desk Access* on the role.

⚠ **A Limited user cannot pass the sign-in page's *Allow* step.** An app that signs its people in with
[OAuth](../../recipes/sign_in.md) is for Desk users. A page here needs no such step: the signed context already says who
is looking (`page_send_user`).

Make each page do one job, and let the role say who does it. The address is one word of 2 to 40 small letters, digits
or hyphens after the `/`; one address opens one page, and never one the shop's site already uses.

**Your capture service's notice can carry a button that opens this page.** A
[capture](partner_capture.md) service on scan or on customer select whose settings name this page
(`"page": "<this subscription>"`) gets a button on its notice, *Open ⟨the key's caption⟩*, on the counter
and the tablet, after an item is added on the Sell screen or a customer is put on the sale from its scan
box. A tap waits for the item's pricing, then presses this page's key: the same press, the same context,
the same answer and confirm sheet, and the same log. Your page cannot tell the button from the key, and
the till never opens the page by itself. With no key
on the band there is no button. Where it is drawn and what a tap does: [capture](partner_capture.md),
section 3, *A button that opens your page*.

## 2. Version

Version 1: the context carries `"v": 1`.

## 3. What is declared, what the page receives, what you answer

**The declaration** — a **Retail Extension Subscription** of extension point `page`: your page's address
(HTTPS; its host is the only one we frame, never the shop's own), a secret, where it opens (*Till key*,
*Desk page*, *Till key and Desk page*, or *Handheld page*), who may open it in Desk or on the Handheld (roles;
none named means every Desk user, or every Handheld user for a Handheld page; the read check on a named record
always holds), its short address (a page placed on Desk), whether the signed-in
user's id and the sale are sent, what the page may answer on the till (`message`, `sale_attributes`, or
nothing: a board of your own, whose key then opens on an empty basket too), its
height on the counter (40 to 100 percent: a figure outside that is held to the nearest), and optionally the POS Profiles whose tills may open it — ⚠ a
page limited to POS Profiles never opens in Desk, at a short address or on the Handheld, nor from a Desk action's `open_page`. On the
till the page is a key like any app key. From 27.1.0 an app's install switches it on, on the counter and the tablet of
every POS Profile with a till theme, just before the till's last key, and its uninstall takes it off; an update never
switches back on a key the shop took off. A page made by hand, or installed before 27.1.0, is switched on in **POS Studio → Apps**. The phone
places no app keys.

**What the page receives** rides the URL fragment, never the query, so it reaches no server log and no
`Referer`: `…/board#ctx=<payload>.<signature>`, both parts base64url without padding. The payload:

```json
{"v": 1, "page": "8a1f0c2d3e", "nonce": "0123456789abcdef0123456789abcdef",
 "iat": 1759845600, "exp": 1759846500, "lang": "en",
 "theme": {"mode": "light", "vars": {"--ivn-accent": "#0b6bcb", "--ivn-radius": "8px"}},
 "store": "Main Store - AC", "pos_profile": "Counter 1",
 "sale": {"sale_ref": "…", "store": "…", "pos_profile": "…", "company": "…", "currency": "AED",
          "operator": "cashier@shop.example", "customer": null, "lines": [ … ]},
 "user": "cashier@shop.example"}
```

- On the till: `store`, `pos_profile`, and `sale` (the [remote till key's](remote_till_key.md) moneyless
  picture, and each planned line's `delivery_date`, below) when declared. In Desk: `doctype` and `name` when opened for a record. At its short address: nothing
  of the kind, the person opened the page itself. On the Handheld: `store`, the store the person chose there, and no
  `pos_profile`. `user` when declared.
- **`delivery_date`**, on a line of `sale.lines`: the day that line is handed over, `YYYY-MM-DD`, where the
  cashier has planned it on the till (a delivery, or a collection at the store). Open your slot page on that
  day. A line that goes home now has none, nor has a sale whose plan the cashier only looked at. When the
  items change after the day was set, the till may drop the plan: the lines then carry no day until the cashier
  plans them again. It comes on a partner's page only, never to a remote till key. ⚠ Added after version 1 first shipped (release 27.1.0): a server that
  validates the context against an older copy of this contract refuses it until it takes this copy.
- **Your duties:** send the fragment to your own server; there, recompute HMAC-SHA256 of the decoded
  payload bytes with the secret and compare in constant time, and refuse an `exp` in the past. A page
  reloaded inside its time opens again; iVendNext takes one answer.
- **The frame:** `sandbox="allow-scripts allow-forms allow-same-origin"`, `referrerpolicy="no-referrer"`,
  `allow=""`. Outside the Desk (a short address) `allow-top-navigation-to-custom-protocols` is added, so a tap on a
  `tel:` link dials. Your page keeps its own origin, so it cannot read ours; it cannot navigate the top window or
  open pop-ups. `/pos` sends `frame-src 'self' <your origin>` while your page is placed on a till. Let the
  shop frame you (`frame-ancestors` / `X-Frame-Options`), and never redirect to another origin.
- **Your address:** declare the FOLDER your pages live under (`https://partner.example/pos/`): Desk opens
  only an address on the same origin at or below it, with no `.` or `..` segment. One Desk page per
  address: a link under two declared addresses goes to the deeper one, and two pages declared at the
  same address share its links (the first in the subscriptions' sequence order takes them).

**Answering (till only).** Your SERVER posts `{"ctx_nonce": "<nonce>", "result": {…}}` to
`/api/method/ivendnext_mpos.api.page.submit`, signed like every extension point's call:
`X-iVendNext-Timestamp` (Unix seconds, within 300 seconds of ours) and `X-iVendNext-Signature` = base64
HMAC-SHA256 of `<timestamp>.<raw body>`. `result` is judged exactly as a [remote till key's
answer](remote_till_key.md#3-what-is-sent-and-what-you-answer): only the kinds the page may answer, one
bad part refuses the whole. One answer per nonce. **Then** your page posts `{"type": "ivendnext:done"}`
to its parent; the till hears it only from your frame on your origin, closes the sheet, picks the answer
up and shows its confirm sheet. A page that answers nothing (a board of your own) submits nothing; it may
post `done` to close itself, or leave the sheet to the cashier, and the till says nothing either way. Pressed
on an empty basket, its context carries an empty `sale_ref` and no lines.

## 4. Every refusal, in the product's words

**Your server's answer** (`api/page.submit`):

- *"The answer must be a JSON object of exactly ctx_nonce and result."*
- *"This page is closed, or its time ran out. Nothing was added to the sale."* (an unknown or expired
  context, or one the cashier closed)
- *"The answer's signature does not match."* (a wrong secret, or a timestamp more than 300 seconds off)
- *"This page is switched off. Nothing was added to the sale."*
- *"This page has already answered."*
- *"This answer cannot be used: ⟨why⟩"* — the reason is one of the [remote till key's](remote_till_key.md#4-every-refusal-in-the-products-words).
  A refused answer may be corrected and sent again while the context lives.

**On the till:** *"Add an item to the sale first, then press this button."* (a page that may answer
something; one that answers nothing opens on an empty basket too) · *"This button's app is not
available right now. Nothing was added to the sale."* · *"This button is not switched on for this till.
Nothing was added to the sale."* · *"The sale changed. Nothing was added. Press the button again."* (the
sale changed while the confirm sheet was open) · *"⟨label⟩ did not send an answer. Nothing was added to
the sale."* (your page posted `ivendnext:done` before your server's answer was stored: the pick-up closes
the context, so ⚠ post `done` only after `submit` returned `{"ok": 1}`) · *"⟨label⟩ could not be checked.
Nothing was added to the sale."* (the pick-up itself failed) · a page that has not loaded in 10 seconds:
*"⟨label⟩ isn't answering."* under the title, with Close; the words go if the page then loads.

**The cursor:** once your page has loaded the till puts the cursor in it, so a scan goes into the box your page
focuses. Focus that box in your script (`box.focus()`): a browser ignores the `autofocus` attribute in a frame. The till
hears no key pressed there, so an Enter never closes your page, and neither does Escape unless you post
`ivendnext:done` on it (on a page that answers, the cashier then reads that no answer was sent).

**In Desk:** *"Your role can't open this page. Ask your administrator to add your role to the
page's Retail Extension Subscription, under Who may open the page."* (the user holds none of the page's roles) · *"This page is switched off, waiting for consent on its
subscription, or gone."* (switched off, deleted, not placed on Desk, limited to POS Profiles, or its consent or
address no longer holds) · *"You can't
open this page for that record."* (no read right on the record named) · *"This address is not the partner
page's own."* · *"This page cannot be opened right now."* · *"⟨label⟩ isn't answering."*, over your page, when it
has not loaded in 10 seconds.

**At its short address:** the same, and *"Your login is not set up for app pages yet. Ask your administrator to tick
Is Limited User on your user record."* (a person with neither the Desk nor the tick) · *"The page did not open. Check
the signal, then try again."* · *"⟨label⟩ isn't answering."*, with *Try again*, when it has not loaded in 10
seconds · *"No app page is open to you yet. Ask your administrator."* (the list, with none)

**On the Handheld:** the same as in Desk, and *"Choose your store on the Handheld first."*

**Finding the page in Desk:** the page's *Retail Extension Subscription* record has an *Open the page* button
when the page is placed on Desk, and `/app/partner-page` with no page lists, by label, every Desk page the
user may open now (switched on, for every store, a role they hold). From 27.1.0 Desk's search finds each of those
pages by its label; where two share a label, one also shows its partner's name. From 27.1.0 a page an app
installed is also a row under the app's name in the Retail menu, and in its box on *Installed Apps*. The row
opens the page with no record named.

**When the declaration is saved:**

- *"The label must be 1 to 40 characters."* · *"Choose where the page opens."* · *"Only a partner
  service address can answer this extension point."* (any transport but `remote`)
- *"The address cannot be used."* followed by one of: *"It must be an HTTPS address of at most 500
  characters."* · *"It is not an address."* · *"It must start with https:// and name a host."* · *"It must
  not carry a user name, a password or a # part."* · *"It must not contain spaces or control
  characters."* · *"Write its host in plain letters (a name in another script in its xn-- form)."* · *"Its
  path must not contain . or .. parts, a backslash, ; or an encoded / or %."* · *"A partner page cannot be
  on this site's own address."*
- *"Write the short address as / and 2 to 40 small letters, digits or hyphens, such as /delivery."* · *"The short
  address ⟨address⟩ already opens ⟨label⟩. Choose another one."* · *"The short address ⟨address⟩ is already a page on
  this site. Choose another one."* (an install refuses these before it makes anything)
- *"The time to answer must be more than 0 and at most 10 seconds."* · *"When the service is down, this
  extension point can only: refuse."* · *"The extension point's settings must be a JSON object."*

**In POS Studio → Apps:** *"Its record name is not one the till can use."* · *"It is switched off on its
record."* · *"The customer's consent is not recorded, or its address is not one this till can open."*

## 5. Consent, and when your page is down

The consent text is built from the declaration, word for word, from these parts:

> What the page receives in its address each time it opens, signed with the secret: the page's id, a
> one-time number, when it was made and when it runs out, the screen's language and its colours.

then *"On the till: the store and the POS Profile."* (with the sale, the sale's fields in words, the day a
line is handed over among them; a consent given before that word is carried over by the update) when it
opens on the till, *"In Desk: the record type and name the page is opened for."* when it opens in Desk,
*"On the Handheld: the store."* when it opens there,
*"The signed-in user's id (personal data)."* when the user is sent, and always *"No price, total or
payment is sent."* Changing the address or any of those choices clears the consent until a System Manager
ticks it again.

**Down:** the one down answer is `refuse`. A page that does not load in 10 seconds shows *"⟨label⟩ isn't
answering."* with Close; nothing is added to the sale.

## 6. Offline

Online only: the key is dimmed while the till is offline.

## 7. Money and limits

**No money touch.** The context carries no price, and no answer kind carries money.

Limits: label 40 · height 40 to 100 percent · a context lives 15 minutes · one answer per nonce ·
your answer's timestamp within 300 seconds · the answer's message and Sale Attribute caps are the
[remote till key's](remote_till_key.md#7-money-and-limits).

## 8. Worked examples

**A delivery board on the till.** Declared *Till key*, sending the sale, answering `sale_attributes`. The
cashier presses *Deliveries*; your board shows the basket, the cashier books a courier slot, and your
server posts `{"ctx_nonce": "…", "result": {"sale_attributes": [{"sale_attribute": "Delivery Order",
"attribute_value": "TB-88123"}]}}`. Your page posts `{"type": "ivendnext:done"}`; the cashier confirms and
the sale carries the order number.

**Holding Pay until the slot is booked.** A page never holds a payment: no notice at Pay carries the
button, the cashier can close the page, and it answers once. Holding is the
[check before payment's](partner_check.md) job, enforced on the server before any money. The three
together:
1. The check refuses with its reason: *"Book the delivery slot first: press Deliveries."*
2. The cashier presses the key; the board books the slot and answers a *Delivery Order* sale detail.
3. The next Pay asks the check again, and **the check confirms the booking reference it finds in that sale
   detail against your own records** — the booking exists, is live, and is for this store and these items.

⛔ **The sale detail's presence proves nothing.** A cashier can type any active sale detail, so a check that
only looks for *Delivery Order* on the sale passes with no slot booked. Only the reference, verified in your
records, proves the booking. ⚠ **Never key on `sale_ref` alone:** a held, parked or converted sale gets a
new `sale_ref` when it comes back, while its sale details come back with it — a check keyed on `sale_ref`
would refuse the resumed sale, and you would book a second slot.

Where this does not hold: **offline** the remote check is not called — its declared down answer applies,
and the synced sale is flagged in *Sales to review*, never refused. An **order** or a **layaway plan** is
checked once, at placement (its deliveries and the plan's pickup go on that answer), so the booking must be
in place before the order is placed.

**A driver's run on a phone.** Declared *Desk page*, for the role *ACME DLV Driver*, with the short address
`/delivery` and the user sent. The shop gives each driver a login with that role and ticks *Is Limited User*. The driver
signs in on their phone and lands on your page; your server reads `user` from the context and shows that driver's
stops.

**A console in Desk for a record.** Declared *Desk page* at `https://partner.example/console/`, for the
role *Stock Manager*. A Desk user opens `/app/partner-page/<page>?doctype=Sales%20Order&name=SO-0042`;
the server checks the role and the user's read right on SO-0042 before it signs anything, and your
console receives `doctype` and `name` in its context. In Desk there is no answer: your console works
through your own API calls.

## 9. Telling an AI assistant

> Build a page for iVendNext POS's partner page extension point, version 1. The contract is
> `partner_page.v1.schema.json`: `$defs/context` is the payload of the `#ctx=<payload>.<signature>`
> fragment (base64url, HMAC-SHA256 over the payload bytes with the shared secret), `$defs/submit` is the
> signed body your server posts to `/api/method/ivendnext_mpos.api.page.submit`, `$defs/declaration` the
> Retail Extension Subscription. Verify the context on your server, refuse an expired one, never read the context in the browser's storage or query; if the page answers, answer once,
> then post `{"type": "ivendnext:done"}` to the parent window.
