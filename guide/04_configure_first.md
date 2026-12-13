# 4. Configure first

![What the cashier sees once the pack is applied: member price, reasons, a line detail, an IMEI, a void reason](../samples/s5_config_pack/screenshots/s5_flow.gif)

*Settings only, no code: the till gives a member their price, asks for a reason on a markdown and on a void, checks a line detail, and asks for the phone's IMEI.*

Most of what a retailer asks for is already in iVendNext as a setting. This chapter shows how to set it up. The retailer's administrator sets these in iVendNext Desk, or runs a one-time script, and nothing of yours runs in the retailer's iVendNext. Every builder reads this chapter before writing any code, because most needs stop here.

**Reference implementation:** [Setting iVendNext up with no code](../recipes/configure_no_code.md) with the sample [`../samples/s5_config_pack/`](../samples/s5_config_pack/) (coded reasons, IMEI tracking, one more detail on each line, member pricing), and [A receipt laid out for your market](../recipes/receipt_format.md) with [`../samples/s4_receipt_pack/`](../samples/s4_receipt_pack/).

**Built it in Desk already?** **Capture from a site** on My apps, or `ivn capture --site <site>`, turns it into an app ([Build your first app](../site/pages/first_app.md), step 2).

## When to use it

Always use it first: it is rung 1 of the ladder (chapter 3 lists everything that is configuration). Check this chapter and the [needs catalog](../needs/README.md) before you propose an app. The steps below teach the five set-ups that the kit has built and tested. The last four rows of the table are settings the kit has looked at on a sandbox. Each card says which parts we ran and which we did not.

| You want | The retailer's setting | Card |
|---|---|---|
| A coded reason when a cashier voids, returns or discounts | **Reason Code Master** rows, and the switch for that type in **Retail Setting** (a void reason also needs `save_voided_transaction`) | [reason-codes](../needs/till/reason-codes.md) |
| The IMEI of every phone sold, once | the item's **Has Serial No**; the IMEI *is* the serial number, received with the stock | [imei-per-phone-sold](../needs/stock/imei-per-phone-sold.md) |
| One more detail on a line, for goods with no serial number | a **Transaction Item Attribute** (a name, a pattern, an order) | [line-detail-for-goods](../needs/till/line-detail-for-goods.md) |
| A member price | one **Customer Group** for each tier, and one **promotion** for each tier. You cannot point a promotion *at* a customer group; it can only *exclude* groups. So each tier's promotion excludes every other group: the other tiers and every non-member group | [member-price-by-tier](../needs/prices/member-price-by-tier.md) |
| A receipt for your market: tax number, address, logo, a line for each VAT rate, a second language | a print format (chapter 7), which you then choose on the till's **POS Profile**. For the address, tax number and a second-language footer alone, the register's *Receipt Header* and *Receipt Footer* print on the shipped receipt, and you do not need to copy it (chapter 9) | [receipt-for-your-market](../needs/documents/receipt-for-your-market.md) |
| A customer statement, printed or sent on a schedule | **Process Statement Of Accounts**: pick the customers, the layout, the dates, the frequency and the sender. The schedule needs an outgoing email account. Run the aging report on the customer's site before you promise it | [debtors-statement](../needs/reports/debtors-statement.md) |
| One branch to see only its stock and the head office's | in Desk, a **User Permission** on *Warehouse*, one row for each store, for each user. Three stock reports ignore it (one of them only in its default layout), so test every stock report the user may open. At the till, the **POS Profile**'s *Stores this till may see*: the till shows the listed stores only, and a head office in the item card only (the card *branch-sees-own-stock*) | [branch-sees-own-stock](../needs/stock/branch-sees-own-stock.md) |
| A reminder when a store's stock is below its level | **Item Reorder** rows on the item (store, level, quantity, type) and the automatic-request setting in **Stock Settings**; leave the row's warehouse group empty. iVendNext submits the request it makes, and never leaves it as a draft | [low-stock-reminder](../needs/stock/low-stock-reminder.md) |
| A column the retailer wants on a record's list | the list's column settings, or the record type's list settings. Only the record's fields can be columns, not a total of its rows | [list-columns](../needs/setup/list-columns.md) |

