# S97: Stamp cards (`pp_stc`)

A retailer runs a stamp card on its own tills. A customer named on the sale gets a stamp for each 20.00 spent in one sale, or for each number of units of the goods the retailer chose. At the steps the retailer sets, the customer swaps stamps for a reward: half price on a cream, 10 off.

**The reward is a coupon the retailer makes itself,** so iVendNext works out every amount, taxes it and books it. The app only lets that coupon through, when the cashier enters it and again at **Checkout**, for a customer who holds the stamps.

**The app keeps no stamps.** It works a card out from the customer's own till sales and returns, each time somebody looks. So a return takes its stamps back by itself, a sale is never counted twice, and there is no figure that can drift.

| Where | What happens |
|---|---|
| **Stamp campaign**, in iVendNext Desk | the days to collect and the last day to swap, what one stamp takes, the goods that count, the tills and customer groups that take part, and the steps: a number of stamps, a coupon with its code, the reward in the customer's words. **Start**, **Pause** and **Resume** are under **Actions**. Its print is a sheet for the stores, with the codes |
| the campaign's **Check campaign** button | whether a coupon belongs to another campaign too, is not for one of its stores or ends too early, which rewards go past a store's discount limit and on what size of sale, and how the campaign goes: stamps given, rewards used, what they took off |
| the till's **Stamp card** key | the stamps the customer holds, what is left with a reward already on this sale, the rewards that is enough for with their codes, how many more the next one takes, and what this sale adds |
| the coupon box and **Checkout** | a reward's code is taken for a customer who holds its stamps, else refused in words that say what to do |
| after payment, and on the receipt | *+2 stamps. You hold 9.*, or *No stamps: no customer on this sale.* |
| **Stamp card**, in iVendNext Desk | one customer's stamps earned, swapped and held, with the sales they came from and what each till gave and took. The report **Stamp campaign results** has a line for each customer and till: filter it by campaign and till |
| the customer's page | the company and its stores, stamps held and what they are worth now, what earns one, what each reward still needs, in stamps and in money, or leaves, and both last days, in English, Arabic or Spanish. No name, no purchase and no code |

![A campaign's rewards: each a number of stamps, a coupon and the customer's words for it](screenshots/01_rewards.png)

![The Stamp card key at the till: 13 stamps, what they are enough for, and what the next reward still needs](screenshots/02_till_key.png)

![The customer's page on a phone: 13 stamps, what each reward leaves or still needs, and the last days](screenshots/03_customers_page.png)

**Industries:** Grocery, Pharmacy

**When to use it:** a campaign counts what one customer buys over weeks, and the reward is a price the retailer can already give with a coupon. For entries in a draw see S44; for a gift card after one big sale see S25; for a balance that is spent as money see S22.

**It needs release 27.1.0.** The manifest names the extension point `earn`, and a site on 26.12.0 refuses the whole install and keeps nothing of it.

## Start from it

```bash
ivn new acme_stamps --from s97
```

## What to change

What a partner usually changes:

- **What a sale gives:** `figure` and `card` in `stc.py`. Double stamps on a weekday, or a stamp for a visit, is a line there.
- **What a sale counts for:** `NOT_A_SALE` in `stc.py`, the till documents that sell nothing new.
- **How long a reward is held for one till:** `HOLD_S` in `stc.py`, two minutes.
- **The words:** the refusals, the key and the receipt's line stand together in `stc.py`; the page's in `service/page.js`.
- **When the service cannot be reached:** `down_answer` in `manifest.json`.
- **The names:** the record types in `manifest.json`; `STC_PREFIX` names them for the service.

More: the [recipe](../../recipes/stamp_cards.md).

**Who needs a licence:** a Desk user for whoever makes campaigns or opens a customer's card. Cashiers need nothing beyond their till. Customers need none.

**The customer sets, in this order:**

1. Make a coupon for each reward, with the campaign's stores and its last day to swap as *End Date*. Give the coupon the same *Name* as its *Coupon Code*, so the campaign's list reads as what the cashier types. Making a coupon starts with the administrator, who can give that right to whoever runs campaigns: *Create* and *Write* on **Coupon**, and *Read* on **Warehouse**, **Item Group** and **Item**, which the coupon's form looks up.
2. A coupon counts in the store's *Cumulative Discount Threshold (%)* in **Retail Setting** (15 as shipped, or the POS Profile's own). A reward that takes more than that off a sale asks for a manager. Raise it if a cashier should give rewards alone.
3. Give the role *Stamp card manager* to the people who run campaigns. A person with a role profile loses a role ticked by hand at the next save: give it in a second role profile.
4. Make a **Stamp campaign**, save it, press **Check campaign**, and choose **Start** under **Actions**. Print it for the stores.

What the app's role may do, and no more:

- on the record types the app adds, read a campaign, and read, make and write a card (`permissions` in `manifest.json`). It never writes a campaign, so nothing changes under the person who has it open;
- from `role_rights`, read POS Invoice, Coupon, POS Profile, Warehouse, Customer Group and Item Group.

