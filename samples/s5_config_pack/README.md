# S5: Configuration pack

The configuration pack sets up four things iVendNext already has, with no code. With it, the till asks for and keeps a coded reason, tracks a phone by its IMEI, captures one more detail per line, and prices members differently. The whole set-up is one data file, which a script applies. So a partner can test it and repeat it for the next retailer.

![The gold member's 10%: the discount shows in the till's totals](screenshots/01_member_price.png)

**Industries:** Electronics and phones

**When to use it:** what the retailer needs is already in iVendNext and only has to be switched on and filled in.

## Start from it

**Set in Desk first: no app needed.** You can make the same settings manually in iVendNext Desk, or apply them from `config.json` with `apply_config.py` and an administrator's API key.

## What to change

What a partner usually changes:

- `reasons` and `reason_flags` in `config.json`: the reason codes (void, item return, sale return, sale discount, item discount) and the matching switches.
- `imei_item`: the item to track by IMEI, its price and its IMEIs.
- `line_attribute`: the line detail and its pattern.
- `member_tiers`: the member group and its discount.

The sample's names start with `PP CFG` only so that the sample's test can find them again; use the retailer's names. If you run it twice, nothing doubles. Add `--remove` to undo it (the item, its price, the unsold serial numbers and the received stock stay).

More: the [recipe](../../recipes/configure_no_code.md).

In a package these rows go under `records` ([the manifest recipe](../../recipes/manifest.md)); the engine's settings (Retail Setting, Stock Settings), a Stock Entry and a Customer stay here.

**The customer sets:** a default Company in iVendNext, which a sale of a serial-tracked item takes its company from, and an API key from a user who may edit these records (System Manager, Retail Manager, Item Manager, Stock Manager and Sales Master Manager together are enough).

## Run it

```bash
PP_BASE=https://shop.example PP_KEY=<api key> PP_SECRET=<api secret> python3 samples/s5_config_pack/apply_config.py
```

## Versions

### 1.0.0

- First version in the kit: reasons, IMEI, a line detail and member pricing, set as configuration.
