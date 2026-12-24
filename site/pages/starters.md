# Starters for local work

Some systems a retailer uses are local to a country or a region:

- their accounting system;
- their payment gateway or wallet;
- their loyalty provider;
- their messaging gateway;
- their delivery company.

Connecting these systems is a partner's business, not ours: you know the market, and the customer stays yours. This page gives you a starting point for each system, where the kit has one. It names the sample and the recipe to copy, the need it answers in the [needs catalog](../../needs/README.md), the door it uses, and what usually changes from one market to the next.

**To start from one of our samples,** follow [Build your first app](first_app.md), which takes six steps. For example, `ivn new acme_bins --from s2` makes the sample yours, under your name, and checks the result. S7, the system sync, has no manifest, so you copy it manually, as its README says.

Why this is yours to build, and what stays yours: [Build your business on iVendNext's apps](business.md).

## A local ERP or accounting system

First check [which systems connect today](https://docs.ivendnext.com/docs/integration-core/which-systems-connect-today): the page lists each accounts system we have a connector for, or are building one for, with what goes across and what does not. For any other system:

- **What you build:** an outside app that keeps the customer's system and iVendNext in sync. It sends items, prices and stock out to iVendNext. It sends booked sales and returns back, once each. It writes a nightly report of anything on which the two systems do not match.
- **Start from:** sample [S7, a system sync](../../samples/s7_system_sync/) and its recipe, [the system sync recipe](../../recipes/system_sync.md).
- **The need:** [the customer's ERP, kept in sync both ways](../../needs/integrations/erp-in-step-both-ways.md), and [the customer's order or warehouse system](../../needs/integrations/own-order-or-warehouse-system.md).
- **The door:** an outside app, on the record API and the [event feed](../../recipes/event_feed.md).
- **What changes per market:** the system's API and how it signs in; its item, price and tax fields; its document numbers; which side is the master for prices and stock.

## A local payment gateway or wallet

- **What you build:** a payment connector on your server for a card, mobile-money or pay-later provider that we do not connect. Or you build a wallet: a balance that your service keeps and a customer spends at the till.
- **Start from:** the [card or mobile-money connector recipe](../../recipes/payment_connector.md) and its reference implementation, [the payments team's stand-in connector](../../contracts/paygw/partner_stub.py). For a stored balance: [A partner wallet at the till](../../recipes/wallet.md), with sample [S22](../../samples/s22_customer_loyalty/)'s *Member cash*.
- **The need:** [A card or mobile-money provider we do not connect](../../needs/integrations/own-payment-connector.md), and [A store wallet or a loyalty points balance spent at the till](../../needs/customers/store-wallet-at-till.md).
- **The door:** the gateway contract `paygw/1` ([recipe](../../recipes/payment_connector.md)), reached in the customer's site through [Partner payment gateways](https://library.ivendnext.app/apps/ivendnext_pay_remote) in the App library. Your connector passes our conformance kit before it takes money.
- **What changes per market:** the provider's API and its sign-in, its approval flow (at the terminal, or on the customer's phone), its currency and minor units, how it settles and refunds.

## A loyalty provider

- **What you build:** an outside app between iVendNext and a loyalty provider. Each booked sale earns in the provider's program, and members spend their balance at the till. The till asks for a one-time code where the provider asks for one. The provider's account and keys stay on your server.
- **Start from:** the recipe [A loyalty provider connected to the till](../../recipes/loyalty_provider.md), built from sample [S22](../../samples/s22_customer_loyalty/) and the [wallet recipe](../../recipes/wallet.md).
- **The need:** [The customer's loyalty provider earned and spent at the till](../../needs/customers/loyalty-provider.md).
- **The door:** three together: the event feed (earning), the wallet (spending), and the wallet's code field or a capture on `customer_select` (the one-time code).
- **What changes per market:** the provider's API, how a member is found (phone, e-mail, card), its earning and spending rules, and whether it asks for a code.
- ⚠ **UNPROVEN:** each door has run alone except the wallet's code field. No sample runs the three together against a provider.

## A messaging gateway

- **What works today:** the till sends the receipt by WhatsApp through the store's receipt settings, with the limits on its card: [The receipt sent by WhatsApp](../../needs/documents/receipt-by-whatsapp.md) (ready, with limits: only where the store has the WhatsApp app set up, and not offered offline). The app is [WhatsApp messages](https://library.ivendnext.app/apps/ivend_whatsapp) in the App library, and it runs on the retailer's WhatsApp Business account.
- **The door:** the receipt settings on the register ([the receipt page](../../contracts/pages/receipt.md)).
- **A message to a customer:** a feedback request, a wish-list message or the number of a gift card goes through the retailer's SMS settings, e-mail account or WhatsApp app and a Notification, as [Ask customers how their visit was, after the sale](../../needs/customers/post-sale-feedback.md) does (run on a test bench by SMS; e-mail and WhatsApp not run). The wish-list message ([a customer's wish list, and a message from the store](../../needs/customers/wish-list-and-messages-to-a-customer.md)) and the gift card's number ([a gift card for a big spend](../../needs/customers/gift-card-on-spend.md)) are not run.
- **What changes per market:** the account and its provider, the approved message templates, the language.
- The kit has no starter for a country's SMS or messaging gateway today. What we build, and when, is on [What iVendNext builds](roadmap.md); the gateway stays yours.

## A local delivery app

- **What you build:** an outside app on S7's pattern: it reads each order to deliver from the event feed, sends it to the delivery company's app, and writes the delivery's status back to iVendNext.
- **Start from:** sample [S7](../../samples/s7_system_sync/) and the [event feed recipe](../../recipes/event_feed.md) (follow **Sales Order** for `order.booked`, **POS Invoice** for `sale.booked`).
- **The need:** [A local delivery app sent the orders to deliver](../../needs/integrations/local-delivery-app.md).
- **The door:** an outside app, on the record API and the event feed.
- **What changes per market:** the delivery app's API, its address and zone format, its statuses, and who pays for the delivery.
- ⚠ **UNPROVEN:** no sample sends orders to a delivery app.

## When none of these fits

Look the need up in the [needs catalog](../../needs/README.md). If no door fits, tell us through the [feedback forms](feedback.md).
