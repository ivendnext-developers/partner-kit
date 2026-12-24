/* S89 — the trade-in page. The till opens it as a sheet over the sale with a signed context in the address's fragment (#ctx=…).
   The page holds no secret: it takes the context out of the address bar and sends it with each call, and the service checks it.
   Every value shown comes from the service; what the cashier agreed is one amount, sent once. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var WAIT_MS = 45000, LOOK_MS = 4000;
  var state = { ctx: "", at: "", found: null, row: null, grade: null, trade: "", busy: false, timer: null };

  function show(id, on) { $(id).hidden = !on; }
  function note(words) { $("note").textContent = words || ""; show("note", !!words); }
  function make(tag, cls, words) { var el = document.createElement(tag); if (cls) el.className = cls; if (words != null) el.textContent = String(words); el.dir = "auto"; return el; }
  function money(v, of) {
    of = of || state.found;
    try { return new Intl.NumberFormat("en-US", { style: "currency", currency: of.currency, minimumFractionDigits: of.decimals, maximumFractionDigits: of.decimals }).format(v); }
    catch (e) { return of.currency + " " + Number(v).toFixed(of.decimals); }
  }

  /* ── Code 128, set C: two digits a symbol, so 16 digits print short enough to scan off a phone ── */
  var BARS = ("212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 122132 122231 113222 123122 123221 223211 221132 221231 213212 " +
    "223112 312131 311222 321122 321221 312212 322112 322211 212123 212321 232121 111323 131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 113123 " +
    "113321 133121 313121 211331 231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 314111 221411 431111 111224 111422 121124 121421 141122 141221 112214 " +
    "112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 111242 121142 121241 114212 124112 124211 411212 421112 421211 212141 214121 412121 111143 111341 " +
    "131141 114113 114311 411113 411311 113141 114131 311141 411131 211412 211214 211232 2331112").split(" ");
  function bars(digits) {
    var codes = [105], sum = 105;
    for (var i = 0; i < digits.length; i += 2) { var c = +digits.substr(i, 2); codes.push(c); sum += c * codes.length - c; }
    codes.push(sum % 103, 106);
    return codes.map(function (c) { return BARS[c]; }).join("");
  }
  function draw(digits) {
    var svg = $("bars"), x = 10, ns = "http://www.w3.org/2000/svg", widths = bars(digits);
    svg.textContent = "";
    for (var i = 0; i < widths.length; i++) {
      if (i % 2 === 0) {
        var r = document.createElementNS(ns, "rect");
        r.setAttribute("x", x); r.setAttribute("y", 0); r.setAttribute("width", widths[i]); r.setAttribute("height", 60); r.setAttribute("fill", "#000");
        svg.appendChild(r);
      }
      x += +widths[i];
    }
    svg.setAttribute("viewBox", "0 0 " + (x + 10) + " 60"); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("shape-rendering", "crispEdges");
  }

  /* ── the steps ── */
  function clear() { ["scan", "deal", "wait", "ready"].forEach(function (id) { show(id, false); }); clearTimeout(state.timer); }
  function start_again(why) { clear(); state.trade = ""; state.found = state.row = state.grade = null; show("scan", true); note(why); $("serial").select(); $("serial").focus(); }
  function models() {
    var want = $("find").value.trim().toLowerCase(), box = $("models"), n = 0;
    box.textContent = "";
    state.found.models.forEach(function (m) {
      if (n >= 30 || (want && m.model.toLowerCase().indexOf(want) < 0)) return;
      n++;
      var b = make("button", "ivn-btn", m.model); b.type = "button";
      b.addEventListener("click", function () { choose(m); });
      box.appendChild(b);
    });
    if (!n) box.appendChild(make("p", "trd-small", "No model with this name on your trade-in price list."));
  }
  function choose(m) {
    state.row = m; state.grade = null;
    show("pick", false); show("model", true); show("other", state.found.models.length > 1); $("model-name").textContent = m.model;
    show("worth", false); note("");
    var box = $("grade-list"); box.textContent = "";
    m.grades.forEach(function (g) {
      var b = make("button", "trd-grade"), words = make("span", "", g.grade); b.type = "button";
      words.appendChild(make("small", "", g.about)); b.appendChild(words); b.appendChild(make("strong", "", money(g.value)));
      b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", function () {
        state.grade = g;
        Array.prototype.forEach.call(box.children, function (x) { x.setAttribute("aria-pressed", String(x === b)); });
        $("currency").textContent = state.found.currency; $("value").value = Number(g.value).toFixed(state.found.decimals);
        $("listed").textContent = "On your price list: " + money(g.value) + ". Type another value if you agree one.";
        show("worth", true); note("");
      });
      box.appendChild(b);
    });
    show("grades", true);
  }
  function deal(a) {
    clear(); state.found = a; show("deal", true); note("");
    $("device").textContent = a.serial; show("model", false); show("grades", false); show("worth", false);
    if (a.models.length === 1) { show("pick", false); choose(a.models[0]); return; }
    show("pick", true); $("find").value = ""; models(); $("find").focus();
  }
  function waiting(a) {
    clear(); note(""); state.trade = a.trade; show("wait", true);
    var working = a.state === "working";
    $("wait-title").textContent = working ? "Taking it in…" : !a.own_step && a.at_step === "Waiting for a manager" ? "Waiting for a manager" : !a.own_step && a.at_step === "Approved" ? "Approved. Taking it in…" : "Waiting at the step " + a.at_step;
    $("wait-what").textContent = working ? "Device " + a.serial + " at " + money(a.value, a) + ". If this stays, close the page, press Trade-in again in a few minutes and scan the device: the credit's number shows then. Keep the device." :
      "Device " + a.serial + " at " + money(a.value, a) + ". Fetch a store manager: they approve it in iVendNext Desk, under Trade-in. You may close this page meanwhile: press Trade-in again and scan the device to go on.";
    show("cancel", !working); $("cancel").disabled = false;
    state.timer = setTimeout(function () { post("look", { trade: a.trade }).then(function (b) { if (state.trade === a.trade && !state.busy) go(b, true); }); }, LOOK_MS);
  }
  function ready(a) {
    clear(); note(""); show("ready", true);
    $("ready-value").textContent = money(a.value, a); $("number").textContent = a.card.replace(/(\d{4})(?=\d)/g, "$1 "); draw(a.card);
    $("next").textContent = a.on_sale ? "Press Done, then Apply. At Checkout, press Gift Card and scan the photo or type the number: it is also in the sale's details."
      : "The number is not on the sale. Write it down, or close this page, press Trade-in again and scan the device once more.";
  }
  /* what every call answers; ``looking`` is the page asking by itself: a call that did not get through is asked again */
  function go(a, looking) {
    if (a.state === "value") return deal(a);
    if (a.state === "ready") return ready(a);
    if (a.state === "waiting" || a.state === "working") return waiting(a);
    if (a.state === "ended") return start_again(a.why);
    if (looking && a.state === "no") { note(a.why); state.timer = setTimeout(function () { post("look", { trade: state.trade }).then(function (b) { if (state.trade && !state.busy) go(b, true); }); }, LOOK_MS); return; }
    note(a.why);
    if (a.state === "late" || a.state === "unknown") { clear(); return; }
    if (!$("scan").hidden) { $("serial").select(); $("serial").focus(); }        /* the next scan takes the place of the one refused */
  }

  /* ── the service ── */
  function post(verb, body) {
    body.ctx = state.ctx; body.at = state.at;
    var stop = window.AbortController ? new AbortController() : null, timer = stop ? setTimeout(function () { stop.abort(); }, WAIT_MS) : null;
    return fetch("/trd/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), credentials: "omit", cache: "no-store", signal: stop ? stop.signal : undefined })
      .then(function (r) { return r.json(); })
      .catch(function () { return { state: "no", why: "Trade-in can't be taken in right now. Try again in a minute." }; })
      .then(function (a) { if (timer) clearTimeout(timer); return a; });
  }
  function ask(verb, body, button) {              /* one press, one call: the button is off until the answer */
    if (state.busy) return;
    state.busy = true; button.disabled = true;
    return post(verb, body).then(function (a) { state.busy = false; button.disabled = false; go(a); return a; });
  }

  $("scan").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var t = $("serial").value.trim();
    if (!t || state.busy) return;
    note("Looking…");
    ask("scan", { serial: t }, $("scan").querySelector("button"));
  });
  $("find").addEventListener("input", models);
  $("find").addEventListener("keydown", function (ev) { if (ev.key === "Enter") ev.preventDefault(); });
  $("again").addEventListener("click", function () { start_again(""); });
  $("other").addEventListener("click", function () { deal(state.found); });
  $("deal").addEventListener("submit", function (ev) {
    ev.preventDefault();
    if (!state.grade || state.busy) return;
    var v = $("value").value.replace(/\s/g, "");
    if (!/^\d+([.]\d+)?$/.test(v)) { note("Type the value in digits, with a point before the decimals: 1250.50"); return; }
    note("Taking it in…");
    ask("take", { serial: state.found.serial, row: state.row.row, grade: state.grade.grade, value: v }, $("take"));
  });
  $("cancel").addEventListener("click", function () { clearTimeout(state.timer); ask("cancel", { trade: state.trade }, $("cancel")); });
  $("done").addEventListener("click", function () { window.parent.postMessage({ type: "ivendnext:done" }, "*"); });
  document.addEventListener("click", function (ev) { if (!$("scan").hidden && !ev.target.closest("button, input, label")) $("serial").focus(); });

  function start() {
    var m = /(?:^#|&)ctx=([^&]+)/.exec(location.hash || "");
    if (!m) { clear(); note("Close this page and press Trade-in again."); return; }
    state.ctx = decodeURIComponent(m[1]);
    history.replaceState(null, "", location.pathname);
    try {          /* the till's colors only: the service checks the context, and the kit checks each value */
      var seen = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(state.ctx.split(".")[0].replace(/-/g, "+").replace(/_/g, "/")), function (c) { return c.charCodeAt(0); })));
      if (window.ivnKit) ivnKit.applyTheme(seen.theme);
    } catch (e) { /* the page's own colors */ }
    $("serial").focus();
    return post("open", {}).then(function (a) { if (a.state === "open") state.at = a.at; else if (!state.found) go(a); });
  }
  window.trdBars = bars;                           /* for the tests */
  start();
})();
