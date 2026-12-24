/* S76 — the till's Delivery slot page. The till opens it as a sheet with a signed context in the address's fragment
   (#ctx=…). The page holds no secret: it takes the context out of the address bar and sends it with each call. A tap on a
   window books it at once; the service answers the till, and the till shows its own sheet with Apply. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var ASK = "Close this page and press Delivery slot again.";
  var DOWN = "iVendNext did not answer. Close this page and press Delivery slot again.";
  var state = { ctx: "", at: "", days: [], busy: false };

  function make(tag, cls, words) { var el = document.createElement(tag); if (cls) el.className = cls; if (words != null) el.textContent = String(words); el.dir = "auto"; return el; }
  function note(words, calm) { $("note").textContent = words || ""; $("note").hidden = !words; $("note").classList.toggle("is-calm", !!calm); }
  function zone() { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) { return ""; } }
  function busy(on) {
    state.busy = on;
    Array.prototype.forEach.call(document.querySelectorAll("button"), function (b) { b.disabled = on || b.dataset.full === "1"; });
  }

  function post(verb, body, down) {
    body.ctx = state.ctx; body.at = state.at; body.tz = zone();         /* until when a window can be booked goes by this till's clock */
    var stop = new AbortController(), late = setTimeout(function () { stop.abort(); }, 20000);
    return fetch("/dlv/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      credentials: "omit", cache: "no-store", signal: stop.signal })
      .then(function (r) { return r.json(); })
      .catch(function () { return { state: "unavailable", why: down }; })
      .then(function (a) { clearTimeout(late); return a; });
  }

  function draw() {
    var box = $("days"); box.textContent = "";
    state.days.forEach(function (d) {
      var part = make("section", "dls-day"); part.appendChild(make("h2", "", d.words));
      d.windows.forEach(function (w) {
        var full = !(w.left > 0), b = make("button", "ivn-btn dls-window"); b.type = "button";
        b.appendChild(make("span", "dls-words", w.words));
        b.appendChild(make("span", "dls-left", full ? "Full" : w.left === 1 ? "1 place" : w.left + " places"));
        if (full) { b.disabled = true; b.dataset.full = "1"; }
        b.addEventListener("click", function () { book(d.day, w.window); });
        part.appendChild(b);
      });
      box.appendChild(part);
    });
  }
  /* from: "" the first day with a place (or the day the sale is planned for); add: under the days already shown */
  function load(from, add, say) {
    busy(true);
    if (!state.days.length) note("Loading…", true);
    return post("slot-days", { from: from }, DOWN).then(function (a) {
      busy(false);
      state.at = a.at || state.at;
      if (a.theme && window.ivnKit) { ivnKit.applyTheme(a.theme); ivnKit.applyDir(a.lang); }
      if (a.state !== "ok") {
        if (!add) { state.days = []; draw(); $("later").hidden = true; }
        $("earlier").hidden = !a.earlier; $("earlier").dataset.from = a.earlier || "";
        note(a.why || ASK); return;
      }
      state.days = add ? state.days.concat(a.days) : a.days;
      if (!add) { $("earlier").hidden = !a.earlier; $("earlier").dataset.from = a.earlier || ""; }
      $("later").hidden = !a.later; $("later").dataset.from = a.later || "";
      note(say || a.say); draw();
    });
  }
  function book(day, window_) {
    if (state.busy) return;
    note("Booking…", true); busy(true);
    post("slot-book", { day: day, window: window_ }, "Not added. Tap the window again.").then(function (a) {
      if (a.state === "held") { window.parent.postMessage({ type: "ivendnext:done" }, "*"); return; }      /* carries nothing: the till asks the site */
      busy(false);
      if (a.state === "refused") { load(state.days.length ? state.days[0].day : "", false, a.why); return; }        /* the places as they are now */
      note(a.why || ASK);
    });
  }
  $("later").addEventListener("click", function () { load(this.dataset.from, true); });
  $("earlier").addEventListener("click", function () { load(this.dataset.from, false); });

  var m = /(?:^#|&)ctx=([^&]+)/.exec(location.hash || "");
  if (!m) { note(ASK); return; }
  state.ctx = decodeURIComponent(m[1]);
  history.replaceState(null, "", location.pathname);
  load("", false);
})();
