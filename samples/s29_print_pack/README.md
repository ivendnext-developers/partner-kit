# S29: Invoice layouts and a photo price list

A distributor sells to four or five other distributors, and each customer wants a different invoice layout. The distributor also sends each customer a price list with a photo of every item, so that buyers can tell nearly identical products apart. This sample does both, and does not change the till. It gives two ways to give the back-office sales invoice a layout for each customer. It also makes the photo price list in two ways: as a print format on the price list, and as a small program that makes one page that prints to PDF.

![The price list page: sections, photos, a gray box where an item has none](screenshots/01_price_list_page.png)

**Industries:** Distribution and warehousing

## Start from it

**Copy by hand: not an app made here.** Copy the folder, edit the three layouts in `layouts/` and `customers.json`, run `python3 build.py`, and install one invoice package from the App library's install screen.

## What to change

What a partner usually changes:

- **Who gets which layout:** each distributor's name in `customers.json`, exactly as the customer's record is named. A renamed customer gets the plain layout.
- **The layouts:** `layouts/layout_a.html`, `layout_b.html`, `layout_c.html`, and `layout_plain.html` for any other customer. Copy your market's tax lines and tax numbers into the plain one first.
- **The logo:** replace `logo.png`.
- **Which package:** install **one** of `branch_manifest.json` (the invoice picks the layout by customer) or `each_manifest.json` (a person picks it in the print dialog). They have the same app name, so a site can have only one of them. `price_list_manifest.json` installs beside either.
- **The price list page:** `catalogue.py`, which reads general prices (never a price made for one customer, supplier or batch) and each item's *Image* field; an item without one prints a gray box.

A changed layout needs a higher `version`.

More: the [recipe](../../recipes/print_pack.md).

**The customer sets:** for the branch package, **Default Print Format** to `PP PRT Branch Invoice` in **Customize Form** for *Sales Invoice*; a package cannot set it. From then on every customer's invoice uses that template.

## Run it

```bash
python3 samples/s29_print_pack/build.py
python3 tools/manifest/validate.py samples/s29_print_pack/branch_manifest.json
python3 -m unittest discover -s samples/s29_print_pack/tests -p 'test_*.py'
```

## Versions

### 1.0.2

- **The price list says when a price is valid and for how many it counts.** The print format printed every price of an item alike: one that ended, one that has not started, one by the pack, and on a buying list each supplier's own. It now prints the days each price is valid and *by the 10* beside a price by the pack, and leaves out a supplier's own price. The print format does not compare with today's date, so an ended price still prints, with its last day. Where two prices with no last day have started, the one that started later is the price. `catalogue.py` prints only today's prices.
- `catalogue.py` printed a price by the pack as the price for one when it was the newer. It now prints both, each with its quantity. Such an item has two rows in the CSV, so read its new last column, *By the*, too.

### 1.0.1

- The catalog file writes each value without changing it.

### 1.0.0

- First version in the kit: an invoice layout for each distributor, and a price list with photos.
- The app treats a cut-short answer from a retailer's site as an unknown outcome, like a site that cannot be reached, and does not crash.
