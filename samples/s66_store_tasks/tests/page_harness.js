// S66's page under node: a small stand-in for the browser (the elements page.js reads, by id), page.js loaded with its
// drawing functions exposed, one case run, and what the colleague would see printed as JSON. Used by test_page.py.
//   node page_harness.js '{"case": "finish", "mode": "run", "run": {...}}'
"use strict";
const fs = require("fs");
const path = require("path");
const opts = JSON.parse(process.argv[2] || "{}");
const els = {};
const scrolled = [];
function El(tag, id) {
  const e = { tag, id, hidden: false, children: [], className: "", dir: "", type: "", value: "", disabled: false,
    attrs: {}, handlers: {}, _text: "",
    get textContent() { return this._text + this.children.map((c) => c.textContent || c.text || "").join(""); },
    set textContent(v) { this._text = String(v); this.children = []; },
    appendChild(c) { this.children.push(c); return c; },
    addEventListener(k, f) { (this.handlers[k] = this.handlers[k] || []).push(f); },
    setAttribute(k, v) { this.attrs[k] = v; },
    scrollIntoView() { scrolled.push(this); },
    click() { (this.handlers.click || []).forEach((f) => f()); } };
  return e;
}
global.document = { getElementById: (id) => els[id] || (els[id] = El("div", id)), createElement: (t) => El(t),
  createTextNode: (s) => ({ text: s, textContent: s }) };
