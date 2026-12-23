// S80's page under node: a small stand-in for the browser (the elements page.js reads, by id), page.js loaded with its
// functions exposed, one case run, and what the checker would see printed as JSON. Used by test_page.py; S66's
// harness is its model.
//   node page_harness.js '{"case": "save", "answers": {"save": {...}}}'
"use strict";
const fs = require("fs");
const path = require("path");
const opts = JSON.parse(process.argv[2] || "{}");
const els = {};
function El(tag, id) {
  const e = { tag, id, hidden: false, children: [], className: "", dir: "", type: "", value: "", disabled: false,
    attrs: {}, handlers: {}, _text: "",
    get textContent() { return this._text + this.children.map((c) => c.textContent || c.text || "").join(""); },
    set textContent(v) { this._text = String(v); this.children = []; },
    appendChild(c) { this.children.push(c); return c; },
    addEventListener(k, f) { (this.handlers[k] = this.handlers[k] || []).push(f); },
    setAttribute(k, v) { this.attrs[k] = v; },
    getAttribute(k) { return this.attrs[k] == null ? null : this.attrs[k]; },
    focus() { focused.push(this.id); },
    scrollIntoView() {},
    click() { (this.handlers.click || []).forEach((f) => f({ preventDefault() {} })); } };
  return e;
}
const focused = [];
global.document = { getElementById: (id) => els[id] || (els[id] = El("div", id)), createElement: (t) => El(t),
  createTextNode: (s) => ({ text: s, textContent: s }) };
global.location = { search: "", hash: "", pathname: "/cpc/hh/" };
global.history = { replaceState() {} };
const kept = {};
const store = { getItem: (k) => (k in kept ? kept[k] : null), setItem: (k, v) => { kept[k] = String(v); }, removeItem: (k) => { delete kept[k]; } };
global.sessionStorage = store;
global.localStorage = store;
global.window = {};
const answers = opts.answers || {};
const sent = [];
// an answer per verb: one for every call, or a list taken in order; "lost" fails at once, "hang" never answers
global.fetch = (url, req) => {
  const verb = url.replace("/cpc/api/", "");
  sent.push({ verb, body: JSON.parse(req.body), unsent_then: JSON.parse(kept["cpc:unsent"] || "{}") });
  let a = answers[verb];
  if (Array.isArray(a)) a = a.length ? a.shift() : undefined;
  if (a === "lost") return Promise.reject(new Error("no signal"));
  if (a === "hang") return new Promise(() => {});
  return Promise.resolve({ json: () => Promise.resolve(a || { state: "unavailable" }) });
};
if (opts.unsent) kept["cpc:unsent"] = JSON.stringify(opts.unsent);
let src = fs.readFileSync(path.join(__dirname, "..", "service", "page.js"), "utf8");
const tail = "  start();\n})();";
if (src.indexOf(tail) < 0) throw new Error("page.js's last lines moved: the harness cannot expose it");
src = src.replace(tail, "  global.__p = { drawItem, clearItem, state, warning, said, unsentAll };\n})();");
eval(src);
const P = global.__p;
P.state.user = opts.user || "ana@chain.example.com"; P.state.store = "Store 1"; P.state.competitor = "FreshMart"; P.state.t = "t";
const out = {};
const $ = (id) => document.getElementById(id);
const done = () => (els.done ? els.done.children.map((li) => ({ cls: li.className, text: li.textContent })) : []);
(async () => {
  if (opts.case === "words") {
    out.warnings = (opts.pairs || []).map(([t, o]) => P.warning(t, o));
    out.said = (opts.checks || []).map((c) => P.said(c));
  } else if (opts.case === "save") {
    P.drawItem(opts.item, opts.scanned || "");
    els.price.value = opts.price || "";
    if (opts.promotion) els.promotion.click();
    if (opts.not_stocked) els["not-stocked"].click();
    for (let i = 0; i < (opts.presses || 1); i++) {
      els.save.click();
      await new Promise((r) => setTimeout(r, 10));
      out["ask_" + i] = els.ask.hidden ? "" : els.ask.textContent;
      out["button_" + i] = els.save.textContent;
    }
    out.sent = sent;
    out.unsent = P.unsentAll();
    out.bar = $("unsent").hidden ? "" : $("unsent-words").textContent;
    out.done = done();
    out.note = $("note").hidden ? "" : $("note").textContent;
    out.focused = focused;
  } else if (opts.case === "resend") {
    $("unsent").hidden = true;
    for (let i = 0; i < (opts.taps || 1); i++) if (!$("resend").disabled) $("resend").click();
    await new Promise((r) => setTimeout(r, 20));
    out.sent = sent.map((x) => x.body.key);
    out.disabled = $("resend").disabled;
    out.unsent = Object.keys(P.unsentAll());
    out.all_kept = Object.keys(JSON.parse(kept["cpc:unsent"] || "{}"));
    out.note = $("note").hidden ? "" : $("note").textContent;
  } else if (opts.case === "find") {
    $("scan").value = opts.code;
    ($("scan-form").handlers.submit || []).forEach((f) => f({ preventDefault() {} }));
    await new Promise((r) => setTimeout(r, 20));
    out.item_hidden = $("item").hidden;
    out.item_name = $("item-name").textContent;
    out.ours = $("ours").textContent;
    out.focused = focused;
  } else if (opts.case === "not_stocked_then_scan") {
    P.drawItem(opts.item, "");
    $("not-stocked").click();
    out.disabled_after_tap = $("price").disabled;
    P.clearItem();
    out.disabled_after_next = $("price").disabled;
    out.pressed = $("not-stocked").getAttribute("aria-pressed");
  }
  process.stdout.write(JSON.stringify(out));
})();
