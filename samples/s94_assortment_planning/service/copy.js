/* S94 — what the pages share. */
window.rngTyped = function (i) {      /* what is typed takes the place of what is there: 1500 over a 0 became 15000. The click that brings a person there would unmark it again */
  "use strict";
  i.addEventListener("focus", function () { i.select(); i.rngNew = true; }); i.addEventListener("mouseup", function (e) { if (i.rngNew) e.preventDefault(); i.rngNew = false; }); return i;
};
/* a table onto the clipboard as a spreadsheet wants it: a figure a cell, in figures alone. The pages stand in a frame, where only a copy of what is selected is sure to be allowed */
window.rngCopy = function (rows) {      /* rows: lists of cells; a blank cell is null */
  "use strict";
  var box = document.createElement("textarea"), ok = false;
  box.value = rows.map(function (r) { return r.map(function (c) { return c == null ? "" : typeof c === "number" ? Math.round(c * 100) / 100 : String(c).replace(/[\t\r\n]+/g, " "); }).join("\t"); }).join("\n");
  box.setAttribute("aria-hidden", "true"); box.style.position = "fixed"; box.style.opacity = "0"; document.body.appendChild(box); box.select();
  try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
  document.body.removeChild(box); ivnKit.toast(ok ? "Copied. Paste it into your spreadsheet: a figure a cell." : "Your browser did not allow it. Press it once more.", ok ? undefined : { kind: "error" }); return ok;
};
window.rngWait = function () { ivnKit.toast("Still being worked out. Press Copy again in a moment."); };      /* never a table of the figures before */
