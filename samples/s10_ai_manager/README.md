# S10: The manager's AI assistant

This sample lets a store or area manager ask an AI assistant for something in plain words, such as "what sold in the Store 1 store yesterday?" or "put the 10% off AirPods promotion on". The assistant reads and changes iVendNext through our MCP server, with the manager's key. MCP (Model Context Protocol) is an open standard that lets an AI assistant call tools. The assistant only reads unless the operator of the server allows writes, and it makes no change until the manager says yes.

![The till's price for AirPods before the manager's yes](screenshots/01_till_before.png)

**What is in it:** `profile_read.json` (6 tools, 3 record types), `profile_writes.json` (adds switching a promotion on or off and changing a price-list row) and `assistant.py`, a scripted stand-in for the AI.

**Industries:** every industry

**When to use it:** a manager wants to ask *"what sold in the Store 1 store yesterday?"* or say *"put the 10% off AirPods promotion on"* in plain words.

**Door:** Outside app

## Start from it

**Copy by hand: not an app made here.** Copy this folder's two profiles into your repository. Then start the server in `tools/mcp_server/` with the profile you choose, and connect the AI assistant you use.

## What to change

What a partner usually changes:

- **What it may read:** the tools and record types in `profile_read.json`.
- **What it may change:** `profile_writes.json`, started with `--writes`. If the retailer runs price approvals, leave *Item Price* out of the writes: a price changed here does not go through those approvals.
- **The assistant:** `assistant.py` is a scripted stand-in, not an AI. Pick an assistant that asks before it calls a tool marked as changing things: `confirm: true` is the assistant's promise that the manager said yes. The server cannot check that a person said it.

More: the [recipe](../../recipes/ai_manager.md).

**The customer sets:** the manager's role and key. The administrator gives the manager's user a role that can read sales, closings, stock, till profiles, items, prices and promotions. The role writes promotions and price rows only if the manager may change them. The administrator then generates the key in **API Access**. The assistant can never do more than that role allows. Everything that the key can read goes to the customer's AI provider.

## Run it

```bash
python3 -m unittest discover -s samples/s10_ai_manager/tests -p 'test_*.py'
IVN_BASE=https://shop.example python3 tools/mcp_server/server.py --http localhost:8130 --profile samples/s10_ai_manager/profile_read.json
```

## Versions

### 1.0.1

- A price change finds the price list's own price. A price made for one customer, one supplier or one batch is never the one it shows or changes, even when it is the item's only one. Nor is one by the pack, or one that has ended. Where the price it would change starts later, it says from which day. The profiles tell a real assistant the same.

### 1.0.0

- First version in the kit: the manager's AI assistant.
