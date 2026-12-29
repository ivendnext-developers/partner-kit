# A receipt laid out for your market: the recipe

![A sale and its tax invoice in the till's Print sheet](../samples/s4_receipt_pack/screenshots/s4_flow.gif)

*A sale at two VAT rates, then its tax invoice, in English beside Arabic, in the till's Print sheet.*

This recipe makes the till's receipt follow a country's tax rules or a retailer's brand. It prints a tax invoice with:

- the company's tax number, an address and a logo;
- a line for each VAT rate;
- a second language beside the first.

It is for an iVendNext Partner, or the CitiXsys Consulting Team. The sample to copy is `samples/s4_receipt_pack/`: a UAE tax invoice, English beside Arabic.

**When to use it:** you want a different **layout** of figures iVendNext has already worked out. It is Rung 4 of the guide's build ladder: a manifest with one print format.

A receipt prints money; it never decides money. This recipe does not print the tax authority's QR code or seal. The [fiscal reader](../contracts/pages/fiscal_reader.md) records them, and the shipped `mPOS Receipt` prints them (no kit sample yet). Your format prints them on paper only if its template calls `receipt_fiscal_marks(doc)` (the fiscal reader page, *What the receipt prints*). This recipe's template does not call it.

**Who needs a licence** for *The receipt pack for a UAE tax invoice*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for the managers who set it up. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Keep the facts in iVendNext.** Do not put them in the layout. In iVendNext Desk, put the company's **tax ID** on the Company, link an **Address** to the Company, and set the **Company Address** on the till's **POS Profile**. When the till saves a sale, iVendNext puts the company's address on it: the profile's address, or else the Company's address. A field on the sale copies the tax ID. The template prints what the sale has and reads no other record, so one layout serves every company.
   - **The tax ID** is a field your package adds to the POS Invoice (`pp_rcp_company_tax_id` in the sample: *Data*, read-only, `fetch_from` `company.tax_id`). A retailer whose UAE setup has already added `company_trn` to the sale needs no field: the sample reads that first. A sale saved before your package was installed has no copy, so it reprints without the number.
   - **The address** prints as the retailer's address layout sets it, usually on several lines. A sale whose profile and Company have no address prints none, and no error.

2. **Copy the sample and edit its template.** `samples/s4_receipt_pack/receipt.html` is the layout: a readable Jinja template, with comments. `logo.png` is the logo. Change the words, the order and the logo. You choose your print format's name (`PP RCP …` in the sample).
   - **Rates come from the sale's lines.** Never type a rate into the template. Each line shows the VAT rate it was **booked** with (the line's `item_tax_rate`), and the summary shows the taxable value at each rate. A reprint of an old sale keeps its old rate, even if the retailer's tax setup has changed since. When a retailer changes its VAT setup, the receipt follows with no edit.
   - **Arabic beside English:** every label sits in a two-column row. The Arabic cell is marked `dir="rtl" lang="ar"`. Keep the Arabic words in the template as plain text.
   - **The template reads only the sale.** Beside it, it asks the till's own `receipt_tax_detail` and `receipt_handover`. It makes no call of its own to read another record and names no framework: the sample's tests fail on either. A figure that the layout works out (a taxable value, the VAT, a charge) has no field to format. So the sample puts the figure on the sale's `write_off_amount` in memory, formats it with the retailer's currency and number format, and puts the old value back. The print view loads the sale again for each print and never saves it. Do not print `write_off_amount` in a layout built from this one. If you want a direct way to format a figure in a template, ask for it through the feedback forms.
   - **Other records, from POS build 2.0.0.654** (guidance, not a promise the sample keeps): a print format may read other records through `ivn_rows` and `ivn_value` (and, from release 27.1.0, today's date through `ivn_today`). It reads them with the rights of the person who views the print ([the manifest guide](../guide/07_manifests.md), the [print template readers page](../contracts/pages/print_template_readers.md)). Some prints show only the sale itself: a print sent from the e-mail queue, a background print, a print opened with a share key, and a receipt rendered as another user. So a receipt that you send must read well with those rows empty. Read no other record by any other means: the kit's checker warns on any other reader. For a customer's address or contact on the receipt, print the sale's display fields. S4's layouts read the sale only.
   - **Every paper of a sale prints in this one format:** an order, a quotation, a payment on account and a delivery too. So the title is not fixed. The template picks it from the sale's `transaction_mode`, where `paper` is set: *Tax Invoice* on a sale and on the hand-over of an order, *Tax Credit Note* on a return from its sale, and the paper's own plain name on the others (*Order*, *Payment receipt*, *Quotation*, *Return*, *Delivery*, *Order cancellation*, *Refund*, *Gift card pay-out*). `receipt_handover`, the till's own answer, tells a sale's hand-over from an order's. If your layout says *Invoice* in one place for all, it says so on a deposit too.
   - **The logo is inline.** `build.py` writes the small PNG into the page as a data address, so printing needs no outside fetch.
   - A template may not contain script, frames or event attributes. The checker refuses them.

3. **Build and check it** before anyone installs it. In an app you made from S4, run `python3 build.py` in `service/rcp/` instead: it writes the app's `manifest.json`, then runs `ivn check`.

   ```bash
   python3 samples/s4_receipt_pack/build.py
   python3 tools/manifest/validate.py samples/s4_receipt_pack/manifest.json     # VALID, exit 0
   ```

4. **Try it** on your sandbox with `ivn try`; a customer's administrator installs it from **App library**.

5. **Set the format on the POS Profile.** This step is configuration: iVendNext Desk → **POS Profile** → open the profile → the **Print Format** field → pick your format → **Save**. ⚠ A manifest cannot do this step yet. A manifest may not change a POS Profile, and the manifest key for a till's format has not shipped. The till reads the profile's format each time it prints, so the change is live on the next receipt, with no restart. **Before the app is removed** (*Export and uninstall*), set the profile's **Print Format** back to what it was (or empty it): otherwise the profile names a format that is gone, and the till prints the sale's plain form.

6. **Look at a real sale.** Book a sale on the till. Here, one item at 15% VAT and one zero-rated:

   ![a sale at two VAT rates](../samples/s4_receipt_pack/screenshots/01_till_sale_two_rates.png)

   Open the Print sheet. It shows your format as the printer is fed it (before page geometry). The header carries the logo, the address, the tax number and the bilingual title:

   ![the invoice's header](../samples/s4_receipt_pack/screenshots/02_tax_invoice_header.png)

   Each item has a separate line, with the VAT rate it was booked with:

   ![its lines and rates](../samples/s4_receipt_pack/screenshots/03_lines_and_vat_rates.png)

   The summary shows the taxable value at each rate, the VAT and the total:

   ![the taxable value per rate](../samples/s4_receipt_pack/screenshots/04_taxable_value_per_rate.png)

## What you give up with a customized format

The seeded receipt (`mPOS Receipt`) prints more than the sample does. A format that you make **stops receiving our fixes**.

The sample keeps the seeded receipt's VAT figure, and shows charge money on a **Charges** row (copied, with its source, from the seeded format). It leaves out:
- the per-item charge rows under each item;
- the serial and batch identities of a bundle's parts;
- the deposit and balance lines of an order;
- the coupon-issue block;
- the "was a provisional receipt / sale made at" lines for a sale rung up offline;
- the local barcode.

Copy back any of those your market needs from the seeded format (`ivendnext_mpos/install.py`, `RECEIPT_FORMAT_HTML`), and test it. A defect in a copied line is a defect in the seeded format: report it to the POS app's team.

## When the till is offline

There is **no offline final receipt.** An offline sale prints a provisional slip only. This format is for the booked sale.

## Limits

- **No QR, no hidden field, no label layout.** This recipe has no QR or fiscal mark, no hidden or required field and no label layout. Each has shipped as a separate extension point (a published place where your app can add to iVendNext):
  - the tax authority's QR and seal, through the [fiscal reader](../contracts/pages/fiscal_reader.md) (no kit sample yet). Your format prints them only if its template calls `receipt_fiscal_marks(doc)`, and this one does not;
  - field rules ([their recipe](field_rules.md));
  - labels, through the [label layout](../contracts/pages/label_layout.md) (no kit sample yet).

  A market that needs one of these adds it beside this recipe.
- **A retailer with several tax heads** (two or more tax rows on a sale) takes the template's other branch. That branch prints the lines for each tax head from the till's reader. It has not been tried yet, and the kit's print check expects one `VAT` row, so it would report a difference there. Verify it before use.
- Some parts of the template have not been tried on a real sale yet (listed in Technical notes). Check any you rely on.
- The taxable value shown at each rate is the sum of the sale's net line amounts at that rate. The VAT line is the sale's tax figure. So a sale with two different non-zero rates under **one tax account** shows each taxable value but a single VAT total.
- The format is for the till sale (`POS Invoice`). A back-office invoice has separate formats (S29, `recipes/print_pack.md`).
- **An older sale** (saved before you installed the package) reprints with *—* for the tax number, because the field fills when the till saves a sale. The package cannot fill it for old sales.

## Technical notes

### The walk
The GIF and the four stills come from our test bench (2026-10-10, iVendNext POS app at `87812e141`; frame: the till, 1440 wide; nothing sent to a printer). The Print sheet shows the configured format's render (the page the printer is fed (before page geometry)). The recipe's reference implementation, `samples/s4_receipt_pack/`, is proven on our test bench.

### What the sample was proven to do (our test bench)

The test printed three sales, one for each tax shape: standard-rated, zero-rated, and a mix of both. It printed each through the till's receipt read. It then read each element from the receipt's text, beside its label:

- the logo, the company name, the tax number and the address;
- the English and Arabic titles and labels, with right-to-left on the Arabic;
- the invoice number and the customer;
- every item, with the VAT rate it was booked with;
- the taxable value at each rate;
- the **Total** and the **VAT** beside their labels, equal to the booked figures, with the taxable values adding up to the sale's net total.

Canaries (checks that must fail on a wrong receipt): the seeded receipt has no tax number, no Arabic, no logo and no right-to-left mark. The test catches a receipt whose Total row shows another figure, and one with no VAT row. A sale with 30.00 of charge money (built in memory: the bench has no surcharge set up) prints the VAT as the tax alone and the charge on a separate **Charges** row. After an uninstall and a reinstall, the site's schema matched what the test found, and what it was before the first install.

**Version 0.1.2** (the layout reads only the sale) was checked on our sandbox on 2026-10-16, through the print view, not the till's Print sheet:

- the 0.1.1 and 0.1.2 formats printed the same draft sales (standard-rated, zero-rated, a mix), with every money line, label and Arabic cell equal;
- the address moved to several lines;
- sales saved before the install showed *—* for the tax number, and sales saved after it showed the number;
- a sale with no address anywhere printed none, and no error.

The sandbox did not run a returned sale, a charge row, a discount or rounding. The laptop tests render those against stand-in sales and compare them with what 0.1.1 printed. The sandbox also did not run a UAE company's `company_trn` or the till's Print sheet. The four photographs on this page show 0.1.1, with the address on one line.

### What it has not proven

**Version 0.2.0** (each paper's own name) was checked on our test bench on 2026-12-29, as our App library's copy of this layout: 22 papers, each rung through the till's own calls, printed with the layout before and with this one. A sale, a sale with a discount, a reprint, a return, the hand-over of an order (deposit, paid in full, in two visits) and of a layaway plan, and an exchange without its sale are the same to the letter. The others differ in their name, the word beside their number, and, on a payment, the lines that were 0.

⚠ **Not proven:**

- Arabic shaping and right-to-left order in the **PDF or printer** path. The checks read the page's text and its `dir="rtl"` marks, not a printed page.
- **AED and 5% VAT.** The bench's company is ZAR at 15%; the layout reads whatever the retailer has.
- A real Item Surcharge or fulfillment charge (only the in-memory case above).

- **Several tax heads:** that branch was **not run** here (every bench sale had one tax row).
- Parts of the template that no check rendered: the **Customer TRN** row, the **DUPLICATE** mark, the **Discount** row, and a serial number under an item. A reprint keeping its old rate after a tax change follows from reading the booked rate, but was not tested.

### Tests

- `python3 tools/manifest/validate.py samples/s4_receipt_pack/manifest.json` checks the manifest, without a retailer's iVendNext.
- `python3 -m unittest discover -s samples/s4_receipt_pack/tests` checks the printed text of seven sale shapes, the totals, the tax number and the address. It needs `jinja2`; without it, the tests are skipped and say so.
- `python3 samples/s4_receipt_pack/tests/canaries.py` shows that each guard is able to fail.
- The pack's bench test passed on our test bench: install, set on a profile, three sales, the render, uninstall and reinstall, and tear-down.
