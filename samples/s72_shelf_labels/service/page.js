/* S72 — the shelf price check page. It holds no secret: Desk opens it with a signed context in the address's fragment
   (#ctx=…), which the page sends once to its own server and takes out of the address bar; the server answers with a
   session of its own, kept for this tab only. A check is kept on this device BEFORE it is sent and taken off only when the
   server kept or refused it, so a check made with no signal, a closed page or a lost answer is never lost. A round is kept
   on the device too, by person and store: closing the page does not end it. S80's page is its model. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var KEY_T = "slp:t", KEY_UNSENT = "slp:unsent", KEY_CLOSE = "slp:close";
  var RIGHT = "Right", WRONG = "Wrong", MISSING = "No label", TAG = "Promotion or markdown tag", UNKNOWN = "Not compared";
  var LOW = 0.5, HIGH = 2.0;                    /* shelf.WARN_LOW and WARN_HIGH: the page asks once outside them */
  var ROUND_MS = 2 * 3600 * 1000;               /* shelf.ROUND_ENDS_S: the server ends a round this long after its last check */
  var WAIT_MS = 10000, DONE_WAIT_MS = 28000;    /* a call that has not answered by then is taken as no signal */
  var state = { t: null, user: "", stores: [], store: null, item: null, unit: null, warned: false, asked: false, turn: 0 };

  function text(el, words) { el.textContent = words == null ? "" : String(words); return el; }
  function make(tag, cls, words) { var el = document.createElement(tag); if (cls) el.className = cls; if (words != null) text(el, words); el.dir = "auto"; return el; }
  function button(cls, words, tap) { var b = make("button", "ivn-btn " + cls, words); b.type = "button"; b.addEventListener("click", tap); return b; }
  function show(id, on) { $(id).hidden = !on; }
  function note(words) { text($("note"), words || ""); show("note", !!words); if (words) $("note").scrollIntoView({ block: "nearest" }); }
  function ready() { $("scan").focus(); }      /* a scanner types where the cursor is */
  function money(n, d) { d = d == null ? 2 : d; return Number(n || 0).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }); }
  function load(key) { try { return JSON.parse(localStorage.getItem(key) || "{}") || {}; } catch (e) { return {}; } }
  function keep(key, v) { localStorage.setItem(key, JSON.stringify(v)); }
  function many(n, one, more) { return n + " " + (n === 1 ? one : more); }

  /* the one question before a save: the typed price looks mistyped against the till's */
  function warning(label, till, d) {
    if (!(till > 0) || !(label > 0)) return "";
    if (label < till * LOW) return "Check the price: " + money(label, d) + " is less than half the till's (" + money(till, d) + "). Save anyway?";
    if (label > till * HIGH) return "Check the price: " + money(label, d) + " is more than double the till's (" + money(till, d) + "). Save anyway?";
    return "";
  }
  /* 19.99, 19,99 or 1,499.00; a currency with three decimals writes 1,499 for one and a half */
  function priceOf(s, d) {
    if (d !== 3 && /^\s*\d{1,3}(,\d{3})+(\.\d{1,4})?\s*$/.test(s || "")) s = s.replace(/,/g, "");
    var m = /^\s*(\d{1,9}([.,]\d{1,4})?)\s*$/.exec(s || "");
    return m ? parseFloat(m[1].replace(",", ".")) : null;
  }
  /* what a check says on the list under the scan box */
  function said(c) {
    var name = (c.item_name || c.scanned || c.item || "") + (c.unit ? " (" + c.unit + ")" : ""), d = c.decimals, by;
    if (c.refused) return "Not kept: " + name + ". " + c.refused;
    if (c.answer === RIGHT) return name + ": right, " + money(c.till_price, d);
    if (c.answer === MISSING) return name + ": no label";
    if (c.answer === TAG) return name + ": promotion or markdown tag, not compared. To check it, scan the item or its batch at a till";
    if (c.answer === WRONG && !(+c.till_price > 0)) return name + ": label " + money(c.label_price, d) + ", compared when it is sent";
    if (c.answer !== WRONG) return name + ": not compared";
    by = +c.till_price - +c.label_price;
    return name + ": label " + money(c.label_price, d) + ", till " + money(c.till_price, d) + ". The till charges " + money(Math.abs(by), d) + (by > 0 ? " more." : " less.");
  }

  function post(verb, body, wait) {
    body.t = state.t;
    var stop = window.AbortController ? new AbortController() : null;
    var timer = stop ? setTimeout(function () { stop.abort(); }, wait || WAIT_MS) : null;
    return fetch("/slp/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body), credentials: "omit", cache: "no-store", signal: stop ? stop.signal : undefined })
      .then(function (r) { return r.json().catch(function () { return { state: "unavailable" }; }); })
      .catch(function () { return { state: "unavailable" }; })
      .then(function (a) { if (timer) clearTimeout(timer); return a; });
  }
  function trouble(a) {
    if (a.state === "late" || a.state === "not_set_up" || a.state === "unknown") {
      note(a.why || "Open Shelf price check again. If this stays, ask your manager to check its setup."); return true;
    }
    return false;
  }

  /* ── opening ── */
  function start() {
    var m = /(?:^#|&)ctx=([^&]+)/.exec(location.hash || "");
    if (m) {
      history.replaceState(null, "", location.pathname);
      return post("open", { ctx: decodeURIComponent(m[1]) }).then(opened);
    }
    var kept = sessionStorage.getItem(KEY_T);
    if (kept) { try { return opened(JSON.parse(kept)); } catch (e) { /* fall through */ } }
    note("Open Shelf price check again from iVendNext. If this stays, ask your manager to check its setup.");
  }
  function storeKey() { return "slp:store:" + state.user; }
  function opened(a) {
    if (a.state === "no_user") { note("This page needs the signed-in user: ask your manager to check its setup."); return; }
    if (a.state === "unavailable") { note("iVendNext did not answer. Open Shelf price check again when you have a signal."); return; }
    if (trouble(a)) return;
    sessionStorage.setItem(KEY_T, JSON.stringify(a));
    state.t = a.t; state.user = a.user; state.stores = a.stores || [];
    if (window.ivnKit) { ivnKit.applyTheme(a.theme); ivnKit.applyDir(a.lang); }
    var store = localStorage.getItem(storeKey());
    state.store = state.stores.indexOf(store) >= 0 ? store : (state.stores.length === 1 ? state.stores[0] : null);
    route();
  }
  function route() {
    state.turn++; note(""); show("pick-store", !state.store); show("check", !!state.store); show("foot", !!state.store);
    show("change", !!state.store && state.stores.length > 1);
    text($("sub"), state.store || "");
    if (state.store) { clearItem(); show("result", false); draw(); ready(); return; }
    if (!state.stores.length) note("No store has a till profile yet, so there is no till price to compare with.");
    var box = $("stores"); box.textContent = "";
    state.stores.forEach(function (s) {
      box.appendChild(button("slp-item", s, function () { localStorage.setItem(storeKey(), s); state.store = s; route(); }));
    });
  }
  $("change").addEventListener("click", function () { leave(); state.store = null; route(); });

  /* ── the round, kept on this device ── */
  function roundKey() { return "slp:round:" + state.user + ":" + state.store; }
  function round() {
    var r = load(roundKey());
    if (r.key && Date.now() - r.at < ROUND_MS) return r;
    return { key: newKey(), store: state.store, at: Date.now(), checks: [], open: [], ended: !!(r.key && r.checks.length) };
  }
  function keepRound(r) { keep(roundKey(), r); }

  /* ── finding the item ── */
  function clearItem() {
    state.item = null; state.unit = null; state.warned = false;
    $("found").textContent = ""; show("item", false); closePrice();
  }
  function closePrice() {
    $("price").value = ""; show("price-form", false); show("hint", false); show("ask", false); text($("save"), "Save");
    $("wrong").setAttribute("aria-expanded", "false");
  }
  function unitOf(it, unit) { return (it.units || []).filter(function (u) { return u.unit === unit; })[0] || { unit: "", price: null }; }
  /* the next scan, Done or a change of store leaves the label on the screen: one that needs no answer is kept as not
     compared, any other waits under Not answered */
  function leave() {
    var it = state.item;
    if (!it) return;
    var u = unitOf(it, state.unit);
    if (it.item && !it.offline && !(u.price > 0)) { answer(UNKNOWN); return; }
    var r = round(); r.at = Date.now(); r.open.unshift({ it: it, unit: state.unit }); keepRound(r);
    clearItem(); draw();
  }
  function wait(it) { var r = round(); r.open.unshift({ it: it, unit: it.unit }); keepRound(r); draw(); }

  $("scan-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var t = $("scan").value.trim();
    if (!t) return;
    leave(); note(""); show("result", false); $("scan").value = ""; state.asked = false;
    look({ code: t }, t);
  });
  function look(ask, t) {
    var turn = ++state.turn;
    clearItem(); $("found").appendChild(make("p", "ivn-help", "Looking…"));
    ask.store = state.store;
    return post("find", ask).then(function (a) {
      if (ask.store !== state.store) return;
      if (turn === state.turn) $("found").textContent = "";
      var late = turn !== state.turn;                 /* scanned on before this answer came: it waits under Not answered */
      if (a.state === "ok" && a.item) return late ? wait(a.item) : drawItem(a.item);
      if (a.state === "unavailable") {
        var kept = { scanned: ask.code || "", item: ask.item || "", item_name: ask.item_name || "", offline: 1, units: [] };
        return late ? wait(kept) : drawItem(kept);
      }
      if (trouble(a) || late) return late && note("Not found: " + t + ". " + (a.why || ""));
      if (a.state === "refused") return note(a.why);
      return post("find", { store: state.store, text: t }).then(function (b) {      /* no item with this code: by name */
        if (turn !== state.turn) return;
        if (b.state === "ok" && b.items && b.items.length) return drawFound(b.items);
        note("Nothing found for " + t + ". Check the spelling, or scan the label.");
        ready();
      });
    });
  }
  function drawFound(items) {
    var box = $("found"); box.textContent = "";
    box.appendChild(make("p", "ivn-help", "Pick the item:"));
    items.forEach(function (it) {
      var b = button("slp-item", "", function () { look({ item: it.item, item_name: it.item_name }, it.item_name); });
      b.appendChild(make("span", "", it.item_name));
      b.appendChild(make("span", "slp-item-sub", it.item));
      box.appendChild(b);
    });
  }

  function drawItem(it, unit) {
    state.item = it; state.unit = unit || it.unit || null; closePrice(); state.warned = false;
    var u = unitOf(it, state.unit), priced = u.price > 0, why = [];
    text($("item-name"), it.item_name || it.item || "Code " + it.scanned);
    show("priced", priced);
    if (priced) { text($("price-now"), money(u.price, it.decimals) + " " + (it.currency || "")); text($("unit-now"), "· " + u.unit); }
    if (it.offline) why.push("No signal. The price is compared when this check reaches iVendNext.");
    else if (it.off) why.push("This item is switched off in iVendNext. Take its label off the shelf, then scan the next one.");
    else if (u.price === 0) why.push("No price at the till for " + u.unit + ". Tell the pricing team. It is not compared: scan the next label.");
    else if (!priced) why.push("iVendNext cannot give this app the till's price for this unit (" + u.unit + "). Not compared. To check it, scan it at a till.");
    if (it.lot) why.push("This code is one batch's. A marked-down batch rings its own price at the till.");
    var before = already(it, state.unit);
    if (before) why.push(before);
    text($("why"), why.join(" ")); show("why", why.length > 0);
    show("right", priced); show("wrong", priced || !!it.offline);
    text($("wrong"), it.offline ? "Type the price" : "Label is wrong");
    var others = $("others"); others.textContent = "";
    (it.units || []).forEach(function (o) {
      if (o.unit !== state.unit) others.appendChild(button("ivn-btn-sm", o.unit, function () { drawItem(it, o.unit); }));
    });
    show("others", others.children.length > 0);
    if (others.children.length) others.insertBefore(make("span", "slp-item-sub", "Other unit:"), others.children[0]);
    show("item", true);
    $("scan").focus();          /* the next scan never lands in a price */
  }
  function already(it, unit) {
    var n = {}, words = [];
    round().checks.forEach(function (c) { if (it.item && c.item === it.item && c.unit === unit && !c.refused) n[c.answer] = (n[c.answer] || 0) + 1; });
    [[RIGHT, "right"], [WRONG, "wrong"], [MISSING, "with no label"], [TAG, "a promotion or markdown tag"]].forEach(function (p) { if (n[p[0]]) words.push(n[p[0]] + " " + p[1]); });
    return words.length ? "Already checked: " + words.join(", ") + "." : "";
  }

  /* ── one tap ── */
  $("right").addEventListener("click", function () { answer(RIGHT); });
  $("missing").addEventListener("click", function () { answer(MISSING); });
  $("tag").addEventListener("click", function () { answer(TAG); });
  $("wrong").addEventListener("click", function () {
    show("price-form", true); $("wrong").setAttribute("aria-expanded", "true"); $("price").focus();
  });
  $("price").addEventListener("input", function () {
    var p = priceOf($("price").value, state.item && state.item.decimals), u = state.item ? unitOf(state.item, state.unit) : {};
    state.warned = false; show("ask", false); text($("save"), "Save"); show("hint", p > 0 && u.price > p);
  });
  $("price-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var it = state.item, p = priceOf($("price").value, it && it.decimals), ask;
    if (!it) return;
    if (!(p > 0)) { note("Type the price on the label, for example 19.99."); $("price").focus(); return; }
    ask = warning(p, unitOf(it, state.unit).price, it.decimals);
    if (ask && !state.warned) { state.warned = true; text($("ask"), ask); show("ask", true); text($("save"), "Save anyway"); return; }
    answer(WRONG, p);
  });

  function answer(what, label) {
    var it = state.item, u, c, r = round(), close = load(KEY_CLOSE);
    if (!it) return;
    u = unitOf(it, state.unit);
    c = { key: newKey(), round: r.key, user: state.user, store: state.store, item: it.item || "", item_name: it.item_name || "",
          unit: u.unit || "", scanned: it.scanned || "", currency: it.currency || "", decimals: it.decimals, answer: what,
          price: what === WRONG ? String(label) : "", at: new Date().toISOString().slice(0, 19) + "Z",
          till_price: u.price || 0, label_price: label || 0 };
    if (!it.offline) c.till = u.price == null ? "unknown" : u.price;       /* the price that stood on the screen */
    if (what === WRONG && !it.offline && money(label, it.decimals) === money(u.price, it.decimals)) c.answer = RIGHT;
    if (r.ended) note("A new round started: the last one ended two hours after its last check.");
    delete r.ended; r.at = Date.now(); r.checks.unshift(c); keepRound(r);
    delete close[r.key]; keep(KEY_CLOSE, close);
    state.asked = false;
    clearItem(); ready();      /* ready for the next scan at once: the check is on the device */
    queue(c);
  }
  function queue(c) { var u = load(KEY_UNSENT); u[c.key] = c; keep(KEY_UNSENT, u); return send(c); }
  function takeBack(c) {
    var r = round();
    r.checks = r.checks.filter(function (x) { return x.key !== c.key; }); keepRound(r);
    if (!c.refused) queue(Object.assign({}, c, { taken_back: 1 })); else draw();
    ready();
  }

  var sending = {};     /* the checks whose answer is on its way: not "not sent yet" until it fails to come */
  function send(c) {
    sending[c.key] = (sending[c.key] || 0) + 1; draw();
    return post("save", { round: c.round, key: c.key, store: c.store, item: c.item, item_name: c.item_name, unit: c.unit, scanned: c.scanned,
                          currency: c.currency, till: c.till, answer: c.answer, price: c.price, at: c.at, taken_back: c.taken_back ? 1 : 0 })
      .then(function (a) {
        if (!--sending[c.key]) delete sending[c.key];
        if (a.state === "saved" || a.state === "refused") {
          var u = load(KEY_UNSENT), close = load(KEY_CLOSE);
          if (u[c.key] && !!u[c.key].taken_back === !!c.taken_back) { delete u[c.key]; keep(KEY_UNSENT, u); }
          if (a.again) { close[c.round] = { store: c.store, user: c.user }; keep(KEY_CLOSE, close); }
          if (a.state === "refused" && c.taken_back) note(a.why);
          settled(c, a);
          draw();
          return true;
        }
        draw(); trouble(a);
        return false;
      });
  }
  function settled(c, a) {               /* what the server kept takes the check's place on the round's list */
    var key = "slp:round:" + c.user + ":" + c.store, r = load(key);
    (r.checks || []).forEach(function (x) {
      if (x.key !== c.key) return;
      if (a.state === "refused") { x.refused = a.why; return; }
      ["item", "item_name", "unit", "currency", "answer", "till_price", "label_price"].forEach(function (k) { if (a.check[k] != null) x[k] = a.check[k]; });
    });
    if (r.key) keep(key, r);
  }
  function unsent() {                    /* this person's only: on a shared handheld the next person never sends them as theirs */
    var u = load(KEY_UNSENT);
    return Object.keys(u).map(function (k) { return u[k]; }).filter(function (c) { return c.user === state.user; })
      .sort(function (a, b) { return (a.at || "") < (b.at || "") ? -1 : 1; });
  }
  /* everything on the device sent, oldest first; false at the first with no answer */
  function flush(tries) {
    if (Object.keys(sending).length && tries > 0) return new Promise(function (r) { setTimeout(r, 200); }).then(function () { return flush(tries - 1); });
    return unsent().reduce(function (p, c) { return p.then(function (ok) { return ok ? send(c) : false; }); }, Promise.resolve(true));
  }
  /* rounds whose Done found no signal, or whose late checks came after it, are ended once all their checks are there */
  function settleRounds() {
    var close = load(KEY_CLOSE), left = unsent().map(function (c) { return c.round; });
    return Object.keys(close).filter(function (k) { return close[k].user === state.user && left.indexOf(k) < 0; })
      .reduce(function (p, k) { return p.then(function () { return end(k, close[k].store); }); }, Promise.resolve());
  }
  function end(key, store) {
    return post("done", { round: key, store: store }, DONE_WAIT_MS).then(function (a) {
      var close = load(KEY_CLOSE), at = "slp:round:" + state.user + ":" + store;
      if (a.state === "done" || a.state === "refused") { delete close[key]; keep(KEY_CLOSE, close); }
      if (a.state === "done") {
        if (load(at).key === key && !a.round.no_format) localStorage.removeItem(at);     /* once the format is set, Done makes the list */
        result(store, a.round); draw();
      } else if (!trouble(a)) note(a.state === "refused" ? a.why : "iVendNext did not answer. Tap Done again.");
      return a.state === "done";
    });
  }

  $("done").addEventListener("click", function () {
    leave();
    var r = round(), n = r.open.length;
    if (r.ended) {
      localStorage.removeItem(roundKey()); draw(); ready();
      note("That round ended two hours after its last check. Scan a label to start a new one."); return;
    }
    if (n && !state.asked) {
      state.asked = true;
      note(many(n, "label", "labels") + " not answered. Answer " + (n === 1 ? "it" : "them") + ", or tap Done again to leave " + (n === 1 ? "it" : "them") + " out.");
      return;
    }
    if (!r.checks.some(function (c) { return !c.refused; })) { if ($("result").hidden) note("No label is checked in this round yet."); ready(); return; }
    state.asked = false; note(""); $("done").disabled = true;
    r.open = []; keepRound(r);
    flush(60).then(function (ok) {
      if (ok) return settleRounds().then(function () { return end(r.key, r.store); });
      var close = load(KEY_CLOSE); close[r.key] = { store: r.store, user: state.user }; keep(KEY_CLOSE, close);
      if ($("note").hidden) note("No signal. Your checks are on this device. Tap Done when you have a signal.");
    }).then(function () { $("done").disabled = false; draw(); ready(); });
  });
  $("resend").addEventListener("click", function () {
    $("resend").disabled = true; note("");
    flush(0).then(function (ok) {
      if (ok) return settleRounds();
      if ($("note").hidden) note("iVendNext did not answer. Tap Send again.");
    }).then(function () { $("resend").disabled = false; draw(); ready(); });
  });

  /* what Done says: the server's figures, in words */
  function summary(store, r) {
    var out = [store + ". " + (r.compared ? many(r.compared, "label", "labels") + " compared, " + r.right_labels + " right."
                                          : "No label was compared, so there is no rate.")];
    if (r.charged_more || r.charged_less) out.push("The till charges more than the label on " + r.charged_more + ", less on " + r.charged_less + ".");
    if (r.no_label) out.push("No label: " + r.no_label + ".");
    if (r.tags) out.push("Promotion or markdown tags, not compared: " + r.tags + ".");
    if (r.not_compared) out.push("Not compared: " + r.not_compared + ".");
    if (r.labels) out.push(many(r.labels, "label is", "labels are") + " on a list to print, in Item Label Printing.");
    return out;
  }
  function result(store, r) {
    var box = $("result"); box.textContent = "";
    if (r.compared) box.appendChild(make("p", "slp-rate", money(r.right_pct, 1) + "% right"));
    if (r.compared) box.appendChild(make("p", "slp-why", "Of the labels you checked."));
    summary(store, r).forEach(function (w) { box.appendChild(make("p", "", w)); });
    if (r.note) box.appendChild(make("p", "slp-ask-again", r.note + (r.no_format ? " Then tap Done again." : "")));
    show("result", true);
  }

  function draw() {
    if (!state.store) return;
    var r = round(), u = {}, waiting = unsent(), box = $("checks"), open = $("open"), n = r.checks.filter(function (c) { return !c.refused; }).length;
    waiting.forEach(function (c) { u[c.key] = 1; });
    box.textContent = ""; open.textContent = "";
    r.checks.forEach(function (c) {
      var li = make("li", ""), on = c.refused ? "" : sending[c.key] ? "Sending: " : u[c.key] ? "Not sent yet: " : "";
      li.appendChild(make("span", c.refused || c.answer === WRONG ? "is-wrong" : "", on + said(c)));
      li.appendChild(button("ivn-btn-sm", c.refused ? "Clear" : "Take back", function () { takeBack(c); }));
      box.appendChild(li);
    });
    r.open.forEach(function (o, i) {
      open.appendChild(button("slp-item", (o.it.item_name || o.it.item || "Code " + o.it.scanned) + (o.unit ? " (" + o.unit + ")" : ""), function () {
        leave(); state.turn++;
        var now = round(), at = now.open.map(function (x) { return JSON.stringify(x); }).indexOf(JSON.stringify(o));
        now.open.splice(at < 0 ? i : at, 1); keepRound(now); draw(); drawItem(o.it, o.unit);
      }));
    });
    show("open-head", r.open.length > 0);
    var stuck = waiting.filter(function (c) { return !sending[c.key]; }).length;
    text($("count"), stuck ? many(stuck, "check is", "checks are") + " not sent yet." : many(n, "label", "labels") + " checked");
    show("resend", stuck > 0);
  }

  /* a scanner types wherever the cursor is: a tap beside the buttons, or a second tap where one stood, takes it out of the
     scan box, and the next scan would go nowhere. So the first key typed outside a box goes to the scan box */
  document.addEventListener("keydown", function (ev) {
    var at = document.activeElement;
    if (!state.store || !ev.key || ev.key.length !== 1 || ev.key === " " || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    if (!at || !/^(INPUT|TEXTAREA|SELECT)$/.test(at.tagName || "")) ready();
  });

  function newKey() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    var a = new Uint8Array(16); crypto.getRandomValues(a);
    return Array.prototype.map.call(a, function (x) { return ("0" + x.toString(16)).slice(-2); }).join("");
  }

  window.slpPage = { warning: warning, said: said, summary: summary };   /* for the page's own tests */
  start();
})();
