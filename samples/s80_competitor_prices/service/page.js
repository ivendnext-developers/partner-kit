/* S80 — the competitor price page. It holds no secret: iVendNext Handheld (under Apps) or Desk opens it with a signed
   context in the address's fragment (#ctx=…), which the page sends once to its own server and takes out of the
   address bar; the server answers with a session of its own, kept for this tab only. A check is kept on this device
   BEFORE it is sent and taken off only when the server kept or refused it, so a check made with no signal, a closed
   page or a lost answer is never lost: "Send again" sends what is left. S66's page is its model. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var KEY_T = "cpc:t", KEY_STORE = "cpc:store", KEY_COMP = "cpc:competitor", KEY_UNSENT = "cpc:unsent";
  var state = { t: null, mode: "desk", user: "", stores: [], competitors: [], store: null, competitor: null,
                item: null, scanned: "", warned: false };
  var LOW = 0.5, HIGH = 2.0;   /* cpc.WARN_LOW and cpc.WARN_HIGH: the page asks once outside them */

  function text(el, words) { el.textContent = words == null ? "" : String(words); return el; }
  function make(tag, cls, words) { var el = document.createElement(tag); if (cls) el.className = cls; if (words != null) text(el, words); el.dir = "auto"; return el; }
  function show(id, on) { $(id).hidden = !on; }
  function note(words, ok) {
    text($("note"), words || ""); show("note", !!words);
    $("note").className = "ivn-banner cpc-note" + (ok ? " is-ok" : "");
  }
  function money(n) { return Number(n || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }

  /* the one question before a save: their price looks mistyped against ours (cpc.warning's words) */
  function warning(theirs, ours) {
    if (!(ours > 0) || !(theirs > 0)) return "";
    if (theirs < ours * LOW) return "Check the price: " + money(theirs) + " is less than half ours (" + money(ours) + "). Save anyway?";
    if (theirs > ours * HIGH) return "Check the price: " + money(theirs) + " is more than double ours (" + money(ours) + "). Save anyway?";
    return "";
  }
  function priceOf(s) {
    var m = /^\s*(\d{1,9}([.,]\d{1,4})?)\s*$/.exec(s || "");
    return m ? parseFloat(m[1].replace(",", ".")) : null;
  }
  /* a check the service kept but compared with nothing: the code was for another unit (cpc.not_compared) */
  function apart(c) { return !c.unsent && +c.our_price > 0 && +c.their_price > 0 && c.item_index != null && !+c.item_index; }
  /* what a kept check says on the list under the scan box */
  function said(c) {
    var name = c.item_name || c.scanned || c.item || "";
    if (+c.not_stocked) return name + ": not stocked there";
    var theirs = "theirs " + money(c.their_price);
    if (apart(c)) return name + ": " + theirs + ". " + c.note;
    if (!(+c.our_price > 0)) return name + ": " + theirs + (c.unsent ? " · ours when it is sent" : " · no price of ours");
    var gap = +c.our_price - +c.their_price, words;
    if (Math.abs(gap) < 0.005) words = "the same price";
    else words = "we are " + money(Math.abs(gap)) + (gap > 0 ? " dearer" : " cheaper");
    return name + ": " + theirs + " · ours " + money(c.our_price) + " · " + words + (+c.their_promotion ? " (their promotion)" : "");
  }

  /* a call that has not answered in WAIT_MS is taken as no signal: one bar that hangs never freezes the page */
  var WAIT_MS = 10000;
  function post(verb, body) {
    body.t = state.t;
    var stop = window.AbortController ? new AbortController() : null;
    var timer = stop ? setTimeout(function () { stop.abort(); }, WAIT_MS) : null;
    return fetch("/cpc/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body), credentials: "omit", cache: "no-store", signal: stop ? stop.signal : undefined })
      .then(function (r) { return r.json().catch(function () { return { state: "unavailable" }; }); })
      .catch(function () { return { state: "unavailable" }; })
      .then(function (a) { if (timer) clearTimeout(timer); return a; });
  }
  function trouble(a) {
    if (a.state === "late" || a.state === "not_set_up" || a.state === "unknown") {
      note(a.why || "Open Competitor prices again. If this stays, ask your manager to check its setup."); return true;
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
    note("Open Competitor prices again from iVendNext. If this stays, ask your manager to check its setup.");
  }

  function opened(a) {
    if (a.state === "no_user") { note("This page needs the signed-in user: ask your manager to check its setup."); return; }
    if (a.state === "unavailable") { note("iVendNext did not answer. Open Competitor prices again when you have a signal."); return; }
    if (trouble(a)) return;
    sessionStorage.setItem(KEY_T, JSON.stringify(a));
    state.t = a.t; state.mode = a.mode; state.user = a.user;
    state.stores = a.stores || []; state.competitors = a.competitors || [];
    if (window.ivnKit) { ivnKit.applyTheme(a.theme); ivnKit.applyDir(a.lang); }
    var store = a.store || localStorage.getItem(KEY_STORE);
    state.store = state.stores.indexOf(store) >= 0 ? store : (state.stores.length === 1 ? state.stores[0] : null);
    var comp = localStorage.getItem(KEY_COMP);
    state.competitor = state.competitors.indexOf(comp) >= 0 ? comp : null;
    unsentBar(); drawDone();
    route();
  }

  function route() {
    note("");
    show("pick-store", false); show("pick-competitor", false); show("check", false);
    if (!state.store) return pickStore();
    if (!state.competitor) return pickCompetitor();
    showCheck();
  }

  function buttons(box, names, pick) {
    box.textContent = "";
    names.forEach(function (n) {
      var b = make("button", "ivn-btn cpc-item", n); b.type = "button";
      b.addEventListener("click", function () { pick(n); });
      box.appendChild(b);
    });
  }

  function pickStore() {
    text($("sub"), ""); show("change", false);
    if (!state.stores.length) { note("No store has a till profile yet, so there is no price of ours to compare."); return; }
    buttons($("stores"), state.stores, function (s) { localStorage.setItem(KEY_STORE, s); state.store = s; route(); });
    show("pick-store", true);
  }

  function pickCompetitor() {
    text($("sub"), state.store); show("change", false);
    if (!state.competitors.length) {
      note("No competitor is on the list yet. Ask head office to add them in iVendNext (Competitor)."); return;
    }
    buttons($("competitors"), state.competitors, function (c) { localStorage.setItem(KEY_COMP, c); state.competitor = c; route(); });
    if (state.mode === "desk" && state.stores.length > 1) {
      var b = make("button", "ivn-btn ivn-btn-sm", "Change store"); b.type = "button";
      b.addEventListener("click", function () { state.store = null; localStorage.removeItem(KEY_STORE); route(); });
      $("competitors").appendChild(b);
    }
    show("pick-competitor", true);
  }

  function showCheck() {
    text($("sub"), state.store + " · " + state.competitor); show("change", true);
    clearItem(); show("check", true);
    $("scan").focus();      /* a scan from the gun lands here (the Handheld focuses the page) */
  }
  $("change").addEventListener("click", function () { state.competitor = null; route(); });

  /* ── finding the item ── */
  function clearItem() {
    state.item = null; state.scanned = ""; state.warned = false;
    $("found").textContent = ""; show("item", false); show("ask", false);
    $("price").value = ""; $("price").disabled = false; press("promotion", false); press("not-stocked", false);
    text($("save"), "Save");
  }
  function press(id, on) { $(id).setAttribute("aria-pressed", on ? "true" : "false"); }
  function pressed(id) { return $(id).getAttribute("aria-pressed") === "true"; }

  $("scan-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var t = $("scan").value.trim();
    if (!t) return;
    clearItem(); note("");
    post("find", { store: state.store, code: t }).then(function (a) {
      if (a.state === "ok" && a.item) return drawItem(a.item, t);
      if (a.state === "unavailable") return drawItem(null, t, "No signal: type their price. The check is kept on this device and sent later.");
      if (trouble(a)) return;
      if (a.state === "refused") { note(a.why); return; }
      /* no item with this code: look it up by name, else keep the code with their price */
      post("find", { store: state.store, text: t }).then(function (b) {
        if (b.state === "ok" && b.items && b.items.length) return drawFound(b.items, t);
        drawItem(null, t, a.why || "No item with this code. Type their price: the code is kept.");
      });
    });
  });

  function drawFound(items, t) {
    var box = $("found"); box.textContent = "";
    box.appendChild(make("p", "ivn-help", "Pick the item:"));
    items.forEach(function (it) {
      var b = make("button", "ivn-btn cpc-item"); b.type = "button";
      b.appendChild(make("span", "", it.item_name));
      b.appendChild(make("span", "cpc-item-sub", it.item));
      b.addEventListener("click", function () {
        box.textContent = "";
        post("find", { store: state.store, code: it.item }).then(function (a) {
          if (a.state === "ok" && a.item) return drawItem(a.item, "");
          drawItem({ item: it.item, item_name: it.item_name, our_price: 0 }, "", "No signal: type their price. The check is kept on this device and sent later.");
        });
      });
      box.appendChild(b);
    });
  }

  function drawItem(item, scanned, why) {
    state.item = item; state.scanned = item ? "" : scanned; state.warned = false;
    text($("item-name"), item ? item.item_name : "Code " + scanned);
    var ours = item && +item.our_price > 0 ? "Ours: " + money(item.our_price) + (item.unit ? " (" + item.unit + ")" : "") :
      (item && item.note ? item.note : (why || ""));
    if (item && item.scanned_unit) ours += ". The code you scanned is for another unit (" + item.scanned_unit + "). Type their price for: " + item.unit + ".";
    text($("ours"), ours);
    show("item", true); show("ask", false);
    if (why && item) note(why);
    $("price").focus();
  }

  $("promotion").addEventListener("click", function () { press("promotion", !pressed("promotion")); });
  $("not-stocked").addEventListener("click", function () {
    press("not-stocked", !pressed("not-stocked"));
    $("price").disabled = pressed("not-stocked");
  });
  $("price").addEventListener("input", function () { state.warned = false; show("ask", false); text($("save"), "Save"); });
  $("price").addEventListener("keydown", function (ev) { if (ev.key === "Enter") { ev.preventDefault(); $("save").click(); } });

  /* ── saving: kept on this device first ── */
  $("save").addEventListener("click", function () {
    var none = pressed("not-stocked"), theirs = none ? 0 : priceOf($("price").value);
    if (!none && !(theirs > 0)) { note("Type their price, for example 19.99."); $("price").focus(); return; }
    var ours = state.item ? +state.item.our_price : 0, ask = none ? "" : warning(theirs, ours);
    if (ask && !state.warned) {
      state.warned = true; text($("ask"), ask); show("ask", true); text($("save"), "Save anyway"); return;
    }
    var c = { key: newKey(), user: state.user, store: state.store, competitor: state.competitor,
              item: state.item ? state.item.item : "", scanned: state.scanned, price: none ? "" : String(theirs),
              promotion: pressed("promotion") ? 1 : 0, not_stocked: none ? 1 : 0, at: localStamp(),
              item_name: state.item ? state.item.item_name : "", our_price: ours, their_price: theirs };
    keepUnsent(c);
    clearItem(); $("scan").value = ""; note("");
    $("scan").focus();      /* ready for the next scan at once: the check is on the device, the answer comes when it comes */
    send(c);
  });

  var sending = {};     /* the checks whose answer is on its way: not "not sent yet" until it fails to come */
  function send(c) {
    sending[c.key] = 1; unsentBar(); drawDone();
    return post("save", { key: c.key, store: c.store, competitor: c.competitor, item: c.item, scanned: c.scanned,
                          price: c.price, promotion: c.promotion, not_stocked: c.not_stocked, at: c.at })
      .then(function (a) {
        delete sending[c.key];
        if (a.state === "saved") { dropUnsent(c.key); addDone(said(a.check || c), !!a.check && apart(a.check)); return true; }
        if (a.state === "refused") { dropUnsent(c.key); addDone("Not kept: " + (c.item_name || c.scanned) + ". " + a.why, true); return true; }
        unsentBar(); drawDone();
        trouble(a);             /* ran out, or not set up: the page says what to do; no signal says nothing more here */
        return false;
      });
  }

  function stored() { try { return JSON.parse(localStorage.getItem(KEY_UNSENT) || "{}"); } catch (e) { return {}; } }
  function unsentAll() {   /* this person's only: on a shared handheld the next person never sends them as theirs */
    var u = stored(), out = {};
    Object.keys(u).forEach(function (k) { if (u[k].user === state.user) out[k] = u[k]; });
    return out;
  }
  function keepUnsent(c) { var u = stored(); u[c.key] = c; localStorage.setItem(KEY_UNSENT, JSON.stringify(u)); }
  function dropUnsent(key) { var u = stored(); delete u[key]; localStorage.setItem(KEY_UNSENT, JSON.stringify(u)); unsentBar(); }
  function unsentBar() {
    var n = Object.keys(unsentAll()).filter(function (k) { return !sending[k]; }).length;
    text($("unsent-words"), n === 1 ? "1 check is not sent yet." : n + " checks are not sent yet.");
    show("unsent", n > 0);
  }
  $("resend").addEventListener("click", function () {
    $("resend").disabled = true;      /* one run at a time: a second tap would send the waiting ones twice */
    var u = unsentAll(), keys = Object.keys(u).filter(function (k) { return !sending[k]; }).sort(function (a, b) { return (u[a].at || "") < (u[b].at || "") ? -1 : 1; });
    note("");
    keys.reduce(function (p, k) {
      return p.then(function (ok) { return ok === false ? false : send(u[k]); });
    }, Promise.resolve(true)).then(function (ok) {
      $("resend").disabled = false;
      if (ok === false) { if ($("note").hidden) note("iVendNext did not answer. Tap Send again."); }
      else if (keys.length) note(keys.length === 1 ? "1 check sent." : keys.length + " checks sent.", true);
    });
  });

  /* the checks of this visit, newest first; the ones still on the device are marked */
  var done = [];
  function addDone(words, bad) { done.unshift({ words: words, bad: bad }); done = done.slice(0, 30); drawDone(); }
  function drawDone() {
    var box = $("done"); box.textContent = "";
    var u = unsentAll();
    Object.keys(u).forEach(function (k) { box.appendChild(make("li", sending[k] ? "" : "is-unsent", (sending[k] ? "Sending: " : "Not sent yet: ") + said(Object.assign({ unsent: 1 }, u[k])))); });
    done.forEach(function (d) { box.appendChild(make("li", d.bad ? "is-unsent" : "", d.words)); });
  }

  function newKey() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    var a = new Uint8Array(16); crypto.getRandomValues(a);
    return Array.prototype.map.call(a, function (x) { return ("0" + x.toString(16)).slice(-2); }).join("");
  }
  function localStamp() {   /* when the check was made, in UTC (2026-12-19T07:42:05Z): the service reads it on the site's clock */
    return new Date().toISOString().slice(0, 19) + "Z";
  }

  window.cpcPage = { warning: warning, said: said, priceOf: priceOf };   /* for the page's own tests */
  start();
})();
