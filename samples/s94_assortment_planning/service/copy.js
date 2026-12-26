/* S94 — a table onto the clipboard as a spreadsheet wants it: a figure a cell, in figures alone. The pages stand in a frame, where only a copy of what is selected is sure to be allowed. */
window.rngCopy = function (rows) {      /* rows: lists of cells; a blank cell is null */
  "use strict";
  var box = document.createElement("textarea"), ok = false;
  box.value = rows.map(function (r) { return r.map(function (c) { return c == null ? "" : typeof c === "number" ? Math.round(c * 100) / 100 : String(c).replace(/[\t\r\n]+/g, " "); }).join("\t"); }).join("\n");
  box.setAttribute("aria-hidden", "true"); box.style.position = "fixed"; box.style.opacity = "0"; document.body.appendChild(box); box.select();
  try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
  document.body.removeChild(box); ivnKit.toast(ok ? "Copied. Paste it into your spreadsheet: a figure a cell." : "Your browser did not allow it. Select the rows and copy them.", ok ? undefined : { kind: "error" }); return ok;
};