global.location = { search: "", hash: "", pathname: "/tsk/hh/" };
global.history = { replaceState() {} };
const kept = {};
global.sessionStorage = { getItem: (k) => kept[k] || null, setItem: (k, v) => { kept[k] = v; }, removeItem: (k) => { delete kept[k]; } };
global.localStorage = global.sessionStorage;
let toTop = 0;
global.window = { scrollTo() { toTop += 1; } };
const answers = opts.answers || {};
global.fetch = (url) => Promise.resolve({ json: () => Promise.resolve(answers[url.replace("/tsk/api/", "")] || { state: "unavailable" }) });
if (opts.case === "phone") global.fetch = (url, req) => {       // a stand-in service that keeps what arrives; "off" loses the call, "slow" holds it until "arrive"
  if (site.net === "slow") return new Promise((ok, no) => site.held.push(() => global.fetch(url, req).then(ok, no)));
  const b = JSON.parse(req.body), verb = url.replace("/tsk/api/", "");
  if (site.net === "off") return Promise.reject(new Error("offline"));
  if (verb === "runs") return Promise.resolve({ json: () => Promise.resolve({ state: "ok", runs: [] }) });
  const row = site.run.rows.find((x) => x.name === b.row);
  site.got.push([verb, b.row, verb === "photo" ? b.image : b.answer]);
  if (site.net === "refuse") return Promise.resolve({ json: () => Promise.resolve({ state: "refused", why: "No." }) });
  if (verb === "photo") { row.photo = true; if (row.kind === "Photo") row.result = "In order"; }
  else { row.answer = b.answer; row.result = b.answer === "No" ? "Finding" : "In order"; }
  return Promise.resolve({ json: () => Promise.resolve({ state: "saved", run: JSON.parse(JSON.stringify(site.run)) }) });
};
const site = { net: "on", got: [], held: [], run: JSON.parse(JSON.stringify(opts.run || null)) };
let src = fs.readFileSync(path.join(__dirname, "..", "service", "page.js"), "utf8");
const tail = "  start();\n})();";
if (src.indexOf(tail) < 0) throw new Error("page.js's last lines moved: the harness cannot expose it");
src = src.replace(tail, "  global.__p = { drawRun, toNext, say, state, openStore, photos, going, unsentBar };\n})();");
if (opts.case === "phone") {                   // no canvas under node: the picture is its file's own words
  const at = "  function shrink(file) {\n";
  if (src.indexOf(at) < 0) throw new Error("page.js's shrink moved: the harness cannot stand in for it");
  src = src.replace(at, at + "    return Promise.resolve(file);\n");
}
eval(src);
const P = global.__p;
P.state.mode = opts.mode || "run";
P.state.user = opts.user || "ana@chain.example.com";
function rowsOut() {
  return els.rows.children.map((li) => ({ cls: li.className, text: li.textContent,
    msg: (li.children.find((c) => c.className === "tsk-q-msg") || {}).textContent || "" }));
}
function inputOf(i) {
  const act = els.rows.children[i].children.find((c) => c.className === "tsk-q-act");
  return act.children.find((c) => c.tag === "input");
}
const out = {};
const $ = (id) => document.getElementById(id);
const run = opts.run;
if (opts.case === "draw") {
  if (opts.say) P.say(run.rows[opts.say.row], opts.say.words);
  P.drawRun(run);
  out.progress = $("progress").textContent;
  out.finish_hidden = $("finish").hidden;
  out.finish_words = $("finish-words").textContent;
  out.rows = rowsOut();
  out.shut = els.rows.children.flatMap((li) => li.children.find((c) => c.className === "tsk-q-act").children.map((c) => !!c.disabled));
  P.drawRun(run);                            // the next draw: a message is said once
  out.rows_again = rowsOut();
} else if (opts.case === "type") {
  P.drawRun(run);
  const box = inputOf(opts.row);
  out.typed = opts.typed.map((v) => { box.value = v; (box.handlers.input || []).forEach((f) => f()); return box.value; });
  out.inputMode = box.inputMode;
} else if (opts.case === "list") {
  P.openStore("Store 1");
  setTimeout(() => {
    out.cards = $("runs").children.map((b) => b.textContent);
    process.stdout.write(JSON.stringify(out));
  }, 20);
} else if (opts.case === "notyet") {
  P.drawRun(run);
  const before = scrolled.length;
  P.drawRun(run);                            // a redraw after a tap: the Not yet line stays, the page does not move
  out.note = $("note").textContent;
  out.scrolled_on_redraw = scrolled.length - before;
} else if (opts.case === "keep") {
  P.drawRun(run);
  inputOf(0).value = "4"; inputOf(1).value = "-";
  P.say(run.rows[1], "Type a number.");
  P.drawRun(run);                            // a redraw of the same run (a photo saved on another item, a refusal)
  out.boxes = [inputOf(0).value, inputOf(1).value];
} else if (opts.case === "next") {
  P.drawRun(run);
  P.toNext(run);
  out.scrolled = scrolled.map((e) => els.rows.children.indexOf(e));
  out.to_top = toTop;
} else if (opts.case === "done") {
  P.drawRun(run);
  $("done").click();
  out.note_now = $("note").hidden ? "" : $("note").textContent;
  out.scrolled = scrolled.map((e) => els.rows.children.indexOf(e));
  out.rows = rowsOut();
  setTimeout(() => {
    out.note_after = $("note").hidden ? "" : $("note").textContent;
    out.note_class = $("note").className;
    out.run_hidden = $("run").hidden;
    process.stdout.write(JSON.stringify(out));
  }, 20);
}
if (opts.case === "phone") (async () => {      // what a colleague does, in order: tap, type, photo, resend, done, close (the page opened again)
  P.drawRun(site.run);
  const act = (i) => els.rows.children[i].children.find((c) => c.className === "tsk-q-act").children;
  out.steps = [];
  for (const [what, i, v] of opts.steps) {
    if (what === "net") site.net = i;
    else if (what === "tap") act(i).find((c) => c._text === v).click();
    else if (what === "type") inputOf(i).value = v;
    else if (what === "save") act(i).find((c) => c._text === "Save").click();
    else if (what === "photo") { act(i)[act(i).length - 1].click(); $("camera").files = [v]; $("camera").onchange(); }
    else if (what === "resend" || what === "done" || what === "back") $(what).click();
    else if (what === "arrive") {              // all the calls held, or the one at v alone: with the signal back, or as i says
      const slow = site.net; site.net = i || "on";
      (v == null ? site.held.splice(0) : site.held.splice(v, 1)).forEach((f) => f());
      if (v != null) site.net = slow;
    }
    else if (what === "close") { [P.photos, P.going].forEach((o) => Object.keys(o).forEach((k) => delete o[k])); P.state.drawn = null; P.drawRun(JSON.parse(JSON.stringify(site.run))); P.unsentBar(); }
    await new Promise((ok) => setTimeout(ok, 5));
    out.steps.push({ bar: $("unsent").hidden ? "" : $("unsent-words").textContent, note: $("note").hidden ? "" : $("note").textContent,
      left: els.rows.children.map((li) => li.children.filter((c) => c.className === "tsk-q-unsent").map((c) => c._text).join(" + ")),
      said: els.rows.children.map((li) => (li.children.find((c) => c.className === "tsk-q-msg") || {})._text || ""),
      boxes: els.rows.children.map((li) => (li.typed ? li.typed.value : null)), run_hidden: $("run").hidden });
  }
  out.got = site.got;
  process.stdout.write(JSON.stringify(out));
})();
if (!["done", "list", "phone"].includes(opts.case)) process.stdout.write(JSON.stringify(out));
