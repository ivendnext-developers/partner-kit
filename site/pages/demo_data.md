# Demo data for your sandbox

A sandbox given to a developer starts empty: no company, no store, no item. You choose what goes on it. A **demo pack** is one made-up retail chain, ready to sell: its company, stores, tills, people, catalog with photos, stock, customers and a few past sales. Load one pack, or several side by side (Electronics and phones, Pharmacy and Learn to plan each need a separate sandbox). Reset a pack before a demo, or take it off again. Each pack is in a separate company, and a pack never touches your companies, items, users and apps.

**An owner's sandbox arrives loaded.** The sandbox that a partner's owner (a person who manages the partner company's people) receives on the partner portal, the website where partners work with us, has Multi-category retail loaded about four minutes after the approval. **Your sandbox** on the portal home says *Getting your demo chain ready*, then *Ready to sell*. It then shows the manager's and cashiers' logins, each with its role and till ID, above the administrator's login, until an owner presses **I have saved it**. **Show its logins** on the pack shows them again, to an owner or a developer.

Demo packs are for the sandboxes we give out. **My sites** does not offer a pack on a site you added yourself, such as a customer's test site, because made-up sales do not belong in a customer's books.

## Load, reset, refresh, remove

![Demo data on a sandbox: Multi-category retail loaded, with Reset, Refresh, Remove and Show its logins, and the next pack below it](demo_data_packs.png)

On **My sites**, press **Demo data** on your sandbox. In a terminal, use `ivn demo`. A partner's owner finds the same packs under **Demo data** on the partner portal home's **Your sandbox**, with **Load**, **Reset**, **Remove** and **Show its logins** (**Refresh** is for a developer's vertical apps, on **My sites**). So an owner or a developer can reset a pack before a demo, remove it or load another (Electronics and phones, Pharmacy or Learn to plan only after you remove the others).

| You want to | On My sites · in a terminal |
|---|---|
| See the packs, and which are on your sandbox | **Demo data** · `ivn demo` |
| Load a pack | **Load** · `ivn demo load multi-category` |
| Put it back to the start of its demo script | **Reset** · `ivn demo reset multi-category` |
| Fill the fields of the vertical apps installed now | **Refresh** · `ivn demo refresh multi-category` |
| Take it off the site | **Remove** · `ivn demo remove multi-category` |
| See its logins again | **Show its logins** · `ivn demo logins multi-category` |

`ivn demo` acts on your default site; `--site` names another by its address or its label.

**Load** takes a few minutes (about four for Multi-category retail) and runs on our side. You can leave the page and come back, and `ivn demo` follows a load that is still running. The screen shows the stage it has reached (*Stores*, *Catalogue*, *Stock*, *People*, *Past sales*, *Checking*), with the pack's notes under **Details**. It then shows the pack's logins: each person's till ID and password.

![A load running: the stages Stores, Catalogue, Stock and People listed while the pack loads, and the line that says you can leave the page and come back](demo_data_load_running.png)

![The finished load: the stages from Stores to Checking, the line saying everything the pack promises is in place, and the logins with each person's till ID, role and user. The picture hides the passwords; the screen shows them](demo_data_logins.png)

**Then sell.** Open the till: your sandbox's address followed by `/pos`. The till asks for an *Associate ID* and an *Associate PIN*, and a pack's people have no PIN. So tap **Use your password instead** and sign in as `cashier1` with that password. Open a day (`Till-1` asks for a counted float) and ring a sale. If a load stops, the pack says so in red with what to do next: **Load** carries on where it stopped and makes only what is missing. A pack that stopped after making its company reads **Partly loaded**, and **Remove** takes it off.

**Reset** closes any till day left open on the pack's tills, tops its stock up, and puts its prices and card balances back. The sales you rang stay in the books.

**Refresh** is for vertical apps, the App library apps made for one industry. See *Trying one vertical app after another* below.

**Remove** deletes the pack's company with everything in it, and cannot be undone: its stores, tills, stock, items, customers and logins, and every sale rung in that company, yours included. It takes a few minutes (each pack's section below says how long). The screen shows nothing new until it ends, so wait: it has not stopped. The page asks you once before it starts; `ivn demo remove` does not ask. Remove puts back any setting the pack changed. Your company, items, users and apps stay as they are.

A site works on one pack at a time. While one runs, the buttons wait.

**Sandboxes before 24 November 2026:** a sandbox you were given before that date already has a *Demo Retail*, made the earlier way with a smaller catalog. It shows as Multi-category retail, and it keeps working as it did. To get the pack described here, **Remove** it, then **Load**.

## Multi-category retail

**Start with this one.** It is one department-store chain, **Demo Retail**, whose catalog has a department for each retail industry. It gives every app something to work on, whatever the app is for.

| Part | What it has |
|---|---|
| Company | **Demo Retail**: a US chain in US dollars. Prices exclude sales tax, and 8% is added at checkout |
| Stores | **Demo Retail — Store 1, Store 2, Store 3**. Each has separate stock and one till profile, which serves the phone, the counter till and the tablet alike |
| Tills | two per store. `Till-1` has a cash drawer: it asks for a counted float when the day opens and a count when it closes. `Term-2` has none, so you can try both |
| Catalog | about 230 items in ten departments: Apparel and footwear, Grocery and supermarket, Electronics and phones, Hardware and DIY, Beauty and cosmetics, Liquor and wine, Optical, Thrift and resale, Travel retail, Distribution. Each item has a barcode, a price, a cost and stock in every store; most have a photo |
| Price list | **Demo Retail Price List** |
| Promotion | **DEMO-10-OFF**: 10% off the sale, in every store, switched on |
| Customers | a walk-in customer and two members of the loyalty program, **Demo VIP Customer** (with 500 points) and **Demo Repeat Customer** |
| Cards | a gift card with $100 on it (`DEMO-GC-0001`) and a store credit of $50 (`DEMO-SC-0001`) |
| History | two past purchases by the VIP customer, so returns and reports have something to read |

**Its people.** The logins show on the screen when the load ends, and under **Show its logins** afterwards.

| Who | Till ID | Sign-in in Desk | What for |
|---|---|---|---|
| Store manager | `manager` | `manager@demo-retail.example` | a manager's work at the till: approvals, returns, closing the day |
| Cashier 1 | `cashier1` | `cashier1@demo-retail.example` | selling at the till, in any of the three stores |
| Cashier 2 | `cashier2` | `cashier2@demo-retail.example` | the same |

Each person signs in at the till with their till ID and the password the screen showed. Your administrator login came with the sandbox and is not part of a pack.

Every item is returnable for 30 days, and Cash pays refunds in every store. Load takes about 4 minutes; Remove about 5 minutes.

### Trying one vertical app after another

A vertical app adds fields to items and item groups: the age a buyer must be, a duty-free allowance, a bottle's strength. Multi-category retail knows the values for seven of iVendNext's apps, and **Refresh** writes them on the department each app serves:

| App | Department | What Refresh fills |
|---|---|---|
| Age-restricted sales | Liquor and wine | the age a buyer must be: 21 |
| Duty-free allowance | Travel retail | the allowance, 4 litres a passenger, and what each bottle counts as |
| Liquor excise returns | Liquor and wine | each item's millilitres and strength |
| Glasses and lenses | Optical | the contact-lens mark on each box of contact lenses, the app's settings, and one prescription in date for **Demo VIP Customer** |
| Bin locations | Hardware and DIY | each store's shop-floor location, and each hardware item in its aisle and bin |
| Expiry and recall | Grocery and supermarket | the app's settings, copied from the grocery chain's settings |
| Consignment payouts | Thrift and resale | three consignors and the five pieces they consigned |

So you can install one app, press **Refresh**, try it at the till, uninstall it, install another, press **Refresh** again, and keep the same stores, tills and people throughout. Refresh skips a field whose app is not installed, and says so in one line. Load and Reset run Refresh too.

If an app that checks every sale is already installed when you load a pack, the pack leaves its past sales out and says so, because a past sale cannot go through a till. Electronics and phones asks you to uninstall the app first. An installed app's check then runs at the till as it would for a retailer. With the duty-free app installed, the till asks for a boarding pass in **Sale details** before it takes payment: [the duty-free recipe](../../recipes/duty_free_allowance.md) says how a pass is read.

Your app carries your field names, which a pack cannot know. Fill those fields yourself: the departments, items and stock are there for that.

## Travel retail

**Corvane Travel Retail** is an airport chain at New York's JFK. Use it to test a duty-free allowance or an age check.

| Part | What it has |
|---|---|
| Company | **Corvane Travel Retail**: US dollars |
| Stores | a duty-free store airside, where nothing is taxed, and a store landside at New York City's 8.875%; a bonded warehouse and a returns room |
| Tills | two airside, one landside |
| Catalog | 60 items in eight groups, from spirits, wine and tobacco to fragrance, confectionery and travel essentials, with photos |
| Money | euro and sterling cash at the airside tills, with change given in dollars |
| Customers | a walk-in customer and three members of Corvane Rewards |
| History | eight sales in the week before the load |

Its five people (two cashiers, a store manager, a stock officer and an owner) show with their till IDs and passwords when the load ends, and under **Show its logins** afterwards.

With **Duty-free allowance** and **Age-restricted sales** installed, **Refresh** fills each group's allowance and age and what each item counts as.

Beside another company on the same site, Travel retail does not change the site's settings: the site's default company, clock, number and date formats stay as they are. Load takes about 3 minutes; Remove about 3 minutes.

## Electronics and phones

**Voltmere Electronics & Mobile** is a US chain that sells phones and laptops by serial number.

| Part | What it has |
|---|---|
| Company | **Voltmere Electronics & Mobile**: US dollars |
| Stores | Houston, at Texas's 8.25%, and Queens, at New York City's 8.875%; a warehouse in Dallas that takes goods in, and a repairs and returns room |
| Tills | two in each selling store: `Till-1` with a cash drawer, `Term-2` without |
| Catalog | 54 items, 22 of them tracked by serial number or IMEI: phones, laptops, tablets, TVs, wearables, audio and accessories, protection plans, and a phone-and-plan set |
| Stock | by named serial number: received at the warehouse and moved to the stores by serial |
| Customers | a walk-in customer and four members of VME Rewards, one with a gift card |
| Orders | four pickup orders waiting, two at each store |
| History | earlier sales, so a return by serial number has a sale to find |

Its six people (a cashier in each store, a store manager, a stock clerk, someone at the repair counter and an owner) show with their till IDs and passwords when the load ends, and under **Show its logins** afterwards.

**A sandbox to itself:** Electronics and phones loads only on a sandbox with no other company, because its pickup and store-to-store orders need two site-wide settings. Choose it instead of Multi-category retail, or **Remove** the other pack first. The screen says so when another company is there. Load takes about 4 minutes; Remove about 2 minutes.

## Industry chains

Each chain below is a separate pack, and you load it the same way. Its people sign in at the till with the till ID and the password the screen shows when the load ends. A person who works only in Desk signs in there with the address in the table.

Sometimes you load a chain beside another chain whose people already have one of its till IDs. That ID then gets the chain's prefix (`lmk.` for Grocery, `hrh.` Hardware, `ehw.` Liquor, `snw.` Beauty, `wfo.` Optical, `llt.` Thrift, `cws.` Distribution), and the logins on the screen show the IDs to use. On a sandbox whose license is full, a second till or a login waits, and the load says who and what to free.

A chain's apps come from the App library. Install them after the load, then press **Refresh**, and the pack fills their fields. Learn to plan is different: install its apps before the load. Optical and Thrift and resale do not share a sandbox. Thrift's price labels start with 29, as Optical's barcodes do, so whichever pack loads second stops and says so. Remove one, then load the other.

## Fashion and footwear

Ashgrove & Vane is a fashion and footwear chain with stores in New York (SoHo), Jersey City and Austin, and a chain warehouse. The pack has about 40 styles sold by size and color, tax per state with New York's clothing band, six offers, a members' club, a gift card and six pickup orders ready to collect.

| Who | Till ID | Sign-in in Desk | Role |
|---|---|---|---|
| Jordan Pell | `jordan` | `jordan.pell@ashgrove-vane.example` | Store associate, New York (SoHo) |
| Sasha Brandt | `sasha` | `sasha.brandt@ashgrove-vane.example` | Store associate, Jersey City |
| Wren Castellano | `wren` | `wren.castellano@ashgrove-vane.example` | Store associate, Austin |
| Camille Dray | `camille` | `camille.dray@ashgrove-vane.example` | Store manager, all three stores |
| Ravi Oduya | `ravi` | `ravi.oduya@ashgrove-vane.example` | Stock officer, chain warehouse (Desk and Handheld) |
| Imogen Harte | `imogen` | `imogen.harte@ashgrove-vane.example` | Back office, Desk |
| Everett Lowry | `everett` | `everett.lowry@ashgrove-vane.example` | Owner, Desk |

Its apps: alterations, sell-through by size, click and collect, refund rules, checkout limits. Load takes about 20 minutes; Remove 7 to 8 minutes.

## Grocery and supermarkets

Larkmoor Market is a supermarket chain with stores in Austin and San Antonio, Texas, and a distribution center. The pack has 76 grocery items, produce and deli sold by weight, meat and deli packs rung from their scale labels, dated lots with a recall and near-date stock, Texas sales tax with food exempt, member prices and points, a gift card, two offers, a coupon and two pickup orders.

| Who | Till ID | Sign-in in Desk | Role |
|---|---|---|---|
| Teresa Villanueva | `austin.cashier` | `austin.cashier@larkmoor.example` | Cashier, Austin |
| Marcus Delgado | `sanantonio.cashier` | `sanantonio.cashier@larkmoor.example` | Cashier, San Antonio |
| Rosa Hargrove | `deli.clerk` | `deli.clerk@larkmoor.example` | Deli clerk, both stores |
| Colleen Ostrander | `store.manager` | `store.manager@larkmoor.example` | Store manager, both stores |
| Felix Tran | `stock.officer` | `stock.officer@larkmoor.example` | Receiver and stock officer, Desk and Handheld |
| Naomi Achterberg | `head.office` | `head.office@larkmoor.example` | Head office, Desk |
| Gideon Farrow | `owner` | `owner@larkmoor.example` | Owner, Desk |

Its apps: expiry and recall, expiry markdown, age check, coupon rules, click and collect, bin locations, price-checker kiosk. Load takes about 10 minutes; Remove about 3 minutes.

## Hardware and DIY

Halden & Rowe Hardware is a hardware and DIY chain with stores in Columbus and Atlanta, each with a shop floor and a trade counter. The pack has 48 items sold by the piece, box, case, foot and pound, with a deck kit, a propane deposit, trade prices, two contractors on account and their orders.

| Who | Till ID | Sign-in in Desk | Role |
|---|---|---|---|
| Jolene Marsh | `jolene` | `jolene.marsh@halden-rowe.example` | Floor cashier, Columbus |
| Darnell Whitfield | `darnell` | `darnell.whitfield@halden-rowe.example` | Floor cashier, Atlanta |
| Nadia Ferreira | `nadia` | `nadia.ferreira@halden-rowe.example` | Trade counter clerk, Columbus |
| Walt Ostrander | `walt` | `walt.ostrander@halden-rowe.example` | Store manager, both stores |
| Ines Kowalczyk | `ines` | `ines.kowalczyk@halden-rowe.example` | Stock and back office (Desk and Handheld) |
| Rafferty Dunmore | `rafferty` | `rafferty.dunmore@halden-rowe.example` | Owner, Desk |

Its apps: required sale details, bin locations, price-checker kiosk. Load takes 2 to 3 minutes; Remove about 3 minutes.

## Liquor and wine

Elmhaven Wine & Spirits is a wine and spirits chain with stores in Hartford and New Haven, Connecticut, and a chain warehouse. The pack has 60 items (wines, beers, spirits, ciders, mixers and gifts) sold by the bottle, can, pack and case, 6.35% sales tax with the 10-cent bottle deposit, dated beer lots near their date, a mixed case of any six wines, a wine club price list with points, an under-21 customer for the age check, a gift card and two pickup orders.

| Who | Till ID | Sign-in in Desk | Role |
|---|---|---|---|
| Lena Marchetti | `hartford.cashier` | `hartford.cashier@elmhaven.example` | Cashier, Hartford |
| Jordan Okafor | `newhaven.cashier` | `newhaven.cashier@elmhaven.example` | Cashier, New Haven |
| Renee Calloway | `store.manager` | `store.manager@elmhaven.example` | Store manager, both stores |
| Owen Pruitt | `stock.officer` | `stock.officer@elmhaven.example` | Stock officer, Desk and Handheld |

Its apps: age check, expiry markdown, excise, click and collect. Load takes about 6 minutes; Remove about 3 minutes.

## Beauty and cosmetics

Sorrel & Wren is a beauty and cosmetics chain with stores in New York (Upper West Side), Jersey City and Philadelphia, and a returns warehouse. The pack has 42 items with foundation, lipstick and nail shades, dated lots (one near its date, one expired, one recalled), gift sets, free samples, brow shaping and a makeover, tax per store with New York's rate on services and tampons exempt, a lipstick buy-one-get-one, gifts with purchase, a spend slab, a birthday offer and a first-purchase coupon, members with points, a gift card and six click-and-collect orders.

| Who | Till ID | Sign-in in Desk | Role |
|---|---|---|---|
| Noelle Ardent | `noelle` | `noelle.ardent@sorrel-wren.example` | Beauty advisor, New York |
| Tamsin Okoro | `tamsin` | `tamsin.okoro@sorrel-wren.example` | Beauty advisor, Jersey City |
| Delphine Hartwell | `delphine` | `delphine.hartwell@sorrel-wren.example` | Beauty advisor, Philadelphia |
| Corin Beaumont | `corin` | `corin.beaumont@sorrel-wren.example` | Cashier, all three stores |
| Maren Lockhart | `maren` | `maren.lockhart@sorrel-wren.example` | Store manager, all three stores |
| Felix Oyelaran | `felix` | `felix.oyelaran@sorrel-wren.example` | Stock officer, Desk and Handheld |
| Ingrid Vasquez-Hale | `ingrid` | `ingrid.vasquez-hale@sorrel-wren.example` | Back office, Desk |
| Roland Ashby-Pike | `roland` | `roland.ashby-pike@sorrel-wren.example` | Owner, Desk |

Its apps: gift card on spend, expiry markdown, post-sale feedback, one-time code check, unit codes at the scan, loyalty, coupon rules, click and collect. Load takes about 6 minutes; Remove about 3 minutes.

## Optical

Wrenfield Optical is an optical chain with stores in Austin and New York, and an optical lab. The pack has eye exams, frames by color and size, prescription and contact lenses, sunglasses and lens care, sales tax per state with corrective eyewear exempt, an FSA/HSA card tender and six patients. Install Third-party payer from the App library and press Refresh for a vision plan, its two members and the plan's tender at each counter.

| Who | Till ID | Sign-in in Desk | Role |
|---|---|---|---|
| Brooke Tanaka | `btanaka` | `brooke.tanaka@wrenfield.example` | Optician, Austin |
| Ravi Menon | `rmenon` | `ravi.menon@wrenfield.example` | Optician, New York |
| Camille Dubois | `cdubois` | `camille.dubois@wrenfield.example` | Store manager, both stores |
| Dr. Naomi Castellanos, OD | `ncastellanos` | `naomi.castellanos@wrenfield.example` | Optometrist, Austin |
| Dr. Julian Weiss, OD | `jweiss` | `julian.weiss@wrenfield.example` | Optometrist, New York |
| Owen Pritchard | `opritchard` | `owen.pritchard@wrenfield.example` | Claims clerk, both stores |
| Rosalind Achebe | `rachebe` | `rosalind.achebe@wrenfield.example` | Owner, both stores |

Its apps: glasses and lenses, third-party payer. Load takes about 4 minutes; Remove about 4 minutes.

## Thrift and resale

Larkspur Lane Thrift is a thrift and resale chain with stores in Columbus and Dayton, Ohio, and a center that sorts donations. The pack has donated goods in eight departments, each in five tag colors (40 items) rung from their price labels, with one color at half price each week, 12 one-off pieces priced at the till (five of them consigned), sales tax per county, members' points, a gift card, store-credit returns and two earlier sales to return. Install its apps from the App library and press Refresh for the donations, the consignors and the thank-you coupon.

| Who | Till ID | Sign-in in Desk | Role |
|---|---|---|---|
| Marisol Teague | `marisol` | `marisol.teague@larkspur-lane.example` | Cashier, Columbus |
| Bram Okafor-Hale | `bram` | `bram.okafor-hale@larkspur-lane.example` | Cashier, Dayton |
| Delphine Rourke | `delphine` | `delphine.rourke@larkspur-lane.example` | Store manager, both stores |
| Tomas Gallagher | `tomas` | `tomas.gallagher@larkspur-lane.example` | Donation-door attendant, Columbus (Desk) |
| Nadia Ferreira-Cole | `nadia` | `nadia.ferreira-cole@larkspur-lane.example` | Stock officer, donation center (Desk and Handheld) |
| Orrin Whitlock | `orrin` | `orrin.whitlock@larkspur-lane.example` | Item manager, Desk |
| Priyanka Sandoval | `priyanka` | `priyanka.sandoval@larkspur-lane.example` | Accounts user, Desk |
| Hollis Beaumont | `hollis` | `hollis.beaumont@larkspur-lane.example` | Accounts manager, Desk |

Its apps: donation intake, consignment payouts, coupon rules, checkout limits, refund rules, price approvals, lucky draw, post-sale feedback. Load takes about 4 minutes; Remove about 2 minutes.

## Distribution and warehousing

Calderwick Supply Co. is a distributor of facility and packaging supplies, with a Distribution Center and trade counter in Columbus, Ohio, a branch warehouse in Indianapolis and stock in transit. The pack has 40 items sold by the each, box, case and pallet with pack barcodes, lots and serials, List and Trade prices, Ohio sales tax with a reseller's exemption, trade accounts on terms with credit limits, open purchase and sales orders, invoices to collect and a sale to take back.

| Who | Till ID | Sign-in in Desk | Role |
|---|---|---|---|
| Dana Whitfield | `dana.whitfield` | `dana.whitfield@calderwick-supply.example` | Counter clerk, trade counter (till only) |
| Marcus Oyelaran | `marcus.oyelaran` | `marcus.oyelaran@calderwick-supply.example` | Receiver and picker, Distribution Center and branch (Handheld and Desk) |
| Priya Lindgren | `priya.lindgren` | `priya.lindgren@calderwick-supply.example` | Order-desk clerk, Desk |
| Tomas Vrba | `tomas.vrba` | `tomas.vrba@calderwick-supply.example` | Credit and receivables clerk, Desk |
| Renata Okafor-Hale | `renata.okafor-hale` | `renata.okafor-hale@calderwick-supply.example` | Warehouse manager, till and Desk |
| Gideon Marsh | `gideon.marsh` | `gideon.marsh@calderwick-supply.example` | Owner, Desk |

Its apps: bin locations, pick route, required sale details. Load takes about 3 minutes; Remove 3 to 4 minutes.

## Restaurants and hospitality

Juniper Row Restaurants is a US restaurant group with one store for each way of serving: quick service in Chicago, a café and bakery in Portland, full service in New York, a bar in Austin and a hotel restaurant in Las Vegas that charges meals to a guest's room. Each store has a separate menu with recipes, sales tax and kitchen stations. The café, New York and Las Vegas seat guests at tables, and the café and the bar have a happy hour. Load the pack first, then install its apps from the App library and press Refresh. Refresh fills kitchen screens, guest ordering by QR code, bookings and the waitlist, allergens, the drinks' minimum age and feedback. Each app's settings stay yours, and loyalty is a paid app. To load the pack again after a Remove, uninstall Kitchen screen, Guest ordering and Front of house first.

| Who | Till ID | Sign-in in Desk | Role |
|---|---|---|---|
| Cashier 1 | `jr.cashier1` | `cashier1@juniper-row.example` | Cashier, Chicago Quick Service |
| Cashier 2 | `jr.cashier2` | `cashier2@juniper-row.example` | Cashier, Portland Cafe & Bakery |
| Store Manager | `jr.manager` | `manager@juniper-row.example` | Manager, every store |
| Server 1 | `jr.server1` | `server1@juniper-row.example` | Server, New York Full Service |
| Server 2 | `jr.server2` | `server2@juniper-row.example` | Server, New York Full Service |
| Bartender | `jr.bartender` | `bartender@juniper-row.example` | Bartender, Austin Bar |
| Hotel Server | `jr.hotelserver` | `server3@juniper-row.example` | Server, Las Vegas Hotel Restaurant |
| Owner | `jr.admin` | `admin@juniper-row.example` | Owner (Desk) |
| Host | `jr.host` | `host@juniper-row.example` | Host (Desk, reservations) |
| Back Office | `jr.backoffice` | `backoffice@juniper-row.example` | Back office (Desk and Handheld) |
| Night Auditor | `jr.auditor` | `auditor@juniper-row.example` | Night auditor (Desk) |

Its apps: recipes and food cost, reservations, guest ordering, kitchen screen, age check, post-sale feedback, loyalty, room charge, call-centre orders. Load takes about 5 minutes; Remove about 8 minutes.

## Pharmacy

Sunbird Pharmacy is a Nigerian chain in Lagos and Abuja, in naira. It has a front of store and a dispensary in each city, a warehouse and a quarantine store. Its 64 medicines and health products sell by lot and expiry, at prices that include VAT (one switch for the whole site). The pack also has an insurer, the plan's price list and the plan's tender at the dispensaries.

Install the pharmacy apps after Load, then press Refresh. Refresh gives the dispensing labels their fields and makes the expiry worklists and unit codes. The controlled medicine arrives once you switch on Drug register's Nigerian books and give the medicine its drug schedule in Pharmacy counter; then press Refresh. You set the insurer's co-pay and claims in the Third-party payer app's settings. Once the register has booked the controlled medicine, Remove keeps that medicine, its lot and its groups, because a register's lines are never deleted.

**A sandbox to itself:** Pharmacy loads only on a sandbox with no other company. Its prices include VAT, a switch that is one for the whole site, and it sets the site's currency, country and clock to Nigeria's. Choose it instead of Multi-category retail, or **Remove** the other packs first. The screen says so when another company is there.

| Who | Till ID | Sign-in in Desk | Role |
|---|---|---|---|
| Tunde Bakare | `phlekki` | `pharmacist.lekki@demo-pharmacy.example` | Pharmacist, Lekki Dispensary |
| Hauwa Ibrahim | `phwuse` | `pharmacist.wuse@demo-pharmacy.example` | Pharmacist, Wuse Dispensary |
| Bisi Adewale | `aslekki` | `assistant.lekki@demo-pharmacy.example` | Pharmacy assistant, Lekki Front of Store |
| Danjuma Sule | `aswuse` | `assistant.wuse@demo-pharmacy.example` | Pharmacy assistant, Wuse Front of Store |
| Kemi Okafor | `manager` | `manager@demo-pharmacy.example` | Manager, every store |
| Segun Martins | `stock` | `stock@demo-pharmacy.example` | Stock officer, every store |
| Ifeoma Nnaji | `claims` | `claims@demo-pharmacy.example` | Claims clerk, back office (no till) |
| Chidi Okeke | `owner` | `owner@demo-pharmacy.example` | Owner, back office (no till) |

Its apps: pharmacy counter, expiry and recall, drug register, third-party payer, age check, unit codes at the scan, expiry markdown, call-centre orders. Load takes about 4 minutes; Remove about 5 minutes.

## Learn to plan

Hartwell Home & Garden is a chain to learn retail planning on. It has eight stores and a warehouse that fills them, eleven departments, one of them workwear in sizes and colors, and more than a year of sales. A planner's work is half done: there are budgets and targets, a range change that waits for approval, a delivery to share, old stock to move, a season to end, an offer to check and members with points.

Load it before you set planning up for a customer, and do [the exercises on the help site](https://docs.ivendnext.com/docs/planning/practice) on it, one for each planning job. Each has a task and an answer.

**It needs release 27.1.0.** We add it to the list after that release. Install its seven apps from the App library before you load it. If one is missing, the load stops and says which.

**A sandbox to itself:** Learn to plan loads only on a sandbox with no other company, because its budgets, targets and lists count every store of the site. Choose it instead of Multi-category retail, or **Remove** the other packs first. The screen says so when another company is there.

| Who | Till ID | Sign-in in Desk | Role |
|---|---|---|---|
| Dana Ruiz | `dana` | `dana@hartwell-home.example` | Plans the range, the budget and the levels, and buys |
| Martin Cole | `martin` | `martin@hartwell-home.example` | Head of buying: approves a range change and a markdown plan |
| Nina Patel | `nina` | `nina@hartwell-home.example` | Runs marketing: offers, customers and loyalty |
| Grace Hartwell | `grace` | `grace@hartwell-home.example` | Owner, and the administrator |
| Sam Doyle | `sam` | `sam@hartwell-home.example` | Cashier |

The chain's story follows the day you load it: its last season, its budgets and its last week. **Refresh** adds the days since, and leaves the plans as you have them. **Reset** only closes the tills: it does not undo the exercises. To start again, or after about a month, **Remove** it and **Load** it again. *Sales against target* fills within the hour, and *Aged stock* makes its lists at night, so load the pack the day before you need it.

Its apps: Assortment planning, Season markdown plan, Promotion funding, Aged stock, Daily flash report, Customer segments, Supplier lead times. Load takes up to an hour; Remove 6 to 10 minutes.
