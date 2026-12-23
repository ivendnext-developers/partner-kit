# S8: Estate roll-out as code

This sample writes your whole estate, meaning all your regions, prices, stores, tills and cashiers, in one file, with a script that makes iVendNext match it. Its example rolls out fifty stores and three regions from that one file. `plan` previews every change by store and field, and `apply` makes the changes (running it again changes nothing). `verify` reads everything back and goes RED on a manual edit, and `remove` takes the estate out.

**What is in it:** `estate.json` (3 regions, 51 stores), `generate_estate.py` that writes it, and `rollout.py` with `plan`, `apply`, `verify` and `remove`.

**Industries:** every industry

**When to use it:** you open or change many stores at a time, and need to see what will change before it does and prove afterwards that iVendNext matches the file.

**Door:** Configure

## Start from it

**Set in Desk first: no app needed.** Write your estate in `estate.json` and run `rollout.py` with an administrator's key; it makes the price lists, warehouses, till profiles, users and promotions over the record API.

## What to change

What a partner usually changes:

- **The estate:** `regions` (each with its price list, prices and one promotion) and `stores` (code, region, receipt format, cashier) in `estate.json`; `generate_estate.py` writes the file if you would rather not type fifty stores.
- **The till profile new stores copy:** `reference_profile`.
- **The names:** `prefix`, `promotion_prefix` and `user_prefix`, and `roles` for the cashier and manager roles.
- **Estate-wide switches:** `settings` and `reasons`.

More: the [recipe](../../recipes/estate_rollout.md).

**The customer sets:** the roles (the sample names *Retail Cashier* and *Retail Manager*), the receipt formats and the items. They must already be in the retailer's iVendNext; otherwise `plan` stops and names what is missing. Enrolling the till devices for the users the script makes is a separate step.

## Run it

```bash
PP_BASE=https://shop.example PP_KEY=… PP_SECRET=… python3 samples/s8_estate_rollout/rollout.py plan --estate samples/s8_estate_rollout/estate.json
python3 -m unittest discover -s samples/s8_estate_rollout/tests -p 'test_*.py'
```

Swap `plan` for `apply`, `verify` or `remove`. `remove` retires a store with a booked sale and does not delete it. The script keeps the reason switches' earlier values in a `state/` folder, so `remove` can put them back.

## Versions

### 1.0.1

- The script leaves out a price made for one customer, one supplier or one batch, one by the pack (*Packing Unit*) and one that has ended, and of two prices takes the one in force. In 1.0.0 it could take such a price for the price list's own and write the file's price on it.

### 1.0.0

- First version in the kit: fifty stores and three regions rolled out from one file.
