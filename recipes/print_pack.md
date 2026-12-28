# Invoice layouts by customer, and a price list with photos

![The price list page made from a retailer's prices and photos](../samples/s29_print_pack/screenshots/01_price_list_page.png)

*A price list with a photo for each item, as one page that prints to PDF.*

A retailer or distributor wants the **back-office sales invoice** to look different for each of a few customers, and wants to send those customers a **price list with a photo of each item**. This recipe is for an iVendNext Partner, or the CitiXsys Consulting Team. The sample to copy is `samples/s29_print_pack/`.

**When to use it.** The customer asks for a different *layout* of figures iVendNext has already worked out, for a handful of named customers; or asks for a price list people can tell apart by picture. Not for the till's receipt (`recipes/receipt_format.md`), and not for a figure the invoice does not carry.

## Part 1: the invoice

It is Rung 4 of the guide's build ladder: a manifest with print formats on *Sales Invoice* (a standard record type).

1. **Choose how the layout is picked.** Nothing in the retailer's iVendNext picks a print format by customer. The *Customer* record has no print-format field (read on a sandbox: of its 94 fields, only *Print Language* is about printing). So choose one of two ways:
   - **one template** that branches on the customer (`branch_manifest.json`): the body reads `doc.customer` and prints that customer's layout, and a plain layout for anyone else. The administrator makes it the invoice's default (Desk → **Customize Form** → *Sales Invoice* → **Default Print Format**); a manifest cannot. Or
   - **one format for each customer** (`each_manifest.json`): a person picks the format in the print dialog and the e-mail dialog, every time. Nothing makes the right one print.
2. **Copy the sample** and edit `customers.json` (the customers' record names, exactly), `logo.png` and `layouts/*.html`. You choose your formats' names (`PP PRT …` in the sample).
3. **Read only the invoice.** A layout may use only what the invoice carries: `doc.company`, `doc.company_tax_id`, `doc.company_address_display`, `doc.customer_name`, `doc.address_display`, `doc.tax_id`, the dates, `doc.items` (each line's `item_name`, `qty`, `rate` …), `doc.taxes`, `doc.terms`, `doc.remarks`, `doc.po_no`. Print each amount as the document formats it, `doc.get_formatted("grand_total")`, and work nothing out. Read the field list of *Sales Invoice* on **your** site first (`/api/resource/DocType/Sales Invoice`) and name only fields that exist.
4. **Build and check:**

   ```bash
   python3 samples/s29_print_pack/build.py
   python3 tools/manifest/validate.py samples/s29_print_pack/branch_manifest.json
   ```

5. **Try one package on your sandbox first** (`ivn try`), set the default (branch package), and print a **draft** invoice for each customer and for a stranger, **with tax on it**. Every layout's net total, tax and total must equal the invoice's figures. ⚠ Once the branch format is the default, **every** customer's invoice uses it and a customer not in `customers.json` gets the plain layout: copy what your current default carries (tax numbers, tax lines, market lines) into it first.

### What a template cannot do

A print template cannot read other records on a site before POS build 2.0.0.654: it may not list a document's rows, look up a price or call a helper. From that build a print format may read them through `ivn_rows` and `ivn_value`, with the viewer's rights (`guide/07_manifests.md`, *Print formats that read other records*). The consequence for part 2 is below.

## Part 2: the price list with photos

1. **Keep the photos** in the retailer's iVendNext. Attach each item's photo to the item **and set its *Image* field** (uploading a file does not set it, and an item without the field is a gray box). The page loads nothing from outside the retailer's iVendNext. The program uses only a photo that iVendNext itself serves, and refuses a redirect to another host: a PNG, JPEG, GIF or WebP up to 800 kB.
2. **Make a key** that can read *Item Price*, *Item* and files, on your sandbox or the customer's iVendNext.
3. **Run the program**, once for each distributor and list:

   ```bash
   BASE=https://<shop> KEY=<api key> SECRET=<api secret> \
     python3 samples/s29_print_pack/catalogue.py --price-list "<list>" --name "<distributor>" --out price_list.html --csv price_list.csv
   ```

4. **Print the page to PDF** from a browser (the page sets A4). The spreadsheet file has the same rows (group, code, name, unit, currency, rate, photo yes or no, and *By the*: how many units a price by the pack counts for). An item with a price for one and a price by the pack has two rows.
5. **Read the program's last lines.** They list each item that got a gray *No photo* box and why (no photo, a photo iVendNext would not give, too big, not a picture, kept outside), and each disabled item left out.

From POS build 2.0.0.654, the retailer can also print the price list with a print format: it lists the price rows through `ivn_rows` (the card *price-list-with-photos* shows one). From release 27.1.0 the template can also ask for today's date, `ivn_today()`, and leave out a price that has ended or has not started ([the page](../contracts/pages/print_template_readers.md)). A site on release 26.12.0 does not have it. The program stays the route for a spreadsheet, a file per distributor, or a site before that build.

## Limits

- The back-office sales invoice only; the till's receipt is separate.
- Your layout gets none of our later fixes to the retailer's standard invoice format.
- A draft, a canceled invoice and a return print like any invoice (no mark, the same title); labels are English; one logo serves every company on the site.
- Switching packages is an update at a higher version; removing the package also removes the default setting that named it.
- Nothing picks a format by customer unless the template does; a renamed customer falls to the plain layout.
- The price page is a file: run it again when prices or photos change. General prices only (the program never asks the shop for a price made for one customer, supplier or batch), valid today, a price by the pack beside the price for one; a disabled item is left out and listed.
- Photos over the size limit or of another kind get a gray box and are reported; the program does not shrink a photo.

## Technical notes

Proven on a sandbox, 2026-10-16, iVendNext POS app 2.0.0.650, in two passes (the second on the committed files): both packages installed and removed; one template printed layouts A, B, C and the plain layout for four draft invoices, with no tax and with two tax lines (net, tax and total equal the booked ones in every layout); the default set on the invoice made a print with no format named choose the layout by customer, and removing the package removed that default; the per-customer set printed each format on its invoice; the price list ran against 21 prices with photos on two items and a photo file that no longer exists (a gray box and a report line, the run finishing), opened in a browser (photos loaded, no outside request) and printed to a 3-page A4 PDF; a print format on the item showed its photo in the print and in the retailer's PDF. **Not run:** a submitted invoice, a return, the print and e-mail dialogs and Customize Form as screens, the invoice as the retailer's PDF, right-to-left text, a list of 500+ items. The tests and their canaries are in `samples/s29_print_pack/tests/`.
