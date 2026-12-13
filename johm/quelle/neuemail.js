// SPDX-License-Identifier: AGPL-3.0-or-later
// J144: Neue Mail aus dem Mailarbeitsplatz. Empfänger frei oder aus dem Spiegel, John formuliert aus Stichworten oder
// glättet den Text, Anhänge vom PC oder aus dem Praxisarchiv. Die MFA prüft und sendet. Der Entwurf lebt nur in dieser
// Seite (keine Ablage im Browser, nichts auf dem Server), bis er gesendet ist.
"use strict";

const NEU = { person: null, dateien: [], archiv: new Set(), aktion: "", dirty: false, busy: false, buch: [] };

function neuEl(tag, attrs, ...kinder) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v === true) n.setAttribute(k, "");
    else if (v !== false && v != null) n.setAttribute(k, v);
  }
  for (const k of kinder.flat()) if (k != null && k !== "") n.append(k);
  return n;
}

function neuStatus(text, fehler) {
  const s = el("nm-status");
  s.textContent = text || "";
  s.className = fehler ? "fehler" : "";
}

function neuLeeren() {
  NEU.person = null; NEU.dateien = []; NEU.archiv.clear(); NEU.dirty = false; NEU.aktion = crypto.randomUUID();
  for (const id of ["nm-an", "nm-betreff", "nm-stichworte", "nm-text", "nm-suche"]) el(id).value = "";
  el("nm-treffer").replaceChildren(); el("nm-person").replaceChildren(); el("nm-archiv").replaceChildren();
  el("nm-pc").value = ""; neuAnhaenge(); neuStatus("");
}

function neuOeffnen() {
  if (!el("compose").hidden) return;
  if (typeof canLeave === "function" && !canLeave()) return;
  if (typeof reset === "function") reset();
  for (const x of el("list").children) x.setAttribute("aria-current", "false");
  neuLeeren();
  el("compose").hidden = false;
  el("nm-suche").focus();
  api("compose-book", {}).then((d) => {
    NEU.buch = d.book || [];
    el("nm-buch").replaceChildren(...NEU.buch.map((b) => neuEl("button", { type: "button", class: "quiet", title: b.address,
      onclick: () => { const an = el("nm-an"); const l = an.value.split(/[,;\n]/).map((x) => x.trim()).filter(Boolean);
        if (!l.some((x) => x.toLowerCase() === b.address.toLowerCase())) an.value = [...l, b.address].join(", "); NEU.dirty = true; } }, b.name)));
  }).catch(() => { /* ohne feste Empfänger geht es auch */ });
}

function neuSchliessen(fragen) {
  if (el("compose").hidden) return true;
  if (fragen && NEU.dirty && !confirm("Neue Mail verwerfen?")) return false;
  el("compose").hidden = true; neuLeeren();
  return true;
}

// ---------------------------------------------------------------- Person aus dem Spiegel (J144 (2))

let neuSuchTimer = null;
function neuSuchen() {
  clearTimeout(neuSuchTimer);
  const text = el("nm-suche").value.trim();
  if (text.length < 2) { el("nm-treffer").replaceChildren(); return; }
  neuSuchTimer = setTimeout(async () => {
    try {
      const d = await api("compose-people", { text });
      if (el("nm-suche").value.trim() !== text) return;
      el("nm-treffer").replaceChildren(...(d.treffer || []).map((p) => neuEl("button", { type: "button", onclick: () => neuPerson(p.pid) },
        p.nachname + (p.vorname ? ", " + p.vorname : "") + (p.geb ? " *" + p.geb : ""))),
        d.mehr ? neuEl("span", { class: "hint" }, "Weitere Treffer – bitte genauer suchen.") : "");
      if (!(d.treffer || []).length) el("nm-treffer").replaceChildren(neuEl("span", { class: "hint" }, d.kurz ? "" : "Keine Person gefunden."));
    } catch (e) { el("nm-treffer").replaceChildren(neuEl("span", { class: "fehler" }, e.message)); }
  }, 300);
}