## Steps: reasons, IMEI, line detail, member pricing

1. **Copy `config.json`** and change the names, codes and numbers to the retailer's. The file is the whole set-up as data. The `PP CFG` prefix is there only so that the sample's test can find its records.
2. **Give the script a key** of a user who may edit those records. System Manager, Retail Manager, Item Manager, Stock Manager and Sales Master Manager together are enough (we measured this). The script uses the administrator's key once.
3. **Run it:**

   ```bash
   PP_BASE=https://your-shop PP_KEY=<api key> PP_SECRET=<api secret> python3 samples/s5_config_pack/apply_config.py
   ```

   You can run it twice, and nothing doubles. Each run works out the member promotion's exclusion list again. The list has every customer group that has no groups under it, except the tier's group, so *Individual*, *Commercial* and the walk-in customer's group are excluded too. A group added later gets **every tier's discount** until you run the script again. S5 has one tier. For several tiers, sample S22 makes one promotion for each tier in the same way. `--remove` undoes the set-up, except the stock: the item, its price, the unsold serial numbers and the booked Material Receipt stay. On a real site, use the retailer's IMEIs and quantities.
4. **iVendNext needs a default Company.** A sale of a serial-tracked item takes its company from it. Without one, the first IMEI sale fails with *"Error: Value missing for Serial and Batch Bundle: Company"*.
5. **Nothing to do at the till.** The till offers the cashier the reasons, asks for the IMEI, offers the line detail, and gives the member price once the cashier attaches the member to the sale. Each one adds a step on each line, so switch on only what the retailer will use.

Limits to know before you rely on these settings:
- **After you add a customer group,** run `apply_config.py` again, or add the group to the exclusion list of every tier promotion. Until then, the new group gets the member discount.
- **A customer with no group** is not excluded, so that customer gets the member discount. A promotion excludes only a group it can match, by its exact name. Give every customer a group. The script lists the customers it finds without one.
  - **Set Selling Settings → Default Customer Group** (for example, a *Non-Member* group). The server gives it to every new customer from the till, the API or a connector, but not to a Data Import (give the file a group column). With no default, the quick capture on iVendNext POS puts a new customer in the lowest-level group that comes first in alphabetical order, and that can be a member tier.
  - **A sale always has a customer.** On iVendNext POS, with no customer attached, the sale uses the *cash customer* of the store's warehouse. Give the cash customer of each store a non-member group. The *Walk-in Customer* that the install makes has no group.
  - **Use lowest-level groups only.** An exclusion matches the exact group, never the groups under it, and the script excludes lowest-level groups only. So a customer in a group that has groups under it (such as *All Customer Groups*) is never excluded.
  - The retailer decides whether to make the group mandatory (Customize Form, in Desk). Set the default first: after that, iVendNext refuses a creator that sends no group.
- **The member discount is sale-wide.** It applies to the whole sale, and it shows in the sale's totals, not on each line.
- **Never two sale discounts.** Only one sale-level promotion applies to a sale. iVendNext tries the lowest *Sequence Number* first, and the first one that qualifies wins. The script gives the member promotion the highest number, so any other sale-level offer that qualifies takes the sale, for members too. To let the member discount win, move it up in *Promotion Bonus Buys Hierarchy* (saving it numbers them again). Item promotions still apply beside it.
- **Lines already discounted are left out.** *Exclude Discounted Items* is on by default, and the script leaves it on. A line on an item promotion or a markdown gets no member discount.
- **A cashier's sale discount wins.** It replaces the member discount on iVendNext POS, and the two never add up (from the code; not tried on the till).
- The till asks for the reason, but the server does not insist on one: a sale discount with no reason code still books.
- Only the till screen checks the line detail's pattern. The server accepts a value that breaks it.

## Steps: a receipt for your market

