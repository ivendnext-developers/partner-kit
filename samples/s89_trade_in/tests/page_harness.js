// S89's page under node: a small stand-in for the browser, page.js loaded, a list of steps done one after another, and what the
// cashier would see after each printed as JSON. Used by test_page.py; S86's harness is its model.
//   node page_harness.js '{"steps": [{"scan": "IMEI1"}], "answers": {"scan": [{…}]}}'
"use strict";
const fs = require("fs"), path = require("path"), opts = JSON.parse(process.argv[2] || "{}"), els = {}, sent = [], posted = [], timers = [];
function El(tag, id) {
  return { tag, id, hidden: false, children: [], className: "", dir: "", type: "", value: "", disabled: false, attrs: {}, handlers: {}, _text: "",
    get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); }, set textContent(v) { this._text = String(v); this.children = []; },
    appendChild(c) { this.children.push(c); return c; }, addEventListener(k, f) { (this.handlers[k] = this.handlers[k] || []).push(f); }, setAttribute(k, v) { this.attrs[k] = v; },
    focus() {}, select() { this.chosen = this.value; }, querySelector() { return $("find-button"); }, fire(k, ev) { (this.handlers[k] || []).forEach((f) => f(ev || { preventDefault() {} })); } };
}
const $ = (id) => els[id] || (els[id] = El("div", id));
["note", "deal", "wait", "ready", "pick", "model", "grades", "worth"].forEach((id) => { $(id).hidden = true; });
global.document = { getElementById: $, createElement: (t) => El(t), createElementNS: (_, t) => El(t), addEventListener() {} };
global.location = { hash: "hash" in opts ? opts.hash : "#ctx=" + Buffer.from(JSON.stringify({ theme: {}, sale: { store: "Ñandú" } })).toString("base64url") + ".sig", pathname: "/trd/" };
global.history = { replaceState(a, b, to) { global.location.hash = ""; global.location.to = to; } };
global.window = { parent: { postMessage(m) { posted.push(m); } } };
const later = global.setTimeout;
global.setTimeout = (f, ms) => { if (ms < 100) return later(f, ms); timers.push({ f, ms }); return timers.length; };
global.clearTimeout = (n) => { if (timers[n - 1]) timers[n - 1].f = null; };
const answers = opts.answers || {};
global.fetch = (url, req) => {
  const verb = url.replace("/trd/api/", ""); sent.push(Object.assign({ verb }, JSON.parse(req.body)));
  const a = (answers[verb] || []).shift();
  return a === "lost" ? Promise.reject(new Error("no signal")) : Promise.resolve({ json: () => Promise.resolve(a || { state: "open", at: "shop.example" }) });
};
const settle = () => new Promise((r) => later(r, 6));
function seen() {
  const on = ["scan", "deal", "wait", "ready"].filter((id) => !$(id).hidden);
  return { on, note: $("note").hidden ? "" : $("note").textContent, models: $("pick").hidden ? [] : $("models").children.map((c) => c.textContent), model: $("model").hidden ? "" : $("model-name").textContent, grades: $("grades").hidden ? [] : $("grade-list").children.map((c) => c.textContent),
    value: $("worth").hidden ? null : $("value").value, off: $("take").disabled, title: $("wait-title").textContent, what: $("wait-what").textContent, cancel: !$("cancel").hidden, amount: $("ready-value").textContent, number: $("number").textContent, bars: $("bars").children.length, next: $("next").textContent };
}
(async () => {
  eval(fs.readFileSync(path.join(__dirname, "..", "service", "page.js"), "utf8"));
  await settle();
  const after = [seen()];
  for (const s of opts.steps || []) {
    if (s.scan != null) { const b = $("serial"); b.value = b.chosen === b.value ? s.scan : b.value + s.scan; b.chosen = null; $("scan").fire("submit"); }       // as a scanner types: over what is chosen, else after it
    if (s.find != null) { $("find").value = s.find; $("find").fire("input"); }
    if (s.model != null) $("models").children[s.model].fire("click");
    if (s.grade != null) $("grade-list").children[s.grade].fire("click");
    if (s.value != null) $("value").value = s.value;
    for (let i = 0; i < (s.take || 0); i++) $("deal").fire("submit");
    if (s.press) $(s.press).fire("click");
    if (s.later) { const due = timers.filter((t) => t.f && t.ms < 10000); due.forEach((t) => { const f = t.f; t.f = null; f(); }); }
    await settle();
    after.push(seen());
  }
  process.stdout.write(JSON.stringify({ after, sent, posted, to: global.location.to, bars: (opts.bars || []).map((d) => global.window.trdBars(d)) }));
})();
