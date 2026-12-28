// S97 — a customer's stamp card. Its address carries #s=<the retailer's site>&t=<the card>.<signature>; the part after # is never sent to a server in the
// address, only in the body of the one call below. It shows the stores, stamps, days and rewards: no name, no phone, no purchase and no coupon code.
(function () {
  "use strict";
  var WORDS = {
    en: { held: "Stamps you have", owed: "Stamps to make up after a return: ", one: "stamp", steps: "stamps", ready: "Ready. Ask for it when you pay. Stamps left after it: ", more: "Still needed: ",
          worth: "Your stamps are worth: ", or: " or ", spend: " (at least {n} more)", buy: " (at least {n} more units)", buy1: " (1 more unit)", unit1: "One stamp for each unit you buy.", at: "At: ", every: "At every store.", others: " and {n} more stores",
          spent: "One stamp for each {n} spent in one purchase.", units: "One stamp for each {n} units you buy.", some: " Some goods do not count.",
          collect: "Collect until ", swap: "Rewards until ", closed: "This stamp card has ended. Thank you.", paused: "This stamp card is paused for now.",
          unknown: "This link does not work. It may have been cut short: open it again from your message, or ask in the store. Your stamps are safe.", unavailable: "Please try again in a few minutes.", wait: "One moment…" },
    ar: { held: "الأختام لديك", owed: "أختام يجب تعويضها بعد إرجاع: ", one: "ختم", steps: "أختام", ready: "جاهزة. اطلبها عند الدفع. الأختام المتبقية بعدها: ", more: "ما زلت تحتاج: ",
          worth: "أختامك تساوي: ", or: " أو ", spend: " ({n} أخرى على الأقل)", buy: " ({n} وحدات أخرى على الأقل)", buy1: " (وحدة واحدة أخرى)", unit1: "ختم واحد لكل وحدة تشتريها.", at: "في: ", every: "في جميع المتاجر.", others: " و{n} متاجر أخرى",
          spent: "ختم واحد لكل {n} تنفقها في عملية شراء واحدة.", units: "ختم واحد لكل {n} وحدات تشتريها.", some: " بعض السلع لا تُحتسب.",
          collect: "اجمع حتى ", swap: "استبدل حتى ", closed: "انتهت بطاقة الأختام هذه. شكرًا لك.", paused: "بطاقة الأختام هذه متوقفة مؤقتًا.",
          unknown: "هذا الرابط لا يعمل. ربما وصل ناقصًا: افتحه مرة أخرى من رسالتك أو اسأل عند الدفع. أختامك محفوظة.", unavailable: "يرجى المحاولة مرة أخرى بعد دقائق.", wait: "لحظة من فضلك…" },
    es: { held: "Sellos acumulados", owed: "Sellos por reponer tras una devolución: ", one: "sello", steps: "sellos", ready: "Lista. Pídala en la caja. Sellos que le quedan después: ", more: "Faltan: ",
          worth: "Sus sellos valen: ", or: " o ", spend: " (al menos {n} más)", buy: " (al menos {n} unidades más)", buy1: " (1 unidad más)", unit1: "Un sello por cada unidad que compre.", at: "En: ", every: "En todas las tiendas.", others: " y {n} tiendas más",
          spent: "Un sello por cada {n} gastados en una misma compra.", units: "Un sello por cada {n} unidades que compre.", some: " Algunos artículos no cuentan.",
          collect: "Junte sellos hasta el ", swap: "Canjee hasta el ", closed: "Esta tarjeta de sellos ha terminado. Gracias.",
          paused: "Esta tarjeta de sellos está en pausa por ahora.", unknown: "Este enlace no funciona. Puede que haya llegado incompleto: ábralo otra vez desde su mensaje o pregunte en la caja. Sus sellos están a salvo.",
          unavailable: "Inténtelo de nuevo en unos minutos.", wait: "Un momento…" }
  };
  var lang = (navigator.language || "en").slice(0, 2).toLowerCase();
  var W = WORDS[lang] || WORDS.en;
  if (lang === "ar") { document.documentElement.dir = "rtl"; }
  if (WORDS[lang]) { document.documentElement.lang = lang; }
  var $ = function (id) { return document.getElementById(id); };

  // The retailer's own words keep their own direction on an Arabic page.
  function own(el, text) {
    var b = document.createElement("bdi");
    b.textContent = text || "";
    el.textContent = "";
    el.appendChild(b);
  }

  function day(iso) {
    var p = String(iso || "").split("-");
    if (p.length !== 3) { return ""; }
    return new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).toLocaleDateString(document.documentElement.lang, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  }

  // An amount as the customer reads it, with the currency's own sign; a plain number where the service sent no currency.
  function money(n, currency) {
    try {
      return n.toLocaleString(document.documentElement.lang, currency ? { style: "currency", currency: currency, currencyDisplay: "narrowSymbol" } : { minimumFractionDigits: 2 });
    } catch (e) { return n.toLocaleString(document.documentElement.lang); }
  }

  function count(n, v) { return v.units ? n.toLocaleString(document.documentElement.lang) : money(n, v.currency); }

  function toGo(s, v) { return s.to_go ? (v.units ? (s.to_go === 1 ? W.buy1 : W.buy) : W.spend).replace("{n}", count(s.to_go, v)) : ""; }

  // Words of ours, then the retailer's own, each in its own direction.
  function list(el, first, names, between, last) {
    el.textContent = names.length ? first : "";
    names.forEach(function (n, i) {
      var b = document.createElement("bdi");
      b.textContent = n;
      if (i) { el.appendChild(document.createTextNode(between)); }
      el.appendChild(b);
    });
    if (names.length && last) { el.appendChild(document.createTextNode(last)); }
  }

  function step(s, v) {
    var open = v.state === "open", held = v.held;
    var li = document.createElement("li"), need = document.createElement("div"), reward = document.createElement("div");
    reward.className = "reward";
    own(reward, s.reward);
    need.className = "need";
    need.textContent = s.stamps + " " + (s.stamps === 1 ? W.one : W.steps) + (s.more ? " · " + W.more + s.more + toGo(s, v) : open ? " · " + W.ready + (held - s.stamps) : "");
    li.className = s.more ? "" : "done";
    li.appendChild(reward);
    li.appendChild(need);
    return li;
  }

  function show(v) {
    var full = v.state === "open" || v.state === "paused";
    $("card").classList.toggle("empty", !full);
    own($("company"), full ? v.company : "");
    own($("title"), v.title);
    $("note").textContent = full ? (v.state === "paused" ? W.paused : "") : (W[v.state] || W.unavailable);
    if (!full) { return; }
    $("held").textContent = v.held;
    $("label").textContent = W.held;
    $("owed").textContent = v.owed ? W.owed + v.owed : "";
    list($("worth"), W.worth, v.state === "open" ? v.steps.filter(function (s) { return !s.more; }).map(function (s) { return s.reward; }) : [], W.or, "");
    if (v.stores.length) { list($("stores"), W.at, v.stores, ", ", v.more_stores ? W.others.replace("{n}", v.more_stores) : ""); } else { $("stores").textContent = v.all_stores ? W.every : ""; }
    $("earn").textContent = v.one_for ? (v.units ? (v.one_for === 1 ? W.unit1 : W.units) : W.spent).replace("{n}", count(v.one_for, v)) + (v.some_goods ? W.some : "") : "";
    $("collect").textContent = W.collect + day(v.collect_until);
    $("swap").textContent = W.swap + day(v.swap_until);
    $("steps").textContent = "";
    v.steps.forEach(function (s) { $("steps").appendChild(step(s, v)); });
  }

  window.addEventListener("hashchange", function () { location.reload(); });     // the whole link opened over a cut one
  var hash = new URLSearchParams(location.hash.slice(1));
  $("card").classList.add("empty");
  $("note").textContent = W.wait;
  if (!hash.get("s") || !hash.get("t")) { show({ state: "unknown" }); return; }
  fetch("stc/open", { method: "POST", headers: { "Content-Type": "application/json" }, credentials: "omit", cache: "no-store",
                      body: JSON.stringify({ s: hash.get("s"), t: hash.get("t") }) })
    .then(function (r) { return r.json(); }).then(show).catch(function () { show({ state: "unavailable" }); });
})();
