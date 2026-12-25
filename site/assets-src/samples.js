/* site/assets-src/samples.js — the Samples page's filters: words, job, industry and way in.
 *
 * A card shows when it matches all four; a sample for every industry shows under each industry. A group with no card left
 * hides, with its line in On this page, and a group's count follows the filter. With an industry chosen, the samples that
 * name it come first in each group, before the ones for every industry. The choice is kept in the page's address
 * (?q=&job=&industry=&way=), so a link opens the same list, on a phone at the filter; Back undoes the last choice, or the words
 * typed in one go. The count beside each choice is what it would show with the other choices as they are. What follows the
 * samples on the page (the reference apps) shows only while nothing is chosen. A sample with a planning tool has a second card under Planning; it is counted once. The cards
 * carry what is matched in data- attributes (site/gallery.py). Nothing is sent or stored. Without script the form stays
 * hidden and every sample shows. site/test_finder.mjs runs this file in node.
 */
(function (root) {
  "use strict";
  var EVERY = "every industry";
  var KEYS = [["job", "sf-job", "job"], ["industry", "sf-ind", "industry"], ["door", "sf-door", "way"]];   // filter key, its select, its name in the address

  function matches(card, f) {                 // card {text, door, job, industries}, filter {words, job, industry, door}
    var words = (f.words || "").trim().toLowerCase().split(/\s+/).filter(Boolean);
    return (!f.industry || card.industries.indexOf(f.industry) >= 0 || card.industries.indexOf(EVERY) >= 0) &&
      (!f.job || card.job === f.job) &&
      (!f.door || card.door === f.door) &&
      words.every(function (w) { return card.text.indexOf(w) >= 0; });
  }

  function count(cards, f) {                  // the samples a filter shows: a sample with two cards is one
    var seen = {}, n = 0;
    cards.forEach(function (c) { if (matches(c, f) && !seen[c.sn]) { seen[c.sn] = 1; n++; } });
    return n;
  }

  function query(f) {                         // the address's part for a filter, "" for none
    var parts = [];
    if ((f.words || "").trim()) parts.push("q=" + encodeURIComponent(f.words.trim()));
    KEYS.forEach(function (k) { if (f[k[0]]) parts.push(k[2] + "=" + encodeURIComponent(f[k[0]])); });
    return parts.length ? "?" + parts.join("&") : "";
  }

  function wire(doc, loc, hist) {
    var form = doc.getElementById("sample-filters");
    if (!form) return;
    form.hidden = false;
    var q = doc.getElementById("sf-q"), out = doc.getElementById("sf-count"), none = doc.getElementById("sf-none");
    var picks = KEYS.map(function (k) {
      var el = doc.getElementById(k[1]);
      return { key: k[0], name: k[2], el: el, options: [].slice.call(el.options || []).map(function (o) { return { o: o, label: o.textContent }; }) };
    });
    var nodes = [].slice.call(doc.querySelectorAll(".card.sample"));
    var cards = nodes.map(function (c) {
      return { sn: c.getAttribute("data-sn"), job: c.getAttribute("data-job"), text: c.getAttribute("data-text"),
               door: c.getAttribute("data-door"), industries: c.getAttribute("data-ind").split("|") };
    });
    function tocLine(id) {
      var a = id && doc.querySelector ? doc.querySelector('.toc a[href="#' + id + '"]') : null;
      return a && a.parentNode;
    }
    var groups = [].slice.call(doc.querySelectorAll(".sgroup")).map(function (g) {
      return { g: g, line: tocLine(g.getAttribute("data-group")) };
    });
    var rest = [];                            // what follows the samples, with its lines in On this page
    for (var el = doc.getElementById("reference-apps"); el; el = el.nextElementSibling) rest.push(el, tocLine(el.id));
    rest = rest.filter(Boolean);
    function read() {                         // the choice the address carries: a link's, or the one Back returns to
      var given = {};
      ((loc && loc.search) || "").replace(/^\?/, "").split("&").forEach(function (p) {
        var i = p.indexOf("=");
        if (i > 0) try { given[p.slice(0, i)] = decodeURIComponent(p.slice(i + 1).replace(/\+/g, " ")); } catch (e) { /* a bad escape: no choice */ }
      });
      q.value = given.q || "";
      picks.forEach(function (p) {
        p.el.value = p.options.some(function (x) { return x.o.value === given[p.name]; }) ? given[p.name] : "";
      });
      kept = query(chosen());
    }
    var kept = "";                            // the choice the address holds now
    function chosen() {
      var f = { words: q.value };
      picks.forEach(function (p) { f[p.key] = p.el.value; });
      return f;
    }
    function keep(f, words) {                 // a choice is a step in the browser's history; words typed in one go are one step
      if (query(f) === kept) return;
      kept = query(f);
      var to = loc.pathname + kept + (loc.hash || "");
      if (words && hist.state && hist.state.typing) hist.replaceState(hist.state, "", to);
      else hist.pushState({ typing: words }, "", to);
    }
    function run(e) {
      var f = chosen(), n = count(cards, f);
      if (e && query(f) === kept) return;     // leaving the words box says change too: a click on a card must not move the page
      nodes.forEach(function (c, i) {
        c.hidden = !matches(cards[i], f);
        if (c.classList) c.classList.toggle("own", !!f.industry && cards[i].industries.indexOf(f.industry) >= 0);   // site.css puts these first
      });
      groups.forEach(function (x) {
        var shown = x.g.querySelectorAll(".card.sample:not([hidden])").length, c = x.g.querySelector(".gcount");
        x.g.hidden = !shown;
        if (x.line) x.line.hidden = !shown;
        if (c) c.textContent = shown;
      });
      picks.forEach(function (p) {            // beside each choice, what it would show with the others as they are
        p.options.forEach(function (x) {
          var g = chosen();
          g[p.key] = x.o.value;
          x.o.textContent = x.label + " (" + count(cards, g) + ")";
        });
      });
      out.textContent = n + (n === 1 ? " sample" : " samples");
      none.hidden = n > 0;
      rest.forEach(function (x) { x.hidden = !!query(f); });
      if (!e || !hist || !loc) return;
      keep(f, e.target === q);
      if (!root.scrollBy) return;             // a reader further down is brought to the first result, under the filter
      var first = groups.filter(function (x) { return !x.g.hidden; }).map(function (x) { return x.g; })[0] || none;
      var above = first.getBoundingClientRect().top - form.offsetHeight - 16;   // its height, not its place: a list grown shorter than the scroll drags the filter off
      if (above < 0) root.scrollBy(0, above);
    }
    function back() { read(); run(); }
    form.addEventListener("input", run);
    form.addEventListener("change", run);
    form.addEventListener("submit", function (e) { e.preventDefault(); });
    if (root.addEventListener) {
      root.addEventListener("popstate", back);
      root.addEventListener("pageshow", back);                                                  // the address decides, not what the browser put back in the form
    }
    back();
    var phone = root.matchMedia && root.matchMedia("(max-width: 700px)").matches;
    var came = root.performance && root.performance.getEntriesByType && root.performance.getEntriesByType("navigation")[0];
    if (kept && phone && !loc.hash && came && came.type === "navigate") root.scrollBy(0, form.getBoundingClientRect().top);   // a link opens on its list
    return run;
  }

  if (typeof module === "object" && module.exports) {
    module.exports = { matches: matches, count: count, query: query, wire: wire };
  } else if (root.document) {
    wire(root.document, root.location, root.history);
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
