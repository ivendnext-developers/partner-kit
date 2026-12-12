---
id: field-made-mandatory
title: A standard field made mandatory on a back-office document
area: documents
topic: checks-on-save
asks: A field on a purchase order, purchase invoice, material request, stock entry, supplier or item must be filled in: shipping address mandatory, required, must be filled
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
verified: 2026-12-12 · read from the engine's Purchase Order: Shipping Address is a link field with no required flag, so Customize Form can tick Mandatory on it; not run on a site
related: required-when-another-filled, extra-fields-on-shop-documents
---
## What you build
Nothing to code. The retailer's administrator opens *Customize Form* in Desk, picks the document (for example *Purchase Order*), opens the field (for example *Shipping Address*), ticks *Mandatory* and saves. The form then refuses a save with the field empty, and so does an import or an API write.

## Limits
- Not for the till's own records (a sale, an order, a payment, the till close): a required field there can stop the till saving a sale. Ask for a detail at the till with the card *required-sale-details-for-some-customers* or *value-asked-at-till*.
- Every document already saved without the field must be given it before it is saved again.
- The field is mandatory always. For one that is required only when another field holds a value, use the card *required-when-another-filled*.
- A hidden field needs a default before it can be made mandatory, and a field the product already requires stays required.

## Tell the customer
The document cannot be saved until the field is filled, and the administrator can turn that on or off in Desk for a field the product does not already require.
