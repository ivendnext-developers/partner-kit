---
id: integration-failure-alerts
title: The service desk told when a till goes quiet or an interface fails
area: setup
topic: companies-and-servers
asks: The service desk gets a ticket when a till goes offline or an interface fails
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/connected_app.md
sample: none
request: -
verified: read 2026-12-13 · the till's and the engine's code in the December release; not run on a site
---
## What you build
An outside app reads each till's last contact and the connectors' failures over the API and opens the ticket in the service desk.

## Limits
- Connector failures show in iVendNext Desk's notifications for the alert roles; they are not e-mailed.
- Each till's last contact is kept on its device record.
- Opening the ticket is the outside app's own: not run.

## Tell the customer
Your service desk gets a ticket when a till goes quiet or a connection fails.
