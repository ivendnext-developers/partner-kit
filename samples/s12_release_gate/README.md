# S12: The customer's release gate

This sample is one script that reports red or green before a change reaches a live site. Before every release of an app, a manifest, a price or a tax rule, the customer's team or the partner's team runs it against a test site, which is a copy of the retailer's iVendNext. The script rings the sales you recorded and checks that each preview total matches the booked total. It also runs the self-check on your app. It exits 0 only if every check is green, 1 if any check is red, and 2 if it could not run.

**Industries:** every industry

**When to use it:** before every release, in your pipeline, against a test site.

**Door:** Outside app

## Start from it

**Copy by hand: not an app made here.** Copy this folder into the repository of your release pipeline. Nothing is installed on any retailer's site.

## What to change

What a partner usually changes:

- `baskets.json`: the sales you want to test, with the totals you expect. Write `baskets.norecord.json` and run the script once with `--record` on a clean test site. Then fill in the expected answers with `record_expect.py`. Record again only when a price or tax rule that you control changes.
- the block marked `HERE` in `release_gate.sh`: the details of your test site. It is the only part that a customer changes.
- `pipeline.example.yml`: the script as a pipeline job.

More: the [recipe](../../recipes/release_gate.md).

**The customer sets:** a test site. A test site is a copy of the retailer's iVendNext where booking sales and closing till days does no harm. It needs the [money kit](../../tools/moneykit/README.md) on its server, and a site file that names a cashier, an enrolled device, a POS profile and a terminal. The script reads that file through `GATE_KIT_SETTINGS`.

## Run it

```bash
cd samples/s12_release_gate
./release_gate.sh --baskets baskets.json --app path/to/your/app
```

Run it only on a test site, because it books sales and closes till days. If a till day is left open, the run is red.

## Versions

### 1.0.0

- First version in the kit: the customer's release gate, which reports red or green before a change reaches a live site.
