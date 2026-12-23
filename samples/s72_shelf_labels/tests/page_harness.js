// S72's page under node: a small stand-in for the browser (the elements page.js reads, by id), page.js run whole, the
// steps of one case played as a person would, and what they would see after each printed as JSON. Used by test_page.py;
// S80's harness is its model.
//   node page_harness.js '{"answers": {"find": {...}}, "steps": [["scan", "5000001"], ["tap", "right"]]}'
"use strict";
const fs = require("fs");
const path = require("path");
const opts = JSON.parse(process.argv[2] || "{}");
const els = {}, focused = [], sent = [];
function El(tag, id) {
  return { tag, id, hidden: false, children: [], className: "", dir: "", type: "", value: "", disabled: false, attrs: {}, handlers: {}, _text: "",
    get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); },
    set textContent(v) { this._text = String(v); this.children = []; },
    appendChild(c) { this.children.push(c); return c; },
    insertBefore(c, at) { this.children.splice(this.children.indexOf(at), 0, c); return c; },
    addEventListener(k, f) { (this.handlers[k] = this.handlers[k] || []).push(f); },
    setAttribute(k, v) { this.attrs[k] = v; },
    getAttribute(k) { return this.attrs[k] == null ? null : this.attrs[k]; },
    focus() { focused.push(this.id); },
    scrollIntoView() {},
    fire(k) { (this.handlers[k] || []).forEach((f) => f({ preventDefault() {}, key: "" })); } };
}
const $ = (id) => els[id] || (els[id] = El("div", id));
const storage = (kept) => ({ getItem: (k) => (k in kept ? kept[k] : null), setItem: (k, v) => { kept[k] = String(v); }, removeItem: (k) => { delete kept[k]; } });
const kept = Object.assign({}, opts.kept || {}), tab = {};
const keys = [];
global.document = { getElementById: $, createElement: (t) => El(t), activeElement: null, addEventListener: (k, f) => { if (k === "keydown") keys.push(f); } };
global.location = { hash: "#ctx=signed", pathname: "/slp/desk/" };
global.history = { replaceState() {} };
global.sessionStorage = storage(tab);
global.localStorage = storage(kept);
global.window = {};
const user = opts.user || "ana@chain.example.com";
const answers = Object.assign({ open: { state: "open", t: "t", user, stores: opts.stores || ["Store 1"], lang: "en" } }, opts.answers || {});
let keptWhenSent = [];
// an answer per verb: one for every call, or a list taken in order; "lost" fails at once, "hang" never answers, a number of
// milliseconds before the answer as [ms, answer]
global.fetch = (url, req) => {
  const verb = url.replace("/slp/api/", ""), body = JSON.parse(req.body);
  if (verb !== "open") { sent.push(Object.assign({ verb }, body)); if (verb === "save") keptWhenSent.push(body.key in JSON.parse(kept["slp:unsent"] || "{}")); }
  let a = answers[verb];
  if (Array.isArray(a) && !(typeof a[0] === "number")) a = a.length ? a.shift() : undefined;
  let ms = 0;
  if (Array.isArray(a)) { ms = a[0]; a = a[1]; }
  if (a === "lost") return Promise.reject(new Error("no signal"));
  if (a === "hang") return new Promise(() => {});
  if (a === "keep") a = { state: "saved", again: 0, check: { answer: body.answer, till_price: typeof body.till === "number" ? body.till : 0,
    label_price: body.answer === "Wrong" ? parseFloat(body.price) : 0, item: body.item, item_name: body.item_name, unit: body.unit, currency: body.currency } };
  return new Promise((r) => setTimeout(() => r({ json: () => Promise.resolve(a || { state: "unavailable" }) }), ms));
};
eval(fs.readFileSync(path.join(__dirname, "..", "service", "page.js"), "utf8"));
const wait = (ms) => new Promise((r) => setTimeout(r, ms || 15));
const words = (id) => ($(id).hidden ? "" : $(id).textContent);
function see() {
  return { note: words("note"), item: $("item").hidden ? null : { name: words("item-name"), price: $("priced").hidden ? "" : words("price-now") + " " + words("unit-now"),
      why: words("why"), right: !$("right").hidden, wrong: $("wrong").hidden ? "" : $("wrong").textContent, others: $("others").hidden ? [] : $("others").children.slice(1).map((b) => b.textContent),
      price_form: !$("price-form").hidden, hint: !$("hint").hidden, ask: words("ask"), save: $("save").textContent },
    checks: $("checks").children.map((li) => li.children[0].textContent), open: $("open").children.map((b) => b.textContent),
    found: $("found").children.slice(1).map((b) => b.textContent), stores: $("pick-store").hidden ? [] : $("stores").children.map((b) => b.textContent),
    count: words("count"), resend: !$("resend").hidden, done_off: $("done").disabled, result: $("result").hidden ? [] : $("result").children.map((p) => p.textContent),
    focused: focused[focused.length - 1], unsent: Object.keys(JSON.parse(kept["slp:unsent"] || "{}")).length };
}
(async () => {
  await wait();
  const out = [];
  for (const [what, a, b] of opts.steps || []) {
    if (what === "scan") { $("scan").value = a; $("scan-form").fire("submit"); }
    else if (what === "tap") $(a).fire("click");
    else if (what === "type") { $("price").value = a; $("price").fire("input"); }
    else if (what === "save") $("price-form").fire("submit");
    else if (what === "pick") $(a).children.filter((c) => c.tag === "button")[b || 0].fire("click");
    else if (what === "back") $("checks").children[a].children[1].fire("click");
    else if (what === "key") { document.activeElement = b ? { tagName: b } : null; focused.push("nowhere"); keys.forEach((f) => f(Object.assign({ key: a }))); }
    else if (what === "hours") { const t = Date.now; Date.now = () => t() + a * 3600000; }
    await wait(what === "wait" ? a : what === "now" ? 0 : 15);
    out.push(see());
  }
  const p = global.window.slpPage;
  process.stdout.write(JSON.stringify({ seen: out, sent, kept_first: keptWhenSent, kept, warnings: (opts.pairs || []).map(([l, t, d]) => p.warning(l, t, d)) }));
  process.exit(0);
})();
