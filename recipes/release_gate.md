# The customer's release gate

This recipe gives a licensed customer's IT team, or an iVendNext Partner's team, one script for their release pipeline. The script, the release gate, says **red or green** before any change reaches a live site, without us watching. A change can be an app, a manifest, or a price or tax rule. The sample to copy is `samples/s12_release_gate/`: `release_gate.sh`, `record_expect.py`, an example pipeline file and the tests. The gate runs the money kit (`tools/moneykit/`) and the self-check (`tools/selfcheck/`) on your test sales, in one command.

**When to use it:** your team ships changes to a retailer's iVendNext and wants a pass or fail before every release.

## What it checks, in order

The gate shows every result, red or green.

1. **Self-check** on your app folder (and manifest). It reads your files and runs nothing. Only an app that the CitiXsys Consulting Team builds inside a retailer's iVendNext has code to check. A partner's build ships no app code into the retailer's iVendNext, so the gate skips this step and says so. (A sandboxed module does run inside iVendNext, and CitiXsys certifies it separately.)
2. **Test sales.** You keep *recorded* test sales in a file shaped like the sample's `baskets.json`. Each has a name, the lines, an optional sale discount, and the **answer you expect** (grand total and tax). The gate rings each one on your **test site** through the till's calls: the till's **preview**, the **booked** sale, and the back-office invoice that iVendNext merges it into. A test sale is **RED** if its preview and its booking differ, **or** if its booked totals differ from your recorded answer. Each test sale gets one line: the figure you expected, the figure booked and the figure previewed.
3. **Till days.** Every day the gate opened must be closed. Any day left open is RED.

The gate exits 0 only if all three are green, and 1 if any is red. It exits 2 if it could not run: a test-sales file in the wrong shape, a test server it cannot reach, or a console that rang nothing. **Exit 2 is never a pass.**

```
GATE   G002 RED "two leather cases, 10% markdown"  expected 2,339.20  booked 2,338.20  preview 2,338.20  <- diverged: grand_total: recorded answer 2339.20, booked 2338.20
GATE RESULT RED — do not release
```

## Steps

1. **Record your test sales** with their answers. Write the test sales without answers (`baskets.norecord.json`). Run the gate **once with `--record`** on a clean test site; it is green when preview = booking. Then fill the answers from that run's record. Never work them out manually:

   `python3 record_expect.py baskets.norecord.json runs/<run>.json > baskets.json`

   Re-record only when a price or tax rule you control changes.

2. **Point the script at your test server.** Only the block marked `HERE` in `release_gate.sh` is yours. It names:
   - the test server's container;
   - the command that runs a console script there;
   - where that script leaves its record;
   - the two commands that put your test-sales file onto the server and take it off (`GATE_PUT`, `GATE_RM`; Docker's `cp` and `exec` by default).

   The money kit ([`tools/moneykit/`](../tools/moneykit/README.md)) must be on that server, pointed at your site. `GATE_KIT_SCRIPT` names it the way your console does. `GATE_KIT_SETTINGS` passes its settings: `kit_dir:…;shop:…;record:…`, and only these three.

   ⚠ **Test sites only, one gate at a time.** The gate books real sales (with a simulated card) and closes real till days. Run one gate at a time on a server.

3. **Put it in the pipeline.** `samples/s12_release_gate/pipeline.example.yml` is an example for a pipeline step on a runner installed on the test server. The step's exit code is the gate's.

4. **Read the lines.** A RED test sale names itself, with both figures and the kit's words (*"grand total: till showed 2598.00, booked 2596.00"*). A red self-check lists the finding with its file and line.

## What it refuses, and why

- **Any other kit setting.** The gate refuses a kit setting other than the three above, with exit 2. So nobody can pass a setting through the gate that could ring sales or seed data.
- **A test sale with no answer.** Without `--record`, the gate refuses a test sale with no recorded answer (or a misspelled one), with exit 2. So the gate cannot pass a test sale that it checked nothing for.
- The gate names the record it reads after its run, and names its test-sales file on the server the same way. So it cannot read an old run's record, or another run's record. If you write a console command, it must still clear its one shared output file before each run, as ours does.

## Limits

- Nobody has run it yet in a real CI service, or on a test server that is not based on Docker (there, the `HERE` block's four lines change).
- We have tried it with at most five test sales in one run. Technical notes say what is covered and what is not.

## Technical notes

### Recording
On the bench, the first three test sales recorded **the same figures** as the money kit's recording a day earlier. The RED line quoted in step 4 (*"grand total: till showed 2598.00, booked 2596.00"*) is the line that the planted trap printed on the bench.

### What was proven where

- **Laptop** (`tests/test_s12.py`, stand-in iVendNext). The tests check the lines and the exit codes for every outcome:
  - all green;
  - a test sale off its recorded answer (named, with both figures);
  - a day left open, and an unknown count of open days;
  - a red self-check (the self-check's planted money fault: a hook that changes a line's rate, named in the output) and a clean one;
  - every case where the gate could not run exits 2;
  - the recorder fills answers only from a clean run;
  - the kit's settings reach the console, one step each, before the gate's steps, and the gate refuses a setting that could ring sales or seed data.
- **Our test bench.** The bench driver runs `release_gate.sh` itself, with the money kit read from `tools/moneykit/` and the bench's site file passed as a setting. Results:
  - green on 5 test sales and a clean app, each line with equal expected, booked and previewed figures;
  - a recorded answer **one unit off** turns exactly that test sale red and names it;
  - with the money kit's planted trap installed, **every test sale turns red**, and the self-check on the trap's folder is red and names the money rule;
  - with the trap uninstalled, it is green again;
  - a bad test-sales file, an unreachable bench and a missing file each exit 2;
  - the count of POS days not truly closed is 0 after every run, and on the whole bench at the end.
- ⚠ **Not proven:**
  - a customer's real pipeline (no CI service has run the example file);
  - a bench that is not based on Docker, as ours is (the `HERE` block's four lines are what changes);
  - more than 5 test sales in one run. We rang only 5, so a run long enough for the kit to close a day (every 40 sales) is also untested;
  - a test sale that iVendNext refuses (for example, a discount that needs a manager) shows RED with iVendNext's words, but the bench did not test it;
  - offline behavior;
  - drift in the merged back-office invoice against a baseline (the gate checks only that iVendNext merged the sale).
