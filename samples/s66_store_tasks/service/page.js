/* S66 — the store's checklist page. It holds no secret: the retailer's Desk opens it with a signed context in the
   address's fragment (#ctx=…), which the page sends once to its own server and takes out of the address bar; the
   server answers with a session of its own, kept for this tab only. Every answer is a call to the server, which grades
   it and writes it under the signed-in user's name. An answer that could not be sent is kept on this phone and sent
   again with "Send again"; so is a photo, for as long as this page stays open. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var KEY_T = "tsk:t", KEY_STORE = "tsk:store", KEY_UNSENT = "tsk:unsent";
  var state = { t: null, mode: "run", user: "", stores: [], store: null, run: null, msg: null };
  /* 0.5.1: the pictures not sent yet, by their key in the list of what is not sent (too big for the phone's own store), and those on their way */
  var photos = {}, going = {};

  function text(el, words) { el.textContent = words == null ? "" : String(words); return el; }
  function make(tag, cls, words) { var el = document.createElement(tag); if (cls) el.className = cls; if (words != null) text(el, words); el.dir = "auto"; return el; }
  function show(id, on) { $(id).hidden = !on; }
  /* a line of words and links: a string is text, an element is placed as it is */
  function line(cls, parts) {
    var p = make("p", cls);
    parts.forEach(function (x) { if (x) p.appendChild(typeof x === "string" ? document.createTextNode(x) : x); });
    return p;
  }
  /* the page sits in Desk's frame and may not open the window (partner_page.md): the words name the place (KITAPPSOWED3) */
  var TODO_PLACE = "your To Do list (search To Do in iVendNext)";
  function note(words, ok, still) {
    text($("note"), words || ""); show("note", !!words);
    $("note").className = "ivn-banner tsk-note" + (ok ? " is-ok" : "");   /* a line that something went well is not pink */
    if (words && !still) $("note").scrollIntoView({ block: "nearest" });   /* a refusal after a tap at the bottom of a long list */
  }

  /* 0.4.0 (the F229 walk): what a tap on a question answers is said on that question, never in the banner at the top,
     which moved the page away from the question */
  function say(r, words, aside) { state.msg = words ? { row: r.name, words: words, aside: !!aside } : null; }   /* aside: about a photo, never about what is typed */
  function supervisor() { return state.mode === "certify"; }

  function post(verb, body) {
    body.t = state.t;
    return fetch("/tsk/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body), credentials: "omit", cache: "no-store" })
      .then(function (r) { return r.json().catch(function () { return { state: "unavailable" }; }); })
      .catch(function () { return { state: "unavailable" }; });
  }

  function trouble(a) {
    if (a.state === "late") { note(a.why || "Your page ran out. Open Checklists again: your answers are kept."); return true; }
    if (a.state === "not_set_up" || a.state === "unavailable" || a.state === "unknown") {
      note(a.why || "iVendNext did not answer. Tap Send again."); return true;
    }
    return false;
  }

  /* a date as every reader reads it, 10 Dec 2026, never the database's 2026-12-10 (the supermarket walk) */
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function day(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    return m ? (+m[3]) + " " + MONTHS[+m[2] - 1] + " " + m[1] : (iso || "");
  }

  /* ── opening ── */
  var asked = (function () { var q = /[?&]run=([^&#]+)/.exec(location.search || ""); return q ? decodeURIComponent(q[1]) : ""; })();
  function start() {
    var m = /(?:^#|&)ctx=([^&]+)/.exec(location.hash || "");
    if (m) {
      history.replaceState(null, "", location.pathname);
      return post("open", { ctx: decodeURIComponent(m[1]) }).then(opened);
    }
    var kept = sessionStorage.getItem(KEY_T);
    if (kept) { try { return opened(JSON.parse(kept)); } catch (e) { /* fall through */ } }
    note("Open Checklists again from iVendNext. If this stays, ask your manager to check its setup.");
  }

  function opened(a) {
    if (a.state === "no_user") { note("This page needs the signed-in user: ask your manager to send the user on the page."); return; }
    if (a.state === "unknown") { note("Open Checklists again from iVendNext. If this stays, ask your manager to check its setup."); return; }
    if (trouble(a)) return;
    sessionStorage.setItem(KEY_T, JSON.stringify(a));
    state.t = a.t; state.mode = a.mode; state.user = a.user; state.stores = a.stores || [];
    state.today = a.today;
    if (window.ivnKit) { ivnKit.applyTheme(a.theme); ivnKit.applyDir(a.lang); }
    text($("title"), a.mode === "certify" ? "Certify checklists" : "Checklists");
    text($("sub"), day(a.today));
    unsentBar();
    if (a.open_run) return openRun(a.open_run);
    if (asked) return openRun(asked);           /* *Answer this checklist* on the run's form (TSKDESKDOOR) */
    if (a.store) return openStore(a.store);     /* 0.3.0: iVendNext Handheld sends the store its user chose */
    var kept = localStorage.getItem(KEY_STORE);
    if (kept && state.stores.indexOf(kept) >= 0) return openStore(kept);
    if (state.stores.length === 1) return openStore(state.stores[0]);   /* one store: nothing to pick */
    pickStore();
  }

  function pickStore() {
    show("today", false); show("run", false); show("back", false);
    var box = $("stores"); box.textContent = "";
    if (!state.stores.length) { note("No checklist is open in any store today."); return; }
    state.stores.forEach(function (s) {
      var b = make("button", "ivn-btn tsk-item", s); b.type = "button";
      b.addEventListener("click", function () { localStorage.setItem(KEY_STORE, s); openStore(s); });
      box.appendChild(b);
    });
    show("pick", true);
  }

  function openStore(store, done) {
    state.store = store; note("");
    /* the heading a run put up goes back to the page's own (KITAPPSOWED3: Back kept the run's heading and banner) */
    text($("title"), state.mode === "certify" ? "Certify checklists" : "Checklists"); text($("sub"), day(state.today));
    show("pick", false); show("run", false); show("back", false);
    text($("store-name"), store);
    post("runs", { store: store }).then(function (a) {
      if (trouble(a)) return;
      var box = $("runs"); box.textContent = "";
      if (!a.runs.length) box.appendChild(make("p", "ivn-muted", "No checklist is open in this store today."));
      if (done) note(done, true);         /* Done's line, once the list it stands over is in (a weak signal keeps the run) */
      a.runs.forEach(function (r) {
        var b = make("button", "ivn-btn tsk-item"); b.type = "button";
        b.appendChild(make("span", "tsk-item-title", r.template));
        var due = (r.due || "").slice(11, 16), next = (r.due || "").slice(0, 10) > (r.run_date || "") && due;   /* 0.5.1: a night checklist, due the next day */
        /* the colleague's list says how far each checklist is (the F229 walk), never a score */
        var state_ = r.status === "Certified" ? "certified" : r.total ? r.answered + " of " + r.total + " done" :
          r.total === 0 ? "not started" : "open";
        var words = day(r.run_date) + (due ? " · due " + (next ? day(r.due) + " " : "") + due : "") + " · " + state_ +
          (supervisor() ? " · score " + (r.score || 0) + " %" : "") +
          (r.findings ? " · " + r.findings + " not in order" : "");
        b.appendChild(make("span", "tsk-item-sub", words));
        b.addEventListener("click", function () { openRun(r.name); });
        box.appendChild(b);
      });
      show("today", true);
    });
  }

  /* ── one run ── */
  function openRun(name) {
    note(""); say(null);
    post("run", { run: name }).then(function (a) {
      if (trouble(a)) return;
      if (a.state === "refused") { note(a.why); return; }
      drawRun(a.run);
      if (!supervisor()) toNext(a.run); else window.scrollTo(0, 0);   /* the supervisor reads from the top, under Not yet */
    });
  }

  /* the first question with no answer, in view, once one is answered: a colleague back from an interruption carries on */
  function toNext(run) {
    var i = -1;
    run.rows.some(function (r, k) { if (!r.result) { i = k; return true; } return false; });
    if (i <= 0) { window.scrollTo(0, 0); return; }
    var li = $("rows").children[i];
    if (li && li.scrollIntoView) li.scrollIntoView({ block: "center" });
  }

  function drawRun(run) {
    state.run = run;
    if (run.store) state.store = run.store;      /* opened by its door: Back lands on this run's store (KITAPPSOWED3) */
    show("pick", false); show("today", false); show("run", true); show("back", !!state.store || state.stores.length > 0);
    text($("title"), run.template); text($("sub"), run.store + " · " + day(run.run_date));
    var answered = run.rows.filter(function (r) { return r.result; }).length;
    var left = run.rows.filter(function (r) { return r.required && !r.result; }).length;
    /* the colleague's words (the F229 walk): how far they are, never a score; the supervisor keeps the score */
    var words = answered + " of " + run.rows.length + " done";
    if (supervisor()) words += " · score " + run.score + " %";
    if (run.findings) words += " · " + run.findings + " not in order";
    if (run.status === "Certified") words += " · certified" + (run.certified_by_name ? " by " + run.certified_by_name : "");
    else if (run.step) words += " · at " + run.step + ": no answers until it is sent back";   /* a step the retailer added */
    else if (left) words += " · " + left + " required left";
    else if (answered) words += " · The checklist is done.";
    text($("progress"), words);
    /* a figure typed and not yet saved stays in its box across a redraw of the same run (a photo taken of the gauge,
       say, of this item or another): not on the item whose answer was just kept or refused, whose box shows what is kept */
    var typed = {};
    if (state.drawn === run.name)
      Array.prototype.forEach.call($("rows").children, function (li) {
        if (li.typed && li.typed.value !== li.typed.was) typed[li.row] = { value: li.typed.value, answer: li.answer };
      });
    state.drawn = run.name;
    var list = $("rows"); list.textContent = "";
    run.rows.forEach(function (r) {
      var li = list.appendChild(drawRow(run, r));
      var t = typed[r.name];
      if (li.typed && t && t.answer === r.answer && !(state.msg && state.msg.row === r.name && !state.msg.aside)) li.typed.value = t.value;
    });
    var gaps = run.missing || [];
    if (state.mode === "certify" && run.status !== "Certified" && gaps.length)    /* the step is not offered yet: say why */
      note("Not yet: " + gaps.length + (gaps.length === 1 ? " required item has" : " required items have") + " no answer: " +
           gaps.slice(0, 5).join(", ") + (gaps.length > 5 ? " and " + (gaps.length - 5) + " more" : "") + ".", false, true);
    show("sign", state.mode === "certify" && run.status !== "Certified" && !gaps.length);
    text($("certify-run"), run.name);   /* Desk's frame may not open the window: the words name the place (partner_page.md) */
    show("sign-desk", !run.legacy); show("sign-here", !!run.legacy);   /* a retailer still on 0.1.2 certifies here, as before */
    /* the closing step (the F229 walk: the list ended with no Done) */
    show("finish", !supervisor() && run.status !== "Certified" && !run.step);
    text($("finish-words"), left ? left + (left === 1 ? " required question still needs" : " required questions still need") +
      " an answer." : "Every required question is answered. Tap Done: your supervisor sees this checklist in iVendNext.");
    state.msg = null;
  }

  function drawRow(run, r) {
    var li = make("li", "tsk-q" + (r.result === "Finding" ? " is-finding" : r.result ? " is-done" : ""));
    var head = make("p", "tsk-q-text", r.question);
    if (r.required) { head.appendChild(document.createTextNode(" ")); head.appendChild(make("span", "tsk-req", "Required")); }
    li.appendChild(head);
    if (r.range) li.appendChild(make("p", "tsk-q-range", "In order: " + r.range));
    var closed = run.status === "Certified" || !!run.step;
    var act = make("div", "tsk-q-act");
    if (r.kind === "Yes or no") {
      ["Yes", "No"].forEach(function (v) {
        var b = make("button", "ivn-btn tsk-yn", v); b.type = "button"; b.disabled = closed;
        b.setAttribute("aria-pressed", r.answer === v ? "true" : "false");
        b.addEventListener("click", function () { send(run, r, v); });
        act.appendChild(b);
      });
    } else if (r.kind === "Number" || r.kind === "Text") {
      var input = make("input", "ivn-input tsk-in"); input.disabled = closed;
      /* a phone's number pad has no minus key: a range below zero (a freezer) gets the full keyboard */
      input.inputMode = r.kind === "Number" && !r.signed ? "decimal" : "text";
      var pending = unsentValue(run.name, r.name);
      input.value = pending != null ? pending : (r.answer || "");
      input.placeholder = r.kind === "Number" ? (r.unit || "Number") : "Answer";
      /* a figure only (the F229 walk: the temperature box took letters): digits, one sign, a decimal point or comma */
      if (r.kind === "Number") input.addEventListener("input", function () {
        var v = input.value.replace(/\u2212/g, "-").replace(/[^0-9.,-]/g, "").replace(/(?!^)-/g, "");
        if (v !== input.value) input.value = v;
      });
      var save = make("button", "ivn-btn ivn-btn-primary", "Save"); save.type = "button"; save.disabled = closed;
      var go = function () { send(run, r, input.value); };
      save.addEventListener("click", go);
      input.addEventListener("keydown", function (e) { if (e.key === "Enter") go(); });
      act.appendChild(input); act.appendChild(save);
      li.row = r.name; li.answer = r.answer; li.typed = input; input.was = input.value;
    }
    var cam = make("button", "ivn-btn" + (r.kind === "Photo" ? " ivn-btn-primary" : " ivn-btn-sm"),
      r.photo ? "Photo kept · take again" : r.kind === "Photo" ? "Take photo" : "Add photo");
    cam.type = "button"; cam.disabled = closed;
    cam.addEventListener("click", function () { takePhoto(run, r); });
    act.appendChild(cam);
    li.appendChild(act);
    /* people by their name, never their e-mail address; the finding's number only for the supervisor (the F229 walk) */
    var by = !r.answered_by ? "" : r.answered_by === state.user ? " Answered by you." :
      r.answered_by_name ? " Answered by " + r.answered_by_name + "." : "";
    var mine = r.sent_to === state.user;
    var who = r.sent_to_name || "the person who fixes it";
    var code = supervisor() && r.finding ? " (" + r.finding + ")" : "";
    /* 0.5.0: a finding that is closed says so, never that it is still on a to-do list */
    var over = !r.closed ? "" : r.closed + (r.closed_by === state.user && r.closed_by ? " by you" :
      r.closed_by_name ? " by " + r.closed_by_name : "") + ".";
    if (r.result === "Finding" && over) {
      li.appendChild(make("p", "tsk-q-res tsk-q-found", "Not in order" + code + ". " + over));
      if (by) li.appendChild(make("p", "tsk-q-by", by.trim()));
    } else if (r.result === "Finding") {
      /* what happens next, as the owner's to-do says it (tsk.py), the to-dos one tap away (KITAPPSOWED3) */
      li.appendChild(line("tsk-q-res tsk-q-found", mine ?
        ["Not in order" + code + ". It is on ", TODO_PLACE, ": fix it, then Actions, Resolve on it, or close the to-do."] :
        ["Not in order" + code + ". It is on the to-do list of " + (r.sent_to_name ? who + ", who fixes it" : who) +
         ". You need do nothing more."]));
      if (by) li.appendChild(make("p", "tsk-q-by", by.trim()));
    } else if (r.result) {
      /* "In order" judges a figure or a yes; a note or a photo is only kept */
      var kept = r.kind === "Text" ? "Saved." : r.kind === "Photo" ? "Photo kept." : "In order.";
      li.appendChild(make("p", "tsk-q-res", kept + by));
      /* a finding stays with its owner, even when the item is answered again in order */
      if (r.finding && over) li.appendChild(make("p", "tsk-q-res", "It was not in order" + code + ". " + over));
      else if (r.finding) li.appendChild(make("p", "tsk-q-res tsk-q-found", mine ?
        "Still open" + code + ": Actions, Resolve on it once it is fixed." : "Still being fixed" + code + " by " + who + "."));
    }
    if (isUnsent(run.name, r.name)) li.appendChild(make("p", "tsk-q-unsent", "Not sent yet"));
    if (unsentAll()[key(run.name, r.name, true)]) li.appendChild(make("p", "tsk-q-unsent", "Photo not sent yet"));
    if (state.msg && state.msg.row === r.name) {
      var m = make("p", "tsk-q-msg", state.msg.words); m.setAttribute("role", "status"); li.appendChild(m);
    }
    return li;
  }

  function send(run, r, value) {
    say(null);
    keepUnsent(run.name, r.name, value, true);   /* kept first, in case the send never returns; shown only if it fails */
    return post("answer", { run: run.name, row: r.name, answer: value }).then(function (a) { answered(run, r, a, value); });
  }

  /* the answer's outcome on its own question; a refused figure puts the kept answer back in the box */
  function answered(run, r, a, value) {
    if (a.state === "saved") { dropUnsent(run.name, r.name, value); note(""); drawRun(a.run); return; }
    if (a.state === "refused") { dropUnsent(run.name, r.name, value); say(r, a.why); drawRun(a.run || state.run); return; }
    unsentBar();
    if (a.state === "late") { trouble(a); return; }
    say(r, a.why || "Not sent: iVendNext did not answer. Tap Send again below."); if (state.run) drawRun(state.run);
  }

  /* ── photos: made at most 1,600 pixels wide, as a JPEG ── */
  function takePhoto(run, r) {
    var input = $("camera");
    input.value = "";
    input.onchange = function () {
      var f = input.files && input.files[0];
      if (!f) return;
      say(r, "Sending the photo…", true); drawRun(state.run);
      shrink(f).then(function (b64) {
        var u = stored(), k = key(run.name, r.name, true);
        /* written down first, in case the page is closed before the send returns; counted only once it failed */
        u[k] = { user: state.user, run: run.name, row: r.name, photo: run.template + ", " + r.question }; keep(u);
        photos[k] = b64;
        return sendPhoto(k, u[k]);
      }).catch(function () { say(r, "Take the photo again: it could not be read.", true); drawRun(state.run); });
    };
    /* a browser says nothing when no camera or file picker opens: say first what should open, on the question */
    say(r, "Take a photo, or pick one from your files.", true); drawRun(state.run);
    input.click();
  }

  /* 0.5.1: a photo sent, now or again. Its outcome never touches the item's answer that waits, nor what is typed in its box: only
     the photo's own place in the list of what is not sent. A newer photo of the item taken meanwhile keeps that place */
  function sendPhoto(k, e) {
    var image = photos[k];
    going[k] = image;
    return post("photo", { run: e.run, row: e.row, image: image }).then(function (a) {
      var here = showing(e.run), done = a.state === "saved" || a.state === "refused", words = "";
      if (going[k] === image) delete going[k];
      if (photos[k] === image && done) { var u = stored(); delete u[k]; keep(u); delete photos[k]; }
      unsentBar();
      if (a.state === "saved") note("");
      else if (a.state === "refused") words = a.why;
      else if (a.state === "late" || !here) trouble(a);
      else words = a.state === "not_set_up" ? a.why : "The photo was not sent. Tap Send again below when you have a connection.";
      if (words && !here) note(words);
      if (here) { say({ name: e.row }, words, true); drawRun(a.run || state.run); }
      return a.state === "refused" ? words : "";
    });
  }

  function showing(run) { return !!state.run && state.run.name === run && !$("run").hidden; }

  /* at most 1,280 pixels on its longer side, then smaller until it is under 880,000 characters as sent: the hosting
     takes at most 1 MB a call */
  function shrink(file) {
    return new Promise(function (ok, fail) {
      var img = new Image(), url = URL.createObjectURL(file);
      img.onload = function () {
        var side = 1280, quality = 0.75, out = "";
        for (var i = 0; i < 6; i++) {
          var w = img.naturalWidth, h = img.naturalHeight, k = Math.min(1, side / Math.max(w, h));
          var c = document.createElement("canvas"); c.width = Math.round(w * k); c.height = Math.round(h * k);
          c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
          out = c.toDataURL("image/jpeg", quality).split(",")[1];
          if (out.length < 880000) break;
          side = Math.round(side * 0.8); quality = Math.max(0.5, quality - 0.05);
        }
        URL.revokeObjectURL(url);
        ok(out);
      };
      img.onerror = function () { URL.revokeObjectURL(url); fail(); };
      img.src = url;
    });
  }

  /* ── answers and photos not sent yet: kept on this phone, under the person who gave them, until they are. A photo's picture
     is in this page's memory alone: once the page was closed, its line still says that it was not sent, and to take it again ── */
  function stored() { try { return JSON.parse(localStorage.getItem(KEY_UNSENT) || "{}"); } catch (e) { return {}; } }
  function unsentAll() {   /* this person's only: on a shared handheld the next person never sends them as theirs; not a photo on its way */
    var all = stored(), mine = {};
    Object.keys(all).forEach(function (k) { if (all[k].user === state.user && !going[k]) mine[k] = all[k]; });
    return mine;
  }
  function key(run, row, photo) { return state.user + "|" + run + "|" + row + (photo ? "|photo" : ""); }
  function keep(u) { localStorage.setItem(KEY_UNSENT, JSON.stringify(u)); }
  function keepUnsent(run, row, v, quiet) { var u = stored(); u[key(run, row)] = { user: state.user, run: run, row: row, answer: v }; keep(u); if (!quiet) unsentBar(); }
  /* the answer that was sent, never a newer one of the item that waits */
  function dropUnsent(run, row, v) { var u = stored(), k = key(run, row); if (u[k] && u[k].answer === v) delete u[k]; keep(u); unsentBar(); }
  function unsentValue(run, row) { var e = unsentAll()[key(run, row)]; return e ? e.answer : null; }
  function isUnsent(run, row) { return unsentValue(run, row) != null; }
  /* "2 answers and 1 photo are not sent yet.", or "" */
  function unsentWords() {
    var u = unsentAll(), all = Object.keys(u), n = all.length, p = all.filter(function (k) { return u[k].photo; }).length;
    var some = function (x, one) { return x ? x + " " + one + (x === 1 ? "" : "s") : ""; };
    return n ? [some(n - p, "answer"), some(p, "photo")].filter(Boolean).join(" and ") + (n === 1 ? " is" : " are") + " not sent yet." : "";
  }
  function unsentBar() { var words = unsentWords(); text($("unsent-words"), words); show("unsent", !!words); }
  /* one after the other, each as it stands when its turn comes: a colleague may answer meanwhile. What went wrong is said once, at
     the end, or the next one's success would wipe it */
  $("resend").addEventListener("click", function () {
    var said = [], lost = [];
    Object.keys(unsentAll()).reduce(function (p, k) {
      return p.then(function () {
        var e = unsentAll()[k];
        if (!e) return;                /* sent, or on its way, since the tap */
        if (e.photo) {
          if (photos[k]) return sendPhoto(k, e).then(function (why) { if (why) said.push(why); });
          lost.push(e.photo);          /* the page was closed since: there is no picture left to send, so it is asked for once */
          var all = stored(); delete all[k]; keep(all); unsentBar();
          return;
        }
        return post("answer", { run: e.run, row: e.row, answer: e.answer }).then(function (a) {
          if (a.state === "saved" || a.state === "refused") dropUnsent(e.run, e.row, e.answer);
          if (a.state === "saved" && showing(a.run.name)) drawRun(a.run);
          else if (a.state === "refused") said.push(a.why);
          else if (a.state !== "saved") trouble(a);
        });
      });
    }, Promise.resolve()).then(function () {
      if (lost.length) said.push("Take the photo again, this phone no longer has it: " + lost.join("; ") + ".");
      if (state.run && !$("run").hidden) drawRun(state.run);
      else if (!$("today").hidden && !unsentWords() && !said.length) openStore(state.store);      /* the list's own counts */
      if (said.length) note(said.join(" "));
    });
  });

  /* ── certification: the run's own Certify step in Desk (0.2.0); on a retailer still on 0.1.2, here, as before ── */
  $("certify").addEventListener("click", function () {
    var run = state.run;
    if (!run) return;
    $("certify").disabled = true;
    post("certify", { run: run.name, note: $("sign-note").value }).then(function (a) {
      $("certify").disabled = false;
      if (a.state === "saved") { note("Certified."); drawRun(a.run); return; }
      if (a.state === "refused") { note(a.why); if (a.run) drawRun(a.run); return; }
      trouble(a);
    });
  });

  /* Done: every required question answered, back to the store's checklists with a line that says so; else to the first
     required question still without an answer */
  $("done").addEventListener("click", function () {
    var run = state.run;
    if (!run) return;
    var i = -1;
    run.rows.some(function (r, k) { if (r.required && !r.result) { i = k; return true; } return false; });
    if (i >= 0) {
      say(run.rows[i], "This question still needs an answer.", true);
      drawRun(run);
      var li = $("rows").children[i];
      if (li && li.scrollIntoView) li.scrollIntoView({ block: "center" });
      return;
    }
    var unsent = unsentWords();
    if (unsent) { note(unsent + " Tap Send again."); return; }
    if (Object.keys(going).length) { note("A photo is still being sent. Tap Done again in a moment."); return; }
    var store = run.store || state.store;
    var done = run.template + " is done. Your answers are saved, and your supervisor can see them.";
    if (store) openStore(store, done); else { pickStore(); note(done, true); }
  });

  $("back").addEventListener("click", function () {
    if (state.store) openStore(state.store); else pickStore();
  });
  $("change-store").addEventListener("click", function () { localStorage.removeItem(KEY_STORE); state.store = null; pickStore(); });

  start();
})();
