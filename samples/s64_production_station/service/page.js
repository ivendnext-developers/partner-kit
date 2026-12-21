// S64 — the production station's page. Its address carries #s=<the retailer's site>&t=<station>.<number>.<signature>; the
// part after # is never sent to a server in the address, only in the body of the calls below. A worker taps their name
// once (kept on this device), then a category and a price: one tag printed and counted. The category stays chosen, so
// the next piece of the same kind is one tap. Undo last tag takes the last tag of this cart back; the cart's count lists
// its tags, each with its own Take back (0.3.0); Send cart asks where the cart goes, sends it and prints its slip (the
// cart's number and its place, on a tag-sized label, for whoever pushes it). The worker's own tags today show beside her
// name. Every word the retailer wrote (a name, a category, a place) is put on the page as text,
// never as markup, with dir="auto". The page holds no secret and decides no price: the service answers the tag's price,
// colour and barcode, and the page prints exactly that.
// PRINTING: the page fills the print-only tag (its size from the settings, @page at the same millimetres and no margin)
// and calls the browser's own print. A station's browser opened with its print-without-asking switch (Chrome and Edge:
// --kiosk-printing) prints with no window; a tablet opens its print sheet on each tag.
// A FRESH COUNTER (0.2.0): the station of a bakery, deli or butchery shows Made, Wasted and Cut instead of the tags.
// The worker taps what was made and types how many; what was thrown away, how much and why; or a carcass, its weight
// and each cut's weight. Post sends it, with the tap's own id, and the service posts the engine's own entry.
(function () {
  "use strict";
  var READ_MS = 60000, RETRY_MS = 5000, NOTE_MS = 6000;
  var WORDS = {
    en: { pickWorker: "Tap your name", changeWorker: "Change worker", thisWeek: "This week: {colour}", today: "Today: {colour}",
          inCart: "In this cart: {n}", undo: "Undo last tag", cartFull: "Send cart", whereTo: "Where does this cart go?",
          todayCount: "Tagged today: {n}", thisCart: "This cart's tags", takeBack: "Take back", close: "Close",
          moreTags: "Only the last {n} are listed.", nothingYet: "Nothing in this cart yet.", slipWhat: "Cart {cart} · Pieces: {n}",
          cancel: "Cancel", printed: "Printed: {price} {category}", undone: "Taken back: {price} {category}",
          sent: "Cart {cart} sent to {place}. Pieces: {n}.", kept: "Cart {cart} kept in the processing room. Pieces: {n}.",
          busy: "This cart is being sent. Wait a minute, then tap Send cart again.",
          empty: "No tags since the last cart.", no_undo: "No tag to take back since the last cart.",
          no_worker: "Tap your name again.", no_price: "That price is no longer one of this category's. The screen is read again.",
          no_colour: "This week's colour is not set. Tell your lead.",
          no_item: "No {category} item has this week's colour ({colour}). Tell your lead.",
          no_mask: "This item has no price label set up. Tell your lead to set its barcode mask.",
          no_label: "This item's price label cannot be made. Tell your lead to check its barcode mask and its barcode.",
          too_old: "This price cannot be printed on a tag yet. Tell your lead: iVendNext needs an update.",
          no_place: "That place is no longer on the list. The screen is read again.",
          no_room: "The processing room is not set. Tell your lead.",
          unknown: "This station's link does not work, or it was replaced. Ask your lead for the station's new link.",
          not_set_up: "This station cannot reach iVendNext. Ask your lead to check the app's user and its key.",
          unavailable: "That did not go through. Tap again.", loading: "Reading the station...",
          lostTag: "That tag did not come back. Tap the same price again: it prints and counts once.",
          cannotReach: "Cannot reach iVendNext. Trying again.",
          no_move: "This cart could not go to {place}. Pick another place, or tell your lead.",
          noWorkers: "No workers are set up for this station. Tell your lead.",
          noPrices: "No price points are set up. Tell your lead.", noColour: "No colour this week. Tell your lead.",
          made: "Made", wasted: "Wasted", cutMode: "Cut", post: "Post", howMany: "How many ({uom})",
          used: "{name} used ({uom})", cutWeight: "{name} ({uom})", why: "Why was it thrown away?",
          posted_made: "Made: {qty} {item}.", posted_wasted: "Wasted: {qty} {item} ({reason}).",
          posted_cut: "Cut: {qty} of {item} posted.", noValue: " No value: {items}.",
          byWeight: " Split by weight: no cut has a price on the selling price list.",
          short_part: "Not enough {item} at the counter for this batch. Tell your lead.",
          lots: "{item} needs its lots set up. Tell your lead (Automatically Create New Batch on the item).", busy_post: "That entry is still being posted. Wait a moment, then tap Post again.",
          noReasons: "No waste reasons are set up. Tell your lead.", noRecipes: "No recipes are set up for this counter. Tell your lead.",
          lostPost: "That did not come back. Tap Post again: it posts once.", noCounter: "This station's counter is not set up. Tell your lead.",
          no_qty: "Type how many, then Post.", no_recipe: "That item has no recipe the station can use. Tell your lead.",
          no_item_here: "That item is not this counter's. The screen is read again.", no_reason: "Tap why it was thrown away.",
          no_main: "Type the weight of {item}.", too_much: "The cuts weigh more than the carcass used. Check the weights.",
          short: "The counter does not hold enough for this ({item}). Post what was made first, or tell your lead.",
          engine: "iVendNext did not take this entry ({item}). Tell your lead.", no_counter: "This station's counter is not set up. Tell your lead.",
          whole: "{item} or an ingredient is counted whole. The recipe makes {n} at a time: type {n}, or a number that uses whole ones.",
          wholeItem: "Something here ({item}) is counted whole. Type whole numbers.",
          no_cart: "This station records production, not tags.",
          no_type: "iVendNext has no stock entry type for this yet. Tell your lead (a Stock Entry Type of that purpose)." },
    es: { pickWorker: "Toque su nombre", changeWorker: "Cambiar de persona", thisWeek: "Esta semana: {colour}", today: "Hoy: {colour}",
          inCart: "En este carro: {n}", undo: "Deshacer la última etiqueta", cartFull: "Enviar carro",
          todayCount: "Etiquetadas hoy: {n}", thisCart: "Etiquetas de este carro", takeBack: "Retirar", close: "Cerrar",
          moreTags: "Solo se muestran las últimas {n}.", nothingYet: "Este carro aún está vacío.", slipWhat: "Carro {cart} · Piezas: {n}",
          whereTo: "¿Adónde va este carro?", cancel: "Cancelar", printed: "Impresa: {price} {category}",
          undone: "Retirada: {price} {category}", sent: "Carro {cart} enviado a {place}. Piezas: {n}.",
          kept: "Carro {cart} guardado en la sala de proceso. Piezas: {n}.",
          busy: "Este carro se está enviando. Espere un minuto y toque Enviar carro otra vez.",
          empty: "No hay etiquetas desde el último carro.", no_undo: "No hay etiqueta que retirar desde el último carro.",
          no_worker: "Toque su nombre otra vez.", no_price: "Ese precio ya no es de esta categoría. La pantalla se lee de nuevo.",
          no_colour: "El color de esta semana no está configurado. Avise a su responsable.",
          no_item: "Ningún artículo de {category} tiene el color de esta semana ({colour}). Avise a su responsable.",
          no_mask: "Este artículo no tiene etiqueta de precio configurada. Pida a su responsable que configure su máscara de código.",
          no_label: "No se puede hacer la etiqueta de este artículo. Pida a su responsable que revise su máscara y su código.",
          too_old: "Este precio todavía no se puede imprimir en una etiqueta. Avise a su responsable: iVendNext necesita una actualización.",
          no_place: "Ese destino ya no está en la lista. La pantalla se lee de nuevo.",
          no_room: "La sala de proceso no está configurada. Avise a su responsable.",
          unknown: "El enlace de esta estación no funciona o fue sustituido. Pida el nuevo enlace a su responsable.",
          not_set_up: "Esta estación no llega a iVendNext. Pida a su responsable que revise el usuario de la app y su clave.",
          unavailable: "No se aplicó. Toque otra vez.", loading: "Leyendo la estación...",
          lostTag: "Esa etiqueta no volvió. Toque el mismo precio otra vez: se imprime y se cuenta una sola vez.",
          cannotReach: "No se llega a iVendNext. Se intenta otra vez.",
          no_move: "Este carro no pudo ir a {place}. Elija otro destino o avise a su responsable.",
          noWorkers: "No hay personas configuradas para esta estación. Avise a su responsable.",
          noPrices: "No hay precios configurados. Avise a su responsable.", noColour: "Sin color esta semana. Avise a su responsable.",
          made: "Hecho", wasted: "Desperdicio", cutMode: "Despiece", post: "Registrar", howMany: "Cuántos ({uom})",
          used: "{name} usado ({uom})", cutWeight: "{name} ({uom})", why: "¿Por qué se tiró?",
          posted_made: "Hecho: {qty} {item}.", posted_wasted: "Desperdicio: {qty} {item} ({reason}).",
          posted_cut: "Despiece: {qty} de {item} registrado.", noValue: " Sin valor: {items}.",
          byWeight: " Repartido por peso: ningún corte tiene precio en la lista de venta.",
          short_part: "No hay suficiente {item} en el mostrador para este lote. Avise a su responsable.",
          lots: "{item} necesita sus lotes configurados. Avise a su responsable (Crear lote automáticamente en el artículo).", busy_post: "Esa entrada aún se está registrando. Espere un momento y toque Registrar otra vez.",
          noReasons: "No hay motivos de desperdicio configurados. Avise a su responsable.",
          noRecipes: "No hay recetas configuradas para este mostrador. Avise a su responsable.",
          lostPost: "No volvió la respuesta. Toque Registrar otra vez: se registra una sola vez.",
          noCounter: "El mostrador de esta estación no está configurado. Avise a su responsable.",
          no_qty: "Escriba cuántos y toque Registrar.", no_recipe: "Ese artículo no tiene una receta que la estación pueda usar. Avise a su responsable.",
          no_item_here: "Ese artículo no es de este mostrador. La pantalla se lee de nuevo.", no_reason: "Toque por qué se tiró.",
          no_main: "Escriba el peso de {item}.", too_much: "Los cortes pesan más que la pieza usada. Revise los pesos.",
          short: "El mostrador no tiene suficiente para esto ({item}). Registre primero lo hecho, o avise a su responsable.",
          engine: "iVendNext no aceptó esta entrada ({item}). Avise a su responsable.",
          no_counter: "El mostrador de esta estación no está configurado. Avise a su responsable.",
          whole: "{item} o un ingrediente se cuenta por unidades enteras. La receta hace {n} a la vez: escriba {n}, o un número que use unidades enteras.",
          wholeItem: "Algo aquí ({item}) se cuenta por unidades enteras. Escriba números enteros.",
          no_cart: "Esta estación registra producción, no etiquetas.",
          no_type: "iVendNext aún no tiene un tipo de entrada para esto. Avise a su responsable (un tipo de entrada de stock con ese propósito)." }
  };
  var lang = (function () {
    var want = (navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || "en"]);
    for (var i = 0; i < want.length; i++) { var l = String(want[i] || "").slice(0, 2).toLowerCase(); if (WORDS[l]) return l; }
    return "en";
  })();
  function w(key, args) {
    var s = (WORDS[lang] && WORDS[lang][key]) || WORDS.en[key] || "";
    Object.keys(args || {}).forEach(function (k) { s = s.split("{" + k + "}").join(String(args[k])); });
    return s;
  }

  var hash = new URLSearchParams(location.hash.slice(1));
  var LINK = { s: hash.get("s") || "", t: hash.get("t") || "" };
  var KEY = "pst.worker." + LINK.s + "." + LINK.t.split(".")[0];
  var $ = function (id) { return document.getElementById(id); };
  var last = null, worker = "", category = "", busy = false, printed = 0, count = 0, timer = null, noteUntil = 0, sized = "";
  var noteKey = "", pending = null, lastTag = "";   // pending: a tap whose answer was lost ({key, req}); lastTag: the tag Undo takes back
  var mine = null;                 // the worker's own tags today (0.3.0): the board's count, kept by this page's own taps

  function kept() { try { return window.localStorage.getItem(KEY) || ""; } catch (e) { return ""; } }
  function keep(v) {
    try { if (v) window.localStorage.setItem(KEY, v); else window.localStorage.removeItem(KEY); }
    catch (e) { /* not kept on this device: the worker taps their name again after a reload */ }
  }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
  function money(p) {
    var n = Number(p);
    // one fixed locale on every tile and tag, never the worker's browser language (a Spanish tablet wrote 19,99 US$)
    try { if (last && last.currency) return new Intl.NumberFormat("en", { style: "currency", currency: last.currency, currencyDisplay: "narrowSymbol" }).format(n); }
    catch (e) { /* an unknown currency code: the figure alone */ }
    return n.toFixed(2);
  }
  function call(path, extra) {
    var body = Object.assign({ s: LINK.s, t: LINK.t }, extra || {});
    return fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
                         cache: "no-store", credentials: "omit" })
      .then(function (r) { return r.json().catch(function () { return { state: "unavailable" }; }); })
      .catch(function () { return { state: "unavailable" }; });
  }
  function note(key, args, good, lasting) {
    var n = $("note");
    if (!key) { if (performance.now() >= noteUntil) { n.classList.add("is-empty"); n.textContent = ""; } noteKey = ""; return; }
    n.textContent = w(key, args); n.classList.remove("is-empty"); noteKey = key;
    n.classList.toggle("is-good", !!good);
    noteUntil = good || lasting ? 0 : performance.now() + NOTE_MS;
  }
  function reqId() {               // a tap's own id: the same tap sent again after a lost answer is found, never made twice
    var b = new Uint8Array(12), s = "";
    try { window.crypto.getRandomValues(b); } catch (e) { for (var i = 0; i < 12; i++) b[i] = Math.floor(Math.random() * 256); }
    for (var j = 0; j < b.length; j++) s += ("0" + b[j].toString(16)).slice(-2);
    return s;
  }
  function tile(label, on, fn) {
    var b = document.createElement("button");
    b.type = "button"; b.className = "ivn-btn pst-tile" + (on ? " is-on" : "");
    b.setAttribute("dir", "auto"); b.textContent = String(label);
    if (on) b.setAttribute("aria-pressed", "true");
    b.addEventListener("click", fn);
    return b;
  }
  function setBusy(on) {
    busy = on;
    Array.prototype.forEach.call(document.querySelectorAll(".pst-tile, .pst-act"), function (b) { b.disabled = on; });
  }

  // the tag's size: the settings' millimetres, on the printed page and the tag
  function size() {
    var t = (last && last.tag) || { width_mm: 50, height_mm: 30 }, want = t.width_mm + "mm " + t.height_mm + "mm";
    $("tag").style.width = t.width_mm + "mm"; $("tag").style.height = t.height_mm + "mm";
    if (sized === want) return;
    Array.prototype.forEach.call(document.styleSheets, function (sh) {
      if (!sh.href || !/page\.css$/.test(sh.href)) return;
      try { sh.insertRule("@page { size: " + want + "; margin: 0; }", sh.cssRules.length); sized = want; }
      catch (e) { /* the browser keeps its own page size: the tag still prints at its millimetres */ }
    });
  }

  // ── a fresh counter ──
  var mode = "", choice = "", reason = "", shown = "", lastBoard = "";
  function field(id, label) {
    var l = document.createElement("label"), sp = document.createElement("span"), i = document.createElement("input");
    sp.textContent = label; sp.setAttribute("dir", "auto");
    i.type = "number"; i.min = "0"; i.step = "any"; i.inputMode = "decimal"; i.className = "ivn-input"; i.id = id;
    l.appendChild(sp); l.appendChild(i);
    return l;
  }
  function picked() {
    var list = mode === "cut" ? last.cuts : (mode === "waste" ? last.waste : last.made);
    for (var i = 0; i < list.length; i++) if ((list[i].bom || list[i].item) === choice) return list[i];
    return null;
  }
  function drawFresh() {
    var a = last;
    $("colour").textContent = a.counter || "";
    if (!a.counter) note("noCounter", null, false, true);
    $("work").hidden = $("foot").hidden = true;
    $("fresh").hidden = !worker || !a.counter;
    var typed = {};                // a redraw keeps what was typed for the item whose boxes these are, and no other's
    Array.prototype.forEach.call($("fields").querySelectorAll(".ivn-input"), function (i) { typed[i.id + "|" + shown] = i.value; });
    clear($("modes")); clear($("fitems")); clear($("fields")); clear($("reasons"));
    $("fform").hidden = true;
    if (!worker || !a.counter) return;
    var modes = [];
    if (a.made.length) modes.push(["make", "made"]);
    modes.push(["waste", "wasted"]);
    if (a.cuts.length) modes.push(["cut", "cutMode"]);
    if (!a.made.length && !a.cuts.length) note("noRecipes", null, false, true);
    if (!mode || !modes.some(function (m) { return m[0] === mode; })) mode = modes[0][0];
    modes.forEach(function (m) {
      $("modes").appendChild(tile(w(m[1]), m[0] === mode, function () { mode = m[0]; choice = ""; reason = ""; drawFresh(); }));
    });
    var list = mode === "cut" ? a.cuts : (mode === "waste" ? a.waste : a.made);
    list.forEach(function (it) {
      var key = it.bom || it.item, name = it.bom ? it.carcass.name : it.name;
      $("fitems").appendChild(tile(name, key === choice, function () { choice = key; reason = ""; drawFresh(); }));
    });
    if (mode === "waste" && !a.reasons.length) note("noReasons", null, false, true);
    var it = picked();
    if (!it) { choice = ""; shown = ""; return; }
    if (mode === "cut") {
      $("fields").appendChild(field("q-used", w("used", { name: it.carcass.name, uom: it.carcass.uom })));
      it.outputs.forEach(function (o, k) { $("fields").appendChild(field("q-" + k, w("cutWeight", { name: o.name, uom: o.uom }))); });
    } else {
      $("fields").appendChild(field("q-n", w("howMany", { uom: it.uom })));
    }
    if (mode === "waste") {
      a.reasons.forEach(function (r) {
        $("reasons").appendChild(tile(r, r === reason, function () { reason = r; drawFresh(); }));
      });
    }
    Array.prototype.forEach.call($("fields").querySelectorAll(".ivn-input"), function (i) {
      if (typed[i.id + "|" + choice] !== undefined) i.value = typed[i.id + "|" + choice];
    });
    shown = choice;
    $("fform").hidden = false;
    setBusy(busy);
  }
  function value(id) { var i = $(id); return i ? i.value : ""; }
  $("fform").addEventListener("submit", function (e) {
    e.preventDefault();
    if (busy || !last) return;
    var it = picked(), path, extra;
    if (!it) return;
    if (mode === "cut") {
      var weights = {};
      it.outputs.forEach(function (o, k) { weights[o.item] = value("q-" + k); });
      path = "/pst/cut"; extra = { bom: it.bom, used: value("q-used"), weights: weights };
    } else if (mode === "waste") {
      if (!reason) { note("no_reason"); return; }
      path = "/pst/waste"; extra = { item: it.item, qty: value("q-n"), reason: reason };
    } else {
      path = "/pst/make"; extra = { item: it.item, qty: value("q-n") };
    }
    extra.worker = worker;
    var key = path + "|" + JSON.stringify(extra), req = pending && pending.key === key ? pending.req : reqId();
    extra.req = req;
    setBusy(true);
    call(path, extra).then(function (a) {
      setBusy(false);
      if (a.state === "posted") {
        pending = null;
        note("posted_" + a.what, { qty: a.qty, item: a.item, reason: a.reason || "" }, true);
        // v15: which cuts went in at no value, and a split by weight when no cut is priced (the lead may add the price)
        if (a.no_value && a.no_value.length) $("note").textContent += w("noValue", { items: a.no_value.join(", ") });
        if (a.by_weight) $("note").textContent += w("byWeight");
        Array.prototype.forEach.call($("fields").querySelectorAll(".ivn-input"), function (i) { i.value = ""; });
      } else if (a.state === "unavailable") {
        pending = { key: key, req: req };          // the next Post of the same entry is this one again
        note("lostPost");
      } else if (a.state === "busy_post") {
        note("busy_post");                          // the same entry, still posting: the next Post is this one again
      } else { pending = null; refused(a); if (a.why === "no_item_here" || a.why === "no_recipe") read(); }
    });
  });

  function draw() {
    var a = last;
    $("title").textContent = a.title || "";
    if (!a.fresh) $("colour").textContent = a.colour ? w(a.one_day ? "today" : "thisWeek", { colour: a.colour }) : w("noColour");
    if (a.fresh && !a.counter) {               // a counter the settings do not name: say so, never "no workers"
      $("colour").textContent = ""; note("noCounter", null, false, true);
      $("workers-title").hidden = $("workers").hidden = $("work").hidden = $("foot").hidden = $("fresh").hidden = true;
      $("who").hidden = $("change").hidden = true;
      return;
    }
    if (a.fresh) $("colour").textContent = a.counter;   // the counter's name, before a worker taps too (no empty pill)
    if (worker && a.workers.indexOf(worker) < 0) { worker = ""; keep(""); }
    var cats = (a.categories || []).map(function (c) { return c.name; });
    if (category && cats.indexOf(category) < 0) category = "";
    if (!category && cats.length === 1) category = cats[0];
    $("who").hidden = $("change").hidden = !worker;
    $("who").textContent = worker;
    $("today").hidden = !worker || !!a.fresh || mine === null;
    $("today").textContent = mine === null ? "" : w("todayCount", { n: mine });
    $("workers-title").hidden = $("workers").hidden = !!worker;
    $("work").hidden = $("foot").hidden = !worker || !!a.fresh;
    $("fresh").hidden = true;
    clear($("workers")); clear($("cats")); clear($("prices"));
    if (!worker) {
      $("workers-title").textContent = a.workers.length ? w("pickWorker") : w("noWorkers");
      a.workers.forEach(function (n) {
        $("workers").appendChild(tile(n, false, function () { worker = n; keep(n); mine = null; note(""); draw(); read(); }));
      });
      return;
    }
    if (a.fresh) { drawFresh(); return; }
    if (!a.categories.length) note("noPrices");
    a.categories.forEach(function (c) {
      $("cats").appendChild(tile(c.name, c.name === category, function () { category = c.name; draw(); }));
      if (c.name !== category) return;
      c.prices.forEach(function (p) { $("prices").appendChild(tile(money(p), false, function () { tap(c.name, p); })); });
    });
    $("count").textContent = w("inCart", { n: count });
    setBusy(busy);
  }

  function read() {
    clearTimeout(timer);
    return call("/pst/board", worker ? { worker: worker } : {}).then(function (a) {
      if (a.state === "open") {
        var same = JSON.stringify(a) === lastBoard;   // unchanged: no redraw, so a box being typed in keeps its focus
        lastBoard = JSON.stringify(a);
        last = a; count = a.cart || 0; size();
        if (a.today !== undefined) mine = a.today === null ? null : Number(a.today) || 0;
        if (noteKey === "cannotReach") note("");
        if (!same || !a.fresh) draw();
        timer = setTimeout(function () { if (!busy) read(); else timer = setTimeout(read, RETRY_MS); }, READ_MS);
      } else {
        note(a.state === "unavailable" ? "cannotReach" : (WORDS.en[a.state] ? a.state : "cannotReach"), null, false, true);
        if (a.state !== "unknown") timer = setTimeout(read, RETRY_MS);
      }
    });
  }

  function printLabel(big, what, code, job, slip) {
    var title = document.title;
    $("tag").classList.toggle("is-slip", !!slip);
    $("tag-price").textContent = big;
    $("tag-what").textContent = what;
    clear($("tag-bars"));          // a slip carries no bars: nothing scans a cart's number, and the place needs the room
    if (!slip) $("tag-bars").appendChild(window.pstCode128.svg(document, code, Math.round(((last.tag || {}).height_mm || 30) * 0.36)));
    $("tag-digits").textContent = code;
    document.title = job;                                // a kept print job is named by its tag or its cart
    try { window.print(); } finally { document.title = title; }
    printed += 1;
    document.body.setAttribute("data-printed", String(printed));
  }
  function printTag(t) { printLabel(money(t.price), t.category + " · " + t.colour, t.barcode, "tag " + (t.name || t.barcode)); }
  // 0.3.0: a sent cart's slip, on the same label: where it goes in large, the cart and its pieces, its number
  function printSlip(a) { printLabel(a.place, w("slipWhat", { cart: a.cart, n: a.pieces }), a.cart, "cart " + a.cart, true); }

  function refused(a) {
    if (a.state === "refused" && WORDS.en[a.why]) {
      // 0.5.0: refused because a part of something counted whole would be left (a page opened earlier says the engine's words)
      note(a.whole ? (a.n ? "whole" : "wholeItem") : a.why,
           { colour: a.colour || "", category: a.category || "", place: a.place || "", item: a.item || "", n: a.n || "" });
      if (a.why === "no_price" || a.why === "no_place" || a.why === "no_worker") read();
    } else note(WORDS.en[a.state] ? a.state : "unavailable");
  }

  function tap(cat, price) {
    if (busy) return;
    setBusy(true);
    var key = worker + "|" + cat + "|" + price, req = pending && pending.key === key ? pending.req : reqId();
    call("/pst/tag", { worker: worker, category: cat, price: price, req: req }).then(function (a) {
      setBusy(false);
      if (a.state === "tagged") {
        pending = null; lastTag = a.tag.name || "";
        printTag(a.tag); count += 1; if (mine !== null) mine += 1;
        note("printed", { price: money(a.tag.price), category: a.tag.category }, true);
        draw();
      } else if (a.state === "unavailable") {
        pending = { key: key, req: req };          // the next tap of the same price is this tap again
        note("lostTag");
      } else { pending = null; refused(a); }
    });
  }

  function takeBack(name, row) {      // the last tag (name "" when none was printed here), or one of the cart's list
    if (busy) return;
    setBusy(true);
    call("/pst/undo", name ? { tag: name } : {}).then(function (a) {
      setBusy(false);
      if (a.state === "undone") {
        if (!name || a.tag.name === lastTag) lastTag = "";
        count = Math.max(0, count - 1);
        if (mine !== null && a.tag.worker === worker) mine = Math.max(0, mine - 1);
        if (row && row.parentNode) row.parentNode.removeChild(row);
        note("undone", { price: money(a.tag.price), category: a.tag.category || "" }, true);
        draw();
      } else refused(a);
    });
  }
  $("undo").addEventListener("click", function () { takeBack(lastTag, null); });
  // 0.3.0: the cart's tags, newest first, each with its own Take back
  $("count").addEventListener("click", function () {
    if (busy || !last) return;
    setBusy(true);
    call("/pst/tags").then(function (a) {
      setBusy(false);
      if (a.state !== "open") { refused(a); return; }
      if (!(a.tags || []).length) { count = 0; draw(); note("nothingYet"); return; }   // no empty list opened
      clear($("tags-list"));
      (a.tags || []).forEach(function (t) {
        var li = document.createElement("li"), sp = document.createElement("span"), b = document.createElement("button");
        sp.setAttribute("dir", "auto"); sp.textContent = money(t.price) + " " + (t.category || "") + (t.worker ? " · " + t.worker : "");
        b.type = "button"; b.className = "ivn-btn pst-act"; b.textContent = w("takeBack"); b.setAttribute("data-tag", t.name);
        b.addEventListener("click", function () { takeBack(t.name, li); });
        li.appendChild(sp); li.appendChild(b); $("tags-list").appendChild(li);
      });
      if (!a.more) count = (a.tags || []).length;      // what the cart holds now (another tablet on this link counts too)
      $("tags-more").hidden = !a.more;
      $("tags-more").textContent = w("moreTags", { n: (a.tags || []).length });
      draw();
      window.ivnKit.openDialog($("tags-dialog"));
    });
  });
  function askWhere() {
    clear($("places"));
    last.places.forEach(function (p) {
      $("places").appendChild(tile(p.label, false, function () { window.ivnKit.closeDialog($("places-dialog")); send(p.warehouse); }));
    });
    window.ivnKit.openDialog($("places-dialog"));
  }
  $("full").addEventListener("click", function () {
    if (busy || !last) return;
    if (count) { askWhere(); return; }
    // never asks where an empty cart goes (it then named the last cart). The board is read again first: another tablet on
    // this link may have tagged since, and a cart received but not sent yet (a place refused, an answer lost) is continued
    read().then(function () { if (count || (last && last.open_cart)) askWhere(); else note("nothingYet"); });
  });
  function send(where) {
    if (busy) return;
    setBusy(true);
    call("/pst/cart", { warehouse: where }).then(function (a) {
      setBusy(false);
      if (a.state === "sent") {
        count = 0; lastTag = ""; pending = null;
        if (!a.kept) printSlip(a);
        note(a.kept ? "kept" : "sent", { cart: a.cart, n: a.pieces, place: a.place }, true);
        draw();
      } else refused(a);
    });
  }
  $("change").addEventListener("click", function () { worker = ""; keep(""); note(""); draw(); });

  $("change").textContent = w("changeWorker");
  $("undo").textContent = w("undo");
  $("full").textContent = w("cartFull");
  $("post").textContent = w("post");
  $("places-title").textContent = w("whereTo");
  $("places-close").textContent = w("cancel");
  $("tags-title").textContent = w("thisCart");
  $("tags-close").textContent = w("close");
  document.documentElement.setAttribute("lang", lang);
  window.addEventListener("hashchange", function () { location.reload(); });
  window.addEventListener("online", function () { read(); });
  worker = kept();
  if (!LINK.s || !LINK.t) { note("unknown"); return; }
  note("loading", null, true);
  read().then(function () { if (last && noteKey === "loading") note(""); });
})();
