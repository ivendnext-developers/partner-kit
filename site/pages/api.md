# API reference

This page lists every record call that the kit's samples make to a retailer's iVendNext, with one section per address. It comes from the kit's API description ([`api/openapi.yaml`](../../api/openapi.yaml)), and the site builds it from that file, so the two cannot disagree. The few calls that are not record calls are on other pages. The `ivendnext_mpos.api.v1` methods, which are the engine's functions under iVendNext names, are listed in [`api/README.md`](../../api/README.md). The event feed is in its recipe.

**Everything you can call.** [What you can use](map.md) is the developer's map: every endpoint your app calls and every one iVendNext calls on your service, everything a manifest can add and every screen. [Record types](site:records/index.html) gives each record type an app reads or writes with its fields: which are required, which are read-only, and what each links to.

**How every call signs in.** Each call runs as your app's integration user, which is a separate user in the retailer's iVendNext for your app alone. The call carries that user's key in one header: `Authorization: token <api key>:<api secret>`. It sees only what that user's role allows: a record the role cannot read answers `403`, and a missing one answers `404`. The address is the retailer's site, `https://<site>`. [Security and the handshake](security.md) says how your app gets the user and its key.

**Try them.** `api/collection/run.sh` sends every call with `curl` alone, against your sandbox.

{{api: reference}}
