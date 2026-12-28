# S20: Warranty capture and a member code

A capture is a service that the till asks at a set moment, such as a scan or a new customer. Your service can let the step go on, put a value on the line, ask a question or refuse the step. This sample has three capture services, each at a separate address.

- **On scan** of an item in the named item groups, the service answers with a warranty reference for the line, and the cashier confirms it.
- **On customer add**, it refuses a customer with no mobile number or with a barred number. Otherwise it sends a one-time code. The till creates the customer only after the right code, and the service counts each wrong code.
- **On a quantity change** of a line in the iPad group, it asks the cashier to confirm above the limit you set, and refuses above the maximum you set. With no limit set, it allows the change.

No answer writes a customer field or moves money.

![A warranty reference captured when a handset is scanned](screenshots/01_warranty_capture_sheet.png)

**Industries:** Electronics and phones

## Start from it

```bash
ivn new acme_capture --from s20
```

## What to change

What a partner usually changes:

- **first,** the item groups each service asks about: `item_groups` in each service's `settings`. The sample names *iPhone* and *iPad*, and a site without those groups refuses the install, so write the customer's item groups;
- the service addresses: `allowed_urls` and each service's `endpoint_url` in `manifest.json` name the sample's test address; write your service's address;
- the handset count: `PP_QTY_ASK_ABOVE` and `PP_QTY_MOST`; blank means no limit;
- the barred numbers: `PP_BARRED_PHONES`;
- the line attribute that keeps the warranty reference: `PP_LINE_ATTRIBUTE`;
- your message gateway: the service posts the phone number and the code to `CAP_MESSAGE_URL`. With no gateway set, the till adds a customer with no code.

The till never asks the service about a quantity change on a line tracked by serial or lot, so name only groups that the retailer sells without serial numbers.

More: the [recipe](../../recipes/capture.md).

**The customer sets:** an active line attribute (**Transaction Item Attribute**) for the warranty reference, and the phone numbers the service bars.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Scan an iPhone; the till shows a warranty reference. Press Add with these details.
- With your message gateway set, add a new customer; the till asks for the code just sent to their mobile.
- We have not yet tried the Handset count service on a till, on a quantity change. It ran in the laptop tests, and the product team walked the till's side of a quantity change.
- Close the till day when you are done.

## Versions

### 0.4.2

- **The manifest asks for the new customer's phone and email** (`send_customer_contact` on `on_customer`, the only service here that reads a phone; one key sends both, and the service neither reads nor keeps the email). From release 27.1.0 a new install sends them only to a service whose manifest asks. Without the phone the service refuses every new customer: *A mobile number is needed to join.* Release 26.12.0 takes the key and sends what it sent before.
- No service here reads the cashier's sign-in name, so none asks for it (`send_cashier`).
- **In a copy, add the key to the same entry before you publish for release 27.1.0.**
- The service did not change.

### 0.4.1

- When the service is down, a new customer still goes through, with a flag on it, unless the retailer chooses to refuse it. Blank quantity limits mean no limit.

### 0.4.0

- New app makes it into an app we host, for many sites (`Hosted` in `service/app.py`, `app.json`); the service keeps the codes so that any copy can check them.

### 0.3.0

- A third capture, Handset count, asks on a quantity change (POS build 2.0.0.654 or later).
- The README says to put your service's address in the manifest before you install.

### 0.1.0

- First version in the kit: a warranty reference on scan, and a member code when a customer is added.
