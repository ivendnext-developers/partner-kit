// S92 — the member's page. Its address carries #s=<the retailer's site>&t=<number>.<runs out>.<signature>; the part after
// # is never sent to a server in an address, only in the body of the calls below. The page shows nothing about the member.
(function () {
  "use strict";
  var WORDS = {
    en: { title: "Add your card to your phone", apple: "Add to Apple Wallet", google: "Add to Google Wallet",
          laptop: "Open this page on your phone.", hint: "Then show the card at the counter.", busy: "Please try again in a few minutes.",
          unknown: "This link no longer works. Ask the store for a new card.", wait: "One moment…" },
    ar: { title: "أضف بطاقتك إلى هاتفك", apple: "إضافة إلى Apple Wallet", google: "إضافة إلى Google Wallet",
          laptop: "افتح هذه الصفحة على هاتفك.", hint: "ثم أظهر البطاقة عند الدفع.", busy: "يرجى المحاولة مرة أخرى بعد دقائق.",
          unknown: "لم يعد هذا الرابط يعمل. اطلب من المتجر بطاقة جديدة.", wait: "لحظة من فضلك…" },
    es: { title: "Añada su tarjeta al teléfono", apple: "Añadir a Apple Wallet", google: "Añadir a Google Wallet",
          laptop: "Abra esta página en su teléfono.", hint: "Después muestre la tarjeta en la caja.", busy: "Inténtelo de nuevo en unos minutos.",
          unknown: "Este enlace ya no funciona. Pida una tarjeta nueva en la tienda.", wait: "Un momento…" }
  };
  var lang = (navigator.language || "en").slice(0, 2).toLowerCase();
  var W = WORDS[lang] || WORDS.en;
  if (WORDS[lang]) { document.documentElement.lang = lang; }
  if (lang === "ar") { document.documentElement.dir = "rtl"; }

  var hash = new URLSearchParams(location.hash.slice(1));
  var who = { s: hash.get("s") || "", t: hash.get("t") || "" };
  var phone = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
  var hint = (phone ? "" : W.laptop + " ") + W.hint;
  var $ = function (id) { return document.getElementById(id); };

  function call(path) {
    return fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(who),
                         credentials: "omit", cache: "no-store" })
      .then(function (r) { return r.json(); })
      .catch(function () { return { state: "unavailable" }; });
  }

  function say(state) {                                  // nothing to add: one sentence and no button
    document.querySelector("main").classList.add("plain");
    $("title").textContent = "";
    $("wallets").textContent = "";
    $("note").textContent = state === "unknown" ? W.unknown : W.busy;
  }

  function button(text, press) {
    var b = document.createElement("button");
    b.type = "button";
    b.textContent = text;
    b.addEventListener("click", function () { press(b); });
    return b;
  }

  // The phone opens the card file itself when it is the answer to a form; the link travels in the form's body.
  function apple() {
    var f = $("apple");
    f.elements.s.value = who.s;
    f.elements.t.value = who.t;
    f.submit();
  }

  function google(b) {
    b.disabled = true;
    $("note").textContent = W.wait;
    call("/wlc/google").then(function (v) {
      if (v.state !== "open") { say(v.state); return; }
      b.disabled = false;
      $("note").textContent = hint;
      location.href = v.url;
    });
  }

  function show(v) {
    if (v.state !== "open") { say(v.state); return; }
    var name = document.createElement("bdi");            // the retailer's words keep their own direction
    name.textContent = v.name;
    $("name").appendChild(name);
    $("title").textContent = W.title;
    // a phone is offered its own wallet alone, when the retailer has it: it cannot open the other's card
    var android = /Android/i.test(navigator.userAgent);
    if (v.apple && !(phone && android && v.google)) { $("wallets").appendChild(button(W.apple, apple)); }
    if (v.google && !(phone && !android && v.apple)) { $("wallets").appendChild(button(W.google, google)); }
    $("note").textContent = hint;
  }

  if (!who.s || !who.t) { say(hash.get("e") === "busy" ? "busy" : "unknown"); return; }
  call("/wlc/open").then(show);
})();