The service asks for named fields only (`service/retailer.py` holds the whole list, and a test fails when a read names another). The site copies the customer's name, group, phone and e-mail onto the card for the retailer's own messages; the service never asks for the name, the phone or the e-mail, and saves a card with calls that send no record back.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s97_stamp_cards/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s97_stamp_cards/tests/canaries.py` (each rule that can fail, taken out one at a time).

## Try it at the till

- Make a coupon, 50% off one item group, and a campaign that starts today: 20 for one stamp, 2 stamps for the coupon. Choose **Start**.
- Sell 40.00 to a named customer. The screen after payment says *+2 stamps. You hold 2.*, and so does the receipt.
- Press **Stamp card**. Then enter the coupon's code on a new sale for the same customer, under 20.00: it is taken. Pay it. On a sale for another customer it is refused at once.
- Return the first sale, and press **Stamp card** again: *This customer has 2 stamps to make up.*
- Open the customer's **Stamp card** in Desk, read *Worked out from*, and open *Page link* on your phone.
- Close the till day when you are done.

## What it does not do

- It counts till sales only, and only for a customer named on the sale. Goods brought back without their sale, or credited in Desk, keep their stamps.
- A reward's code is like any coupon's. A till the check does not serve takes it with no stamps, and so does a till while the service cannot be reached: those sales are listed on *Sales to review*, and the card then reads below zero.
- Offline the till takes a coupon only when *Take Coupons Offline* is on in **Retail Setting**, and then a percentage alone.
- An order or a layaway plan earns, but the till says nothing after it: the key, the page and the card do.
- The till sends its key each line's item and quantity, no price and no coupon. So the key says what a stamp takes, not how many this sale will give, and counts a reward on the sale once the check has let it through.
- A save cannot refuse another campaign's coupon: a save rule compares fields of one record, or one field across records, never the lines of two. **Check campaign** says it, and where both campaigns run the tills refuse the coupon. Two campaigns with no till in common may share one: a reward takes stamps in the campaign of the till that gave it.
- The key counts a reward on the sale from the check's last answer. When the cashier has taken the coupon off again, it says what the stamps are enough for without it.
- *Stamp campaign results* and **Check campaign** add up the customers' cards. A card is worked out after each sale; a return shows at the customer's next look. A card last worked out before 0.2.0 has no line for a till yet: the button counts its stamps apart, and the report leaves it out.
- The app has no right on **Retail Setting**. The site copies the stores' discount limit onto each card it saves, so **Check campaign** says of which day the limit is.
- It sends no message. The retailer's administrator adds a notification on *Stamp card* with the site's own e-mail or SMS settings.

## Make it your own

Copy it with `ivn new`, give it your prefix, change what the section *What to change* names, and host it: [Copy one of our apps and adapt it](../../recipes/make_it_your_own.md). `STC_PREFIX` carries the prefix to the service and `STC_PAGE_URL` is where customers reach its page. A card holds nothing that cannot be worked out again, so a move to your copy moves the campaigns alone.

## Versions

### 0.2.2

- **Test connection says when the site refuses the app's key.** With no key, a withdrawn one, or a *Read* right taken away, a stamp coupon is flagged at the till, as *When the service is down* says, and **Stamp card** and **Check campaign** say it in words; the test still said *Passed*. It now reads the record types that a call there reads (`readable` in `service/app.py`), asked for a record that is not there, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a *Read* right. The test writes nothing, so a lost right to write does not show. Nothing else the service answers has changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 0.2.1

From the walks of 0.2.0 on a hosted site:

- **Check campaign** says when a coupon is not for a store that takes part, and when it ends before the last day for rewards. Until then the cashier heard it from the till.
- Where the key has no room for both, it says what each reward is and leaves out the last day for rewards, unless that is two weeks away or less.
- The sheet for the stores prints without the site's letterhead, which showed the record type's own name and the company the site had filled in. It says what to do when the till asks for a manager, and when the campaign was last changed.

### 0.2.0

- For the person who runs a campaign: after **Save** the form says that it is not running and what starts it; **Check campaign**; the coupon's code on the campaign; a sheet to print for the stores; the tills listed decide the company, which is asked for only when none is; an empty line under *Steps* is left out; what is held while it runs cannot be typed in.
- For the cashier: the key counts a reward already on the sale, names the next one in the customer's words and says what this sale adds.
- For the customer: the page names the company and the stores, shows amounts in their currency, and says what the stamps are worth now and what is still to spend.
- Two tills with no POS Terminal are told apart by their POS days, never by the cashier, whom release 27.1.0 sends only to an app that asks.
- The check reads the campaign side by side with its other first reads: one round of reads fewer.
- On your own server, set one more secret, `IVN_LOOK_SECRET`, for the button; without it the button alone does not answer. A site that updates is asked to agree to that service; the check, the key and the line after payment keep their entries.
- The service answers a site still on 0.1.0 too, with the new words on the key and the page: its customers then read the company and the stores there.
- A reward takes stamps only in a campaign of the till that gave it, so a campaign for each store may share one coupon.

### 0.1.1

- A check from a site on another continent takes about half the time it did, well inside the till's four seconds from Virginia to Germany: the service keeps its connections to the site open while it answers one call (`service/retailer.py`). The manifest and every answer are as they were.

### 0.1.0

- First version in the kit: the campaign and its workflow, the check that lets a reward's coupon through, the till's key, the line after payment, the card in Desk and the customer's page.
