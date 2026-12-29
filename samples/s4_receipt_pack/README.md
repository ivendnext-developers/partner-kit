# S4: The receipt pack for a UAE tax invoice

This sample is a manifest with one POS Invoice print format. A manifest is the file that describes what an app installs. The till's Print sheet shows the company's tax registration number and address, a logo, one line for each item with its VAT rate, the taxable value at each rate, and every label in English beside Arabic. Nothing leaves the retailer's iVendNext: the logo is inside the layout, and the layout reads only the sale.

![A sale at two VAT rates, and its tax invoice in the till's Print sheet](screenshots/01_till_sale_two_rates.png)

**Industries:** every industry

**When to use it:** the retailer's receipt must carry what your market's tax rules ask for, and you want to ship that layout as a package the retailer installs and removes cleanly.

## Start from it

```bash
ivn new acme_receipt --from s4
```

## What to change

What a partner usually changes:

- **The layout and wording:** `receipt.html`, then run `python3 build.py` in the same folder (in an app you made, `service/rcp/`): it writes the layout into the app's `manifest.json`, the one the site installs, and nothing else changes. The tests read the printed text: the totals rows by their English labels (*Total*, *Rounding*, *Discount included in the total*), and the whole receipt against `tests/golden/`. After a change that you intend, rewrite the golden files (the expected output), as the top of `tests/test_clean.py` says.
- **The logo:** replace `logo.png`, then run `build.py` the same way.
- **The labels:** the English and Arabic pairs in `receipt.html`; change the pair for your market. The names of the papers (*Tax Invoice*, *Order*, *Payment receipt* and the others) stand together above the layout, in `paper`.
- **The tax rows:** the VAT rate and taxable-value rows in `receipt.html`. For a real market, start from a copy of the seeded `mPOS Receipt` rather than this simple layout.

More: the [recipe](../../recipes/receipt_format.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the managers who set it up.

**The customer sets:** the company's **Tax ID** on the Company, an **Address** linked to the Company, the **Company Address** on the till's **POS Profile**, and the pack's format in the **Print Format** field of the POS Profile. The pack cannot set the profile for the retailer. A sale saved before the install prints *—* for the tax number. **Before removing the app** (*Export and uninstall*), set the POS Profile's *Print Format* back to what it was (or empty it): otherwise the profile still names the pack's format, which is gone, and the till prints the sale's plain form.

## Run it

```bash
ivn check
ivn try
```

## Versions

### 0.2.0

- **Each paper has its own name, in both languages.** The till prints every paper of a sale in the POS Profile's one format, so before this version an order, a payment on account, a quotation and a return without its sale all read *Tax Invoice*, and a canceled order read *Tax Credit Note*. They now read *Order*, *Payment receipt*, *Quotation*, *Return* and *Order cancellation*, money paid back on an order reads *Refund*, and a gift card's balance paid out reads *Gift card pay-out*. The hand-over of a sale that was paid before reads *Delivery*: its tax invoice is the sale's own.
- The hand-over of an **order** still reads *Tax Invoice*, however the order was paid: it is that order's sale. A sale's receipt and a return from its sale are unchanged, to the letter. So is an exchange without its sale that also sells something.
- Only a *Tax Invoice* and a *Tax Credit Note* call their number *Invoice No.*; the others say *No.* A payment has no items, so it prints what was paid and no longer a total of 0.
- The names are plain words for the paper, not tax advice. Ask a tax adviser in your market which paper a customer must get for an order or a deposit.

### 0.1.5

- The VAT line now has every tax that the sale books, including the tax on a charge (*Fulfillment Tax*, *Surcharge Tax*). *Charges* has the charge money alone. This matches how the till and its seeded receipt print them from POS build 2.1.0.726 (`receipt_tax.receipt_tax_figure`). Before, the receipt printed the tax on a delivery or an item charge inside *Charges*, so the VAT was too low on such a sale. The base of a taxed charge prints as *Taxable value, charges*, so the taxable values explain the VAT.

### 0.1.4

- `build.py` writes the layout into the manifest's receipt and changes nothing else; in an app made from S4 it writes the app's `manifest.json` (and the copy its tests read), so *edit `receipt.html`, then run `build.py`* reaches the site. Before, it wrote a `manifest.json` beside itself that the app never read.
- *The customer sets* says to set the POS Profile's *Print Format* back to what it was (or empty it) before removing the app; *What to change* says which labels the tests read.

### 0.1.3

- Desk shows plain names (UAE tax invoice) through the manifest's `translations` block, so a search for *tax invoice* finds the record. The stored names are unchanged: an installed site keeps its records.

### 0.1.2

- First version in the kit: a UAE tax invoice on the till sale, as a receipt pack.