![A sale at two VAT rates, and its tax invoice in the till's Print sheet](../samples/s4_receipt_pack/screenshots/s4_flow.gif)

*A sale at two VAT rates, then its tax invoice in the till's Print sheet: logo, address, tax number, each line's VAT rate and the taxable value for each rate, in English beside Arabic.*

1. **Keep the facts out of the layout.** Put them where iVendNext keeps them: the **tax ID** on the Company, an **Address** linked to it, and the **Company Address** on the till's POS Profile. iVendNext copies them onto each sale when it saves the sale (the sample adds one field for the tax ID). The layout prints what the sale has and reads no other record, so one layout serves every company. A sale saved before the package was installed has no tax number.
2. **Copy `receipt.html` and `logo.png`**, and edit the words, the order and the logo. The layout reads the VAT rates from the lines of each sale, and never types them in, so a reprint should keep its old rate. Arabic sits beside English in a row marked right-to-left, and the logo is written into the page. iVendNext refuses a template with a script, a frame or an event attribute.
3. **Build and check** before anyone installs it:

   ```bash
   python3 samples/s4_receipt_pack/build.py
   python3 tools/manifest/validate.py samples/s4_receipt_pack/manifest.json     # VALID, exit 0
   ```

4. **Install the manifest.** On your sandbox, use `ivn try`. On a customer's site, its administrator installs it from the App library once you have published it (chapter 7). The shelf key that Try shows for any other site is for trying: it runs on your app's free sandbox copy.
5. Choose it on the till profile: **Desk → POS Profile → the profile → Print Format → Save**. This step is configuration, because a manifest has no kind for it. The till reads the format at each print, so it is live on the next receipt. iVendNext refuses the save, with the reason, if the format is not one for a POS sale, or if it cannot print the register's latest booked sale.
6. **Book a sale and open the Print sheet** to see it.

Limits to know before you ship a receipt:
- The format is for the till sale only. A back-office invoice uses a separate format.
- Two different non-zero rates under one tax account print a single VAT total.
- We have not tried Arabic on paper or PDF, a returned sale, or a sale with two or more tax rows. Test them for your market.

## What is refused, and why

- **A price, tax or total set in code.** Member pricing is a promotion, not a pricing rule: iVendNext refuses a selling pricing rule today. A receipt prints money that iVendNext has already worked out. It never decides the money.
- **Setting values or stock in a manifest.** A manifest has no kind for them. That is why the set-up is a script that the administrator runs, not a manifest.
- **Other till changes.** They belong to extension points, and this chapter does not set them up. Making a new customer's phone or email required at the till, or hiding or relabeling a listed field, is a field rule (chapter 9 says which fields). You set it in POS Studio's Fields tab, or declare it in a manifest (chapters 7 and 9); field rules are an extension point. A tax authority's QR code and seal on the receipt ([a fiscal reader](../contracts/pages/fiscal_reader.md)) and **labels printed from the till** (a label layout, chapter 9) are extension points too. (A rule that refuses a wrong value on save is a save rule: chapter 9.)
- **Customized receipts miss our fixes.** A customized receipt gets none of our later fixes. Where the retailer's lines are enough, the register's *Receipt Header* and *Receipt Footer* keep the shipped receipt. The seeded receipt also carries more than the sample: per-item charge rows, serial and batch lines, deposit and balance lines, and offline-sale lines. Copy back what your market needs, and test it.

## When your service is down, and when the till is offline

No service of yours takes part. Everything here is set in the retailer's iVendNext, so nothing of yours can be down.

**Member pricing works offline** for a member on the list of customers that the till keeps for offline use. The till takes the member discount from its copy of the retailer's promotions. This works whether the cashier attached the member before or after the connection dropped. The walk-in customer, whose group the promotion excludes, pays full price. The cashier sees the discount and a total marked *Provisional*, takes cash, and the till keeps the sale. When the connection returns, the till lists the sale as matching, the cashier posts it, and the booked sale is the same as what the till showed.

From the code, a customer who is not on the till's list gets no member discount offline. We have not tried the rest of this chapter offline. One limit is known: an offline sale prints a provisional slip only, which shows the discounted total but no discount line. The final receipt format is for the booked sale.

## Technical notes

### The pictures

We recorded both on our test bench on 2026-10-10, with the iVendNext POS app at `87812e141`, in the till frame (`/pos?frame=terminal`, 1440 wide). The S5 recording ends with the sale voided, so nothing was sold. The S4 recording sent nothing to a printer. The test bench's currency is the Rand, so the invoice shows R where a UAE retailer shows its currency. Each sample's README has the stills, step by step.

### What the kit has proven

- **Read back from the retailer's database:** every switch, reason code, item, IMEI, line detail, group, member and promotion. The till's reason list offers each reason.
- **Member pricing:** the same transaction costs the member exactly 10% less (2 338.20 against 2 598.00), and the other customer pays full price. The booked sale is the same as the till's preview.
- **Member pricing on the till, online** (tested on the till on 2026-10-14, on our test bench, with the iVendNext POS app at `8ce9bed2`, in the till frame; one transaction of three lines, R 5 797.00):
  - the member paid R 5 217.30 (10% off the sale, R 579.70);
  - the walk-in customer paid R 5 797.00;
  - a customer with no group paid R 5 217.30;
  - a customer in a group made after the script ran paid R 5 217.30, and after the script ran again, R 5 797.00.

  Each booked sale matches the till's figures.
- **Member pricing on the till, offline** (the same test, with the retailer's server stopped): the member attached before the connection dropped, attached after it, and attached to a transaction already priced online each paid R 5 217.30. The walk-in customer paid R 5 797.00, and the customer with no group paid R 5 217.30. The till refused no sale. Back online, the till listed all five as matching. Once the cashier posted them, each booked sale was the same as what the till showed.
- **Reasons:** a sale discount keeps its type and code on the invoice. A line markdown keeps its type, its code and the cashier's comment.
- **IMEI:** the till refuses, in its words, a line with no IMEI, two units on one line, and one unit with two IMEIs. A correct sale books and takes the IMEI out of stock. Nobody can sell the same IMEI twice.
- **Run twice, then removed:** the second run creates nothing. After `--remove`, nothing live is left (a record that a booked sale points at is retired, and a later run switches it back on).
- **The receipt,** on three sales (standard-rated, zero-rated, and both): it printed the logo, company name, tax number, address, English and Arabic labels, right-to-left text, each item's booked VAT rate, the taxable value for each rate, and a Total and VAT equal to the booked figures. Uninstalling and installing again leaves the schema as it was. With either pack applied, the preview matched the booking on every transaction ([the money kit](../tools/moneykit/README.md)).

### What it has not

- **The till screens, partly:** the 2026-10-07 test showed the till asking for a markdown reason and its comment, the IMEI and a void reason, and voiding the sale with its record kept. We did not try the return reasons (item return, sale return) on the till, and did not read the voided record's stored reason back from the database.
- **The server does not require a reason:** a sale discount with no reason code booked and matched. We did not try an item-return or sale-return reason on a sale.
- **The line detail's pattern:** only the till screen checks it. The server saved a value that broke it.
- **Receipts:** we have not tried these:
  - Arabic shaping and right-to-left order on paper or PDF;
  - a 5% VAT retailer in dirhams (the test site is in rand, at 15%);
  - a real item surcharge;
  - a returned sale;
  - a sale with two or more tax rows (we did not run the template's branch for it);
  - the Customer TRN, DUPLICATE and Discount rows, and a serial under an item.

  Two different non-zero rates under one tax account print a single VAT total. The format is for the till sale only; a back-office invoice uses a separate format.
- **A reprint that keeps its old VAT rate** (step 2 of the receipt): not tested.
- **Member pricing offline, at its edges:** we did not try a member who is not on the till's offline customer list (in the test, the list had this store's recent customers), a member moved to another group or a promotion changed while the till was offline, or a card payment offline. From the code, the till never guesses an offline member discount. When it cannot work one out exactly, it does not apply it.
- **Offline:** not tested for the reasons, the IMEI, the line detail or the receipt.
- The kit has no recipe yet for blind counts, permissions for each till action, or notifications with the print attached (for the last, the card *approval-email-with-print* gives the setup). The gift receipt needs none: the till builds it (card *gift-receipt*).

## See also

[3. The ladder and the four rules](03_ladder_and_never_list.md) · [7. Manifests](07_manifests.md) · [9. The extension-point catalog and requests](09_points_and_requests.md) · [Build your first app](../site/pages/first_app.md) · [16. Possible, not possible, limits](16_possible_not_possible.md)
