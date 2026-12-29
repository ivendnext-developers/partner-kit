# Trade-in: an old device taken in at the till against a new one

Value a customer's old phone or tool at the till, take it into stock by its serial number, and give the value as a gift card that pays part of the new sale. Sample: [S89](../samples/s89_trade_in/README.md).

A return cannot do this: the till refuses a serial-numbered item without its sale, and a device bought elsewhere has none.

**Who needs a licence** for *Trade-in*: a Desk user for the manager who approves, the buying team and the back office. Cashiers need none beyond their till's. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

![The trade-in page over a sale: a drill, its three conditions and the value to the customer](../samples/s89_trade_in/screenshots/01_the_value.png)

## Steps

1. Declare a [partner page](partner_page.md) as a **Till key** that is sent the sale and answers sale details. Name two `sale_attributes`: the trade-in's number and the credit's number.
2. Check the signed context on your server at every call. The store, the POS Profile and the cashier in it are the server's; the customer, the lines and the sale's number are what the till sent. Look things up by them, and never grant value on them.
3. Read the serial number first. One in stock is refused. One iVendNext knows comes back under its own item, because the site refuses it under another.
4. Keep the value once, on your own record, locked by a [save rule](save_rules.md) in every state.
5. Put the manager's yes in a [workflow](approvals.md), and let your service act only from the state it leads to.
6. Make the stock receipt, then the gift card, then its balance ([the gift card recipe](gift_card_on_spend.md) has the card's rules).
7. Answer the till with both numbers. Your page has closed before **Checkout**, so a barcode on it cannot be scanned there: the sale has to carry the number.

## The trade-in

| State | Who takes it there |
|---|---|
| *Valued*, then *Waiting for a manager* | the service, at the cashier's press |
| *Approved* or *Dropped* | a store manager |
| *Taking in*, then *Taken in* | the service, from a cashier's page |
| *Not taken in* | the service, when nothing was booked |
| *Undo asked*, then *Undone* | a store manager asks, the service does it |

The service's own steps carry a condition that no person meets, the Administrator included: the step's name, written a moment before by the app's user ([a step only your app takes](approvals.md#a-step-only-your-app-takes)).

**Write the mark, then take the step, and expect to stop between the two.** Your pass must find its work by *not finished*, never by a field that the first of the two writes clears. Ours did the second at first: a take-in whose last step failed kept its stock and its credit, and nobody was told the number.

**Compare a state with its prefix.** Every site ships a workflow state called *Approved*. If a retailer adds a step that leads there, and your service strips your prefix before it compares, it takes their step for yours.

## The price list

One row a model, with a value for each condition the retailer buys. An empty value is a condition they do not buy.

Number the records and head them with their model (`"title_field": "item"`, and in `property_setters` an `autoname` of `format:PRICE-{#####}`; the sample's `<PREFIX> Price` was listed with `field:item` on the type, which an update cannot change, and the setter wins; a new app puts the `format:` on the type itself), and find a price by its *Model*, never by its name: a record type named by a field writes its own name back into that field at each save, so after a retailer renames an item, the next save would take the price off it.

## Setup

**Check setup** says, store by store, what would stop a trade-in. The page says one line to the cashier for all of them, because none is the cashier's to put right.

## Stock at the value agreed

- **A receipt with no rate takes the item's last cost.** Refuse a value of 0 before you book.
- **Name the difference account on the row** (`expense_account`): the gift card payment method's own liability account. Otherwise the credit you give reads as a gain on stock.
- **One call books the receipt:** insert the Stock Entry with `docstatus` 1. A draft that nobody submits then never exists.
- **A receipt of a serial number needs more than Stock Entry:** *Write*, *Create* and *Submit* on Serial and Batch Bundle, and *Cancel* to take it back. The refusal names it.
- **From release 27.1.0 an item may be valued at standard cost.** Such an item enters stock at its standard rate whatever you send. Read `valuation_method` on the item and refuse it.

## Undo

Set the card to 0, read again whether a sale has used it, and cancel the receipt last. If the site refuses the cancel, give the balance back only after you have read that the receipt is still booked. The engine's answer (`get_gift_card_status`) counts a parked sale as use, and so should you.

**The wrong model picked** for a device iVendNext did not know: after the undo, iVendNext still keeps the number under the first item, and takes a known number only under its own. The number's record cannot be deleted, because the canceled receipt names it. Take the device in again under another number it carries: a phone's IMEI 2, or its serial number.

A location's stock value may lag for up to an hour after a cancel, until the site's own job has worked it out again. Its count is right at once.

## Change the steps

The retailer may add steps to the workflow ([how](approvals.md#when-the-customers-administrator-changes-it)). A step before *Approved* starts at *Waiting for a manager*, and **Approve** then starts from it. Give it **Drop** as the way out: nothing leads back to *Valued*. Its role needs *Write* on *Trade-in*. Its state goes on the save rule, or the agreed value could be retyped there.

## Limits

- **The credit can leave as cash.** A refund is never paid to a gift card, so a new item that is returned is refunded the store's usual way. Say so on your card.
- The credit is a payment: it does not lower the tax on the new sale.
- A device a till sold before is not sold at a till again. The back office sells it.
- One company: a gift card names none, so a credit given by one would be spent at the other's expense.
- The page prints nothing. The customer photographs the number.
- The key is on counter and tablet tills, not on the phone, and needs the network.
- The sample keeps no identity papers of the person who hands a device in. Where the law asks for them, add the fields.