async function neuPerson(pid) {
  let p;
  try { p = await api("compose-person", { pid }); } catch (e) { neuStatus(e.message, true); return; }
  NEU.person = p; NEU.archiv.clear(); NEU.dirty = true;
  el("nm-treffer").replaceChildren(); el("nm-suche").value = ""; el("nm-archiv").replaceChildren();
  const an = el("nm-an");
  if (p.email) {
    const liste = an.value.split(/[,;\n]/).map((x) => x.trim()).filter(Boolean);
    if (!liste.some((x) => x.toLowerCase() === p.email.toLowerCase())) an.value = [...liste, p.email].join(", ");
  }
  el("nm-person").replaceChildren(
    neuEl("strong", {}, p.name), " ",
    p.email ? neuEl("span", { class: "hint" }, "· Adresse aus dem Spiegel eingesetzt") : neuEl("span", { class: "fehler" }, "· keine Mailadresse im Spiegel – bitte eintippen"),
    " ", neuEl("button", { type: "button", class: "quiet", onclick: neuArchivLaden }, "Dokumente aus dem Archiv …"),
    " ", neuEl("button", { type: "button", class: "quiet", onclick: () => { NEU.person = null; NEU.archiv.clear(); el("nm-person").replaceChildren(); el("nm-archiv").replaceChildren(); neuAnhaenge(); } }, "Person entfernen"));
  neuAnhaenge();
}

// ---------------------------------------------------------------- Anhänge (J144 (5))

async function neuArchivLaden() {
  if (!NEU.person) return;
  const box = el("nm-archiv");
  box.replaceChildren(neuEl("p", { class: "hint" }, "Dokumente werden geladen …"));
  let d;
  try { d = await api("compose-docs", { pid: NEU.person.pid }); } catch (e) { box.replaceChildren(neuEl("p", { class: "fehler" }, e.message)); return; }
  if (!d.dokumente.length) { box.replaceChildren(neuEl("p", { class: "hint" }, "Keine Dokumente im Praxisarchiv.")); return; }
  box.replaceChildren(
    neuEl("p", { class: "hint" }, "Dokumente aus dem Archiv gehen unverschlüsselt als Anhang und nur an die Adresse aus dem Spiegel. Sicherer ist der Versand über die Archiv-Seite (Link mit Code)."),
    neuEl("div", { class: "nm-doks" }, d.dokumente.flatMap((doc) => doc.dateien.map((f) => {
      const box2 = neuEl("input", { type: "checkbox", onchange: (ev) => { ev.target.checked ? NEU.archiv.add(f.kennung) : NEU.archiv.delete(f.kennung); NEU.dirty = true; neuAnhaenge(); } });
      box2.checked = NEU.archiv.has(f.kennung);
      return neuEl("label", {}, box2, " " + [doc.datum, doc.art, doc.beschreibung].filter(Boolean).join(" · ") + " (" + f.endung + ")");
    }))),
    d.gekuerzt ? neuEl("p", { class: "hint" }, "Liste gekürzt – ältere Dokumente über die Archiv-Seite.") : "");
}

function neuGroesse(n) { return n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB"; }

function neuAnhaenge() {
  const teile = NEU.dateien.map((f, i) => neuEl("span", { class: "nm-anhang" }, f.name + " (" + neuGroesse(f.groesse) + ") ",
    neuEl("button", { type: "button", class: "quiet", "aria-label": "Anhang entfernen", onclick: () => { NEU.dateien.splice(i, 1); neuAnhaenge(); } }, "×")));
  if (NEU.archiv.size) teile.push(neuEl("span", { class: "nm-anhang" }, NEU.archiv.size + " Datei(en) aus dem Archiv"));
  const summe = NEU.dateien.reduce((a, f) => a + f.groesse, 0);
  el("nm-anhaenge").replaceChildren(...teile, summe > 25 * 1048576 ? neuEl("span", { class: "fehler" }, " zusammen über 25 MB") : "");
}

function neuDateiLesen(datei) {
  return new Promise((ok, fehler) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result).split(",", 2)[1] || "");
    r.onerror = () => fehler(new Error("Datei nicht lesbar: " + datei.name));
    r.readAsDataURL(datei);
  });
}

async function neuPcDateien() {
  for (const f of el("nm-pc").files) {
    if (NEU.dateien.length >= 20) { neuStatus("Höchstens 20 Dateien vom PC.", true); break; }
    try { NEU.dateien.push({ name: f.name, typ: f.type, groesse: f.size, daten: await neuDateiLesen(f) }); }
    catch (e) { neuStatus(e.message, true); }
  }
  el("nm-pc").value = ""; NEU.dirty = true; neuAnhaenge();
}

// ---------------------------------------------------------------- John schreibt mit (J144 (3))

