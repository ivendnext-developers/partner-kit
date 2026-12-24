/* S86 — the compare page. The till opens it as a sheet with a signed context in the address's fragment (#ctx=…). The page
   holds no secret: it takes the context out of the address bar and sends it with each call, and the service checks it.
   It keeps what is on the screen and nothing else: closed, it is gone. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var MOST = 3;                 /* columns: cmp.SHOWN_MAX */
  var WAIT_MS = 15000;
  var state = { ctx: "", at: "", columns: [], first: null, turn: 0 };

  function make(tag, cls, words) { var el = document.createElement(tag); if (cls) el.className = cls; if (words != null) el.textContent = String(words); el.dir = "auto"; return el; }
  function note(words) { $("note").textContent = words || ""; $("note").hidden = !words; }
  /* the cursor waits in the box for the next scan. The page puts it there with a tablet's keyboard down; a tap on the box
     brings the keyboard up */
  function wait() { $("box").inputMode = "none"; $("box").focus(); }
  $("form").addEventListener("pointerdown", function () { if ($("box").inputMode === "none") { $("box").blur(); $("box").inputMode = "search"; } });

  /* ── what each row says ── */
  function money(col) {
    if (!(+col.price > 0)) return "No price here";
    try { return new Intl.NumberFormat("en-US", { style: "currency", currency: col.currency }).format(col.price); }
    catch (e) { return (col.currency ? col.currency + " " : "") + Number(col.price).toFixed(2); }
  }
  function key(name) { return String(name).replace(/\s+/g, "").toLowerCase(); }

  /* The rows under the names, in their order: price, on hand, warranty, the variants' own attributes, then the typed
     details in the first column's order and the names only the others have. A row shows when a column has something in it.
     One name is one row, wherever each item has it: an attribute of one, a typed line of another. */
  function rows(cols) {
    var out = [{ name: "Price", values: cols.map(money), units: cols.map(function (c) { return c.unit ? "per " + c.unit : ""; }),
                 line: "List price. Offers, a customer's own price and any added tax are worked out at the till." }];
    if (cols.some(function (c) { return c.on_hand != null; }) && !cols.some(function (c) { return c.unread; }))
      out.push({ name: "On hand here", values: cols.map(function (c) { return c.on_hand == null ? "" : String(c.on_hand); }),
                 units: cols.map(function (c) { return c.on_hand != null && c.stock_unit ? c.stock_unit : ""; }) });
    var by = {}, order = [];
    function set(i, name, value) {
      var k = "row " + key(name);
      if (!by[k]) { by[k] = { name: name, values: cols.map(function () { return ""; }) }; order.push(k); }
      by[k].values[i] = by[k].values[i] || value;
    }
    cols.forEach(function (c, i) { if (c.warranty > 0) set(i, "Warranty", c.warranty + (c.warranty === 1 ? " day" : " days")); });
    ["attributes", "details"].forEach(function (kind) {
      cols.forEach(function (c, i) { (c[kind] || []).forEach(function (pair) { set(i, pair[0], pair[1]); }); });
    });
    return out.concat(order.map(function (k) { return by[k]; }));
  }

  /* ── which columns ── */
  function shown(item) { return state.columns.filter(function (c) { return c.item === item; })[0]; }
  /* a scan or a pick: an item already shown stays; with three on the screen it takes the place of the last one the app
     added by itself, else of the last one */
  function put(col) {
    var there = shown(col.item);
    if (there) { there.own = false; return; }
    col.own = false;
    if (state.columns.length >= MOST) {
      var at = state.columns.length - 1;
      for (var i = state.columns.length - 1; i >= 0; i--) if (state.columns[i].own) { at = i; break; }
      state.columns.splice(at, 1);
    }
    var last = state.columns.length;                                  /* what the person asked for stands before what the app added */
    while (last > 0 && state.columns[last - 1].own) last--;
    state.columns.splice(last, 0, col);
  }
  function add(cols) {
    cols.forEach(function (c) { if (state.columns.length < MOST && !shown(c.item)) { c.own = true; state.columns.push(c); } });
  }

  /* ── drawing ── */
  function picture(col) {
    var box = make("span", "cmp-pic");
    function none() { box.textContent = "No picture"; box.className = "cmp-pic is-none"; }
    if (!col.image) { none(); return box; }
    var img = document.createElement("img");
    img.alt = ""; img.referrerPolicy = "no-referrer";
    img.addEventListener("error", none);          /* a picture the retailer keeps private does not load */
    img.src = col.image;
    box.appendChild(img);
    return box;
  }
  function draw() {
    var t = $("table"), cols = state.columns, gaps = false;
    t.textContent = ""; t.hidden = !cols.length; $("missing").hidden = true;
    if (!cols.length) return;
    var head = make("tr"), names = make("tr", "cmp-names");
    cols.forEach(function (c) {
      var td = make("td", "cmp-head"), th = make("th"), off = make("button", "ivn-btn cmp-off", "×");
      th.scope = "col";
      off.type = "button"; off.setAttribute("aria-label", "Take off " + c.item_name);
      off.addEventListener("click", function () { state.columns = state.columns.filter(function (x) { return x !== c; }); note(""); draw(); wait(); });
      td.appendChild(picture(c)); td.appendChild(off); head.appendChild(td);
      th.appendChild(make("span", "cmp-name", c.item_name));
      if (!(c.details || []).length) th.appendChild(make("span", "cmp-none", "No details entered for this item"));
      names.appendChild(th);
    });
    t.appendChild(head); t.appendChild(names);
    document.documentElement.style.setProperty("--cmp-top", $("form").offsetHeight + "px");      /* the names stay in sight under the box */
    rows(cols).forEach(function (r) {
      var name = make("tr"), vals = make("tr"), th = make("th", "cmp-row", r.name);
      th.colSpan = cols.length; name.appendChild(th); t.appendChild(name);
      r.values.forEach(function (v, i) {
        var td = make("td", "", v || "—");
        gaps = gaps || !v;
        if (r.units && r.units[i]) td.appendChild(make("span", "cmp-unit", r.units[i]));
        vals.appendChild(td);
      });
      t.appendChild(vals);
      if (r.line) { var tr = make("tr"), td = make("td", "cmp-line", r.line); td.colSpan = cols.length; tr.appendChild(td); t.appendChild(tr); }
    });
    $("missing").hidden = !gaps;
  }
  function choose(items, more) {
    var box = $("found"); box.textContent = ""; box.hidden = false;
    box.appendChild(make("p", "ivn-help", more ? "Pick the item. These are the first " + items.length + ". To see others, type the name again with one more word." : "Pick the item:"));
    items.forEach(function (it) {
      var b = make("button", "ivn-btn cmp-pick"); b.type = "button";
      b.appendChild(make("span", "", it.item_name)); b.appendChild(make("span", "cmp-code", it.item));
      b.addEventListener("click", function () { look({ item: it.item }); });
      box.appendChild(b);
    });
  }
  function close() { $("found").hidden = true; $("found").textContent = ""; }

  /* ── the service ── */
  function post(verb, body) {
    body.ctx = state.ctx; body.at = state.at;
    var stop = window.AbortController ? new AbortController() : null;
    var timer = stop ? setTimeout(function () { stop.abort(); }, WAIT_MS) : null;
    return fetch("/cmp/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      credentials: "omit", cache: "no-store", signal: stop ? stop.signal : undefined })
      .then(function (r) { return r.json(); })
      .catch(function () { return { state: "unavailable", why: "iVendNext did not answer. Try again." }; })
      .then(function (a) { if (timer) clearTimeout(timer); return a; });
  }
  function look(ask) {
    var turn = ++state.turn;
    note("Looking…"); close(); $("box").value = ""; wait();
    return post("find", ask).then(function (a) {
      if (turn !== state.turn) {                  /* scanned again meanwhile: its item still counts, its words do not */
        if (a.column) { put(a.column); draw(); }
        return;
      }
      if (a.state !== "ok") {
        note(a.why);
        if (ask.text && !$("box").value) { $("box").value = ask.text; $("box").select(); }     /* mend a letter, or scan over it */
        return;
      }
      note("");
      if (a.items) { choose(a.items, a.more); return; }
      var alone = !state.columns.length;
      put(a.column); draw(); $("box").focus();     /* never emptied here: the next name may be half typed */
      if (alone) return beside(a.column);
    });
  }
  /* the first item's alternatives come after it, so it shows at once */
  function beside(col) {
    note("Looking for its alternatives here…");
    var first = state.first = {};
    return post("with", { item: col.item }).then(function (a) {
      if (state.first !== first || !shown(col.item)) return;
      if ($("note").textContent === "Looking for its alternatives here…") note(a.state === "ok" ? "" : "Its alternatives did not load. Scan the other item.");
      if (a.state === "ok") { add(a.columns); draw(); }
    });
  }
  $("form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var t = $("box").value.trim();
    if (t) look({ text: t });
  });

  /* A browser gives a framed page the cursor only once the page is touched: a tap anywhere on it will do, and so will a till
     that hands the page the cursor by itself. */
  document.addEventListener("click", function (ev) { if (!ev.target.closest("button, input, label")) wait(); });
  window.addEventListener("focus", function () { if (document.activeElement === document.body) $("box").focus(); });

  function start() {
    var m = /(?:^#|&)ctx=([^&]+)/.exec(location.hash || "");
    if (!m) { note("Close this page and press Compare again."); return; }
    state.ctx = decodeURIComponent(m[1]);
    history.replaceState(null, "", location.pathname);
    try {          /* the till's colors only: the service checks the context, and the kit checks each value */
      var seen = JSON.parse(atob(state.ctx.split(".")[0].replace(/-/g, "+").replace(/_/g, "/")));
      if (window.ivnKit) ivnKit.applyTheme(seen.theme);
    } catch (e) { /* the page's own colors */ }
    wait();
    return post("open", {}).then(function (a) { if (a.state === "open") state.at = a.at; else if (!state.turn) note(a.why); });
  }
  start();
})();
