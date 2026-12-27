/* S96 — the till's Bill account page. The till opens it as a sheet with a signed context in the address's fragment (#ctx=…).
   The page holds no secret: it takes the context out of the address bar and sends it with each call. Use this account makes the
   payment's record; the service answers the till, and the till shows its own sheet with Apply. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var ASK = "Close this page and press Bill account again.";
  var state = { ctx: "", at: "", offer: "", turn: 0, busy: false };

  function note(words, calm) { $("note").textContent = words || ""; $("note").hidden = !words; $("note").classList.toggle("is-calm", !!calm); }
  function busy(on) { state.busy = on; $("look").disabled = on; $("use").disabled = on; }
  function post(verb, body, seconds) {
    body.ctx = state.ctx; body.at = state.at;
    var stop = new AbortController(), late = setTimeout(function () { stop.abort(); }, seconds * 1000);
    return fetch("/bil/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), credentials: "omit", cache: "no-store", signal: stop.signal })
      .then(function (r) { return r.json(); })
      .catch(function () { return { state: "told", why: "No answer. " + ASK }; })
      .then(function (a) { clearTimeout(late); if (a.at) state.at = a.at; return a; });
  }
  function drop() { state.offer = ""; $("found").hidden = true; }
  function row(id, words) { $(id).textContent = words || ""; $(id).hidden = !words; $(id).previousElementSibling.hidden = !words; }

  /* a number changed after its lookup is another account: what was found goes away with the first key */
  $("account").addEventListener("input", function () { state.turn += 1; if (state.offer) { drop(); note(""); } });
  $("ask").addEventListener("submit", function (e) {
    e.preventDefault();
    if (state.busy) return;
    var turn = state.turn += 1;
    drop(); busy(true); note("Looking up…", true);
    post("lookup", { account: $("account").value }, 20).then(function (a) {
      busy(false);
      if (turn !== state.turn) { note(""); return; }
      if (a.state !== "ok") { note(a.why || ASK); $("account").focus(); $("account").select(); return; }
      state.offer = a.offer; note("");
      row("f-account", a.account); row("f-name", a.name); row("f-owed", a.owed); row("f-takes", a.takes);
      $("found").hidden = false; $("use").focus();
    });
  });
  $("use").addEventListener("click", function () {
    if (state.busy || !state.offer) return;
    busy(true); note("Adding it to the sale…", true);
    post("use", { offer: state.offer }, 20).then(function (a) {
      if (a.state === "ok") { window.parent.postMessage({ type: "ivendnext:done" }, "*"); return; }      /* carries nothing: the till asks the site */
      busy(false); note(a.why || ASK);
    });
  });

  var m = /(?:^#|&)ctx=([^&]+)/.exec(location.hash || "");
  if (!m) { note(ASK); return; }
  state.ctx = decodeURIComponent(m[1]);
  history.replaceState(null, "", location.pathname);
  post("open", {}, 20).then(function (a) {
    if (a.theme && window.ivnKit) { ivnKit.applyTheme(a.theme); ivnKit.applyDir(a.lang); }
    if (a.state !== "ok") { note(a.why || ASK); return; }
    note(""); $("biller").textContent = a.biller; $("typed-as").textContent = a.typed_as;
    $("ask").hidden = false; $("account").focus();
  });
})();