async function neuSchreiben(art) {
  if (NEU.busy) return;
  NEU.busy = true; neuStatus(art === "feinschliff" ? "John glättet den Text …" : "John formuliert …");
  try {
    if (art === "feinschliff") {
      const d = await api("compose-write", { art, text: el("nm-text").value });
      el("nm-text").value = d.text;
    } else {
      if (el("nm-text").value.trim() && !confirm("Den Text durch den Entwurf von John ersetzen?")) { neuStatus(""); return; }
      const d = await api("compose-write", { art: "entwurf", stichworte: el("nm-stichworte").value, name: NEU.person ? NEU.person.anrede : "" });
      el("nm-text").value = d.text;
      if (!el("nm-betreff").value.trim()) el("nm-betreff").value = d.betreff;
    }
    NEU.dirty = true;
    neuStatus("Bitte lesen und prüfen – John sendet nicht selbst.");
  } catch (e) { neuStatus(e.message, true); }
  finally { NEU.busy = false; }
}

// ---------------------------------------------------------------- Senden (J144 (4), (6))

async function neuSenden() {
  if (NEU.busy) return;
  const an = el("nm-an").value.split(/[,;\n]/).map((x) => x.trim()).filter(Boolean);
  if (!an.length) { neuStatus("Bitte einen Empfänger eingeben oder eine Person suchen.", true); return; }
  if (!el("nm-betreff").value.trim() || !el("nm-text").value.trim()) { neuStatus("Betreff und Text fehlen.", true); return; }
  const bekannt = new Set(NEU.buch.map((b) => b.address.toLowerCase()));
  if (NEU.person && NEU.person.email) bekannt.add(NEU.person.email.toLowerCase());
  const zeilen = an.map((a) => "• " + a + (bekannt.has(a.toLowerCase()) ? "" : "   ← bitte Schreibweise prüfen"));
  const anh = NEU.dateien.length + NEU.archiv.size;
  const archivSatz = NEU.archiv.size ? "\n\nAchtung: " + NEU.archiv.size + " Dokument(e) aus dem Praxisarchiv gehen unverschlüsselt als Anhang. Sicherer ist der Versand über die Archiv-Seite." : "";
  if (!confirm("Neue Mail senden an:\n\n" + zeilen.join("\n") + "\n\nBetreff: " + el("nm-betreff").value.trim() + (anh ? "\nAnhänge: " + anh : "") + archivSatz)) return;
  NEU.busy = true; el("nm-senden").disabled = true; neuStatus("Wird gesendet …");
  try {
    const d = await apiCode("compose-send", {
      aktion: NEU.aktion, an: an.join(", "), betreff: el("nm-betreff").value, text: el("nm-text").value,
      person: NEU.person ? NEU.person.pid : "", archiv: [...NEU.archiv],
      dateien: NEU.dateien.map((f) => ({ name: f.name, typ: f.typ, daten: f.daten })),
    });
    NEU.dirty = false;
    neuSchliessen(false);
    notice(d.notice || "Gesendet.");
  } catch (e) { neuStatus(e.message, true); }
  finally { NEU.busy = false; el("nm-senden").disabled = false; }
}

// ---------------------------------------------------------------- Einbinden

el("newmail").addEventListener("click", neuOeffnen);
el("nm-abbrechen").addEventListener("click", () => neuSchliessen(true));
el("nm-senden").addEventListener("click", neuSenden);
el("nm-entwurf").addEventListener("click", () => neuSchreiben("entwurf"));
el("nm-feinschliff").addEventListener("click", () => neuSchreiben("feinschliff"));
el("nm-suche").addEventListener("input", neuSuchen);
el("nm-pc").addEventListener("change", neuPcDateien);
for (const id of ["nm-an", "nm-betreff", "nm-stichworte", "nm-text"]) el(id).addEventListener("input", () => { NEU.dirty = true; });
// Eine Mail in der Liste öffnen schließt die neue Mail (mit Rückfrage, wenn schon etwas geschrieben ist).
el("list").addEventListener("click", (ev) => {
  if (!ev.target.closest("button[data-id]") || el("compose").hidden) return;
  if (!neuSchliessen(true)) { ev.stopImmediatePropagation(); ev.preventDefault(); }
}, true);
window.addEventListener("beforeunload", (ev) => { if (!el("compose").hidden && NEU.dirty) ev.preventDefault(); });
