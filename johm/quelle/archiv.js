// SPDX-License-Identifier: AGPL-3.0-or-later
// J127: Archiv-Seite. Ein Suchfeld mit Treffern direkt darunter (18, 19), Dokumente wie paperless (11),
// Auswahl nur im Browser (13, 14). Nichts wird im Browser dauerhaft gespeichert.
// (22)–(27): Sitzung je offener Seite; Lebenszeichen alle 30 s, Abmeldung beim Verlassen – dann verwirft johm alles.
"use strict";
const API = "api/";
const $ = (id) => document.getElementById(id);
const FARBEN = ["#1b6156", "#2f5d8a", "#7a4a12", "#6b3f7a", "#3f6b2a", "#8a3b3b", "#2a6b6b", "#5a5a1f"];
const S = { treffer: [], mark: -1, nr: 0, ladeNr: 0, eins: false, enterWartet: false, person: null, docs: [], gesamt: 0, arten: [],
            artwahl: new Set(), sel: new Map(), liste: false, eingerichtet: true,
            sid: "", vt: {}, vtNr: 0, holen: null, seite: 0, archivFehler: new Set(), gross: null };
const JE_SEITE = 100;   // J127 (29)

function el(tag, attrs, ...kinder) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kinder.flat()) if (k !== null && k !== undefined && k !== "") e.append(k);
  return e;
}

async function rufen(pfad, koerper, nochmal) {
  const opt = { credentials: "same-origin", headers: {} };
  if (koerper !== undefined && S.sid) koerper = { ...koerper, sitzung: S.sid };
  if (koerper !== undefined) { opt.method = "POST"; opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(koerper); }
  const r = await fetch(API + pfad, opt);
  let d = null;
  try { d = await r.json(); } catch (_) { d = null; }
  if (r.status === 410 && d && d.code === "SITZUNG_ABGELAUFEN" && !nochmal) {
    // Die Sitzung ist weg (Frist, Mitternacht, Neustart): neue Sitzung, Auftrag einmal wiederholen.
    await sitzungAnlegen();
    return rufen(pfad, koerper, true);
  }
  if (!r.ok) throw new Error((d && d.fehler) || ("Fehler " + r.status));
  return d;
}

// ------------------------------------------------------------ Sitzung (J127 (22), (25))

async function sitzungAnlegen() {
  S.sid = "";
  const r = await fetch(API + "sitzung", { method: "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json" }, body: "{}" });
  const d = await r.json();
  if (!r.ok) throw new Error(d.fehler || "Sitzung nicht möglich");
  S.sid = d.sitzung;
}

function mitSitzung(url) { return url + (url.includes("?") ? "&" : "?") + "s=" + encodeURIComponent(S.sid); }

async function lebenszeichen() {
  if (!S.sid) return;
  try { await rufen("leben", {}); } catch (_) { /* nächster Versuch in 30 s */ }
}

function abmelden() {
  if (!S.sid) return;
  const body = JSON.stringify({ sitzung: S.sid });
  S.sid = "";
  try { fetch(API + "ende", { method: "POST", credentials: "same-origin", keepalive: true,
    headers: { "Content-Type": "application/json" }, body }); } catch (_) { /* die Frist von 2 Minuten greift */ }
}

// ------------------------------------------------------------ Person suchen (J127 (15)-(19), (21))

let warte = null;
function eingabe() {
  clearTimeout(warte);
  S.mark = -1;
  const t = $("q").value;
  if (t.replace(/[\s,;]/g, "").length < 2) { S.treffer = []; zeigeTreffer({ kurz: true }); return; }
  warte = setTimeout(suchen, 220);
}

async function suchen() {
  const nr = ++S.nr;
  let d;
  try { d = await rufen("personen", { text: $("q").value }); }
  catch (e) { if (nr === S.nr) { S.treffer = []; zeigeTreffer({ fehler: e.message }); } return; }
  if (nr !== S.nr) return;
  S.treffer = d.treffer || [];
  zeigeTreffer(d);
  if (S.enterWartet) { S.enterWartet = false; if (S.treffer.length === 1 && !d.mehr) waehlen(S.treffer[0]); }
}

function zeile2(p) {
  const teile = [];
  if (p.versicherung) teile.push(p.versicherung);
  teile.push(p.besuch ? "zuletzt " + p.besuch : "noch kein Besuch erfasst");
  if (p.schein) teile.push(p.schein);
  return teile.join(" · ");
}

function zeigeTreffer(d) {
  const box = $("treffer"), liste = $("liste"), ampel = $("ampel");
  box.replaceChildren();
  ampel.className = "ampel";
  $("zahltext").textContent = "";
  S.eins = false;
  if (d.kurz) { liste.hidden = true; $("q").setAttribute("aria-expanded", "false"); return; }
  liste.hidden = false; $("q").setAttribute("aria-expanded", "true");
  if (d.fehler) { $("hinweis").textContent = d.fehler; ampel.classList.add("rot"); return; }
  const n = S.treffer.length;
  const eins = n === 1 && !d.mehr;
  S.eins = eins;
  ampel.classList.add(eins ? "gruen" : (n ? "gelb" : "rot"));
  $("zahltext").textContent = n === 0 ? "kein Treffer" : (d.mehr ? "über 50 Treffer" : (eins ? "1 Treffer" : d.anzahl + " Treffer"));
  S.treffer.forEach((p, i) => {
    const b = el("button", { type: "button", role: "option", class: "zeile" + (S.person && S.person.pid === p.pid ? " gewaehlt" : ""),
                             "aria-selected": String(i === S.mark || (eins && S.mark < 0)), onclick: () => waehlen(p) },
      el("span", {}, el("strong", {}, p.nachname), ", " + p.vorname),
      el("span", {}, p.geb ? "*" + p.geb : ""),
      el("span", { class: "dezent" }, "patid_ext " + p.pid),
      el("span", { class: "dezent" }, zeile2(p)));
    box.append(b);
  });
  let h;
  if (n === 0) h = "Kein Treffer im Spiegel – Schreibweise prüfen; „kein Treffer“ heißt nicht „unbekannt“ (Tagesstand).";
  else if (eins) h = "Genau ein Treffer – Enter wählt ihn.";
  else h = "↑ ↓ zum Markieren, Enter wählt · weiter tippen grenzt ein · Esc schließt" + (d.anzahl > n || d.mehr ? " · erste " + n + " von " + (d.mehr ? "über 50" : d.anzahl) : "");
  if (d.stand) h += " · Stand der Kartei " + d.stand;
  $("hinweis").textContent = h;
}

function taste(e) {
  const n = S.treffer.length;
  if (e.key === "ArrowDown" && n) { e.preventDefault(); S.mark = Math.min(S.mark + 1, n - 1); markieren(); }
  else if (e.key === "ArrowUp" && n) { e.preventDefault(); S.mark = Math.max(S.mark - 1, 0); markieren(); }
  else if (e.key === "Escape") { $("liste").hidden = true; $("q").setAttribute("aria-expanded", "false"); }
  else if (e.key === "Enter") {
    e.preventDefault();
    if (S.mark >= 0 && S.treffer[S.mark]) { waehlen(S.treffer[S.mark]); return; }
    if (warte) { clearTimeout(warte); warte = null; S.enterWartet = true; suchen(); return; }  // erst suchen, dann wählen
    if (S.eins) waehlen(S.treffer[0]);
  }
}

function markieren() {
  [...$("treffer").children].forEach((b, i) => b.setAttribute("aria-selected", String(i === S.mark)));
  const b = $("treffer").children[S.mark];
  if (b) b.scrollIntoView({ block: "nearest" });
}

function waehlen(p) {
  const neu = !S.person || S.person.pid !== p.pid;
  S.person = p;
  $("liste").hidden = true; $("q").setAttribute("aria-expanded", "false");
  const g = $("gewaehlt");
  g.replaceChildren("Gewählt: ", el("strong", {}, p.nachname + ", " + p.vorname + (p.geb ? " *" + p.geb : "")),
    " ", el("span", { class: "dezent" }, "patid_ext " + p.pid + " · " + zeile2(p) + (p.arzt ? " · " + p.arzt : "")));
  if (neu) { S.sel.clear(); zeigeAuswahl(); }   // J127 (14)
  laden();
}

function leeren() { $("q").value = ""; S.treffer = []; S.mark = -1; zeigeTreffer({ kurz: true }); $("q").focus(); }

// ------------------------------------------------------------ Dokumente (J127 (11)-(13))

async function arten() {
  try {
    const d = await rufen("arten");
    S.eingerichtet = d.eingerichtet;
    S.arten = d.arten || [];
  } catch (e) { S.arten = []; status("Arten nicht lesbar: " + e.message); }
  const box = $("fart-liste");
  box.replaceChildren();
  for (const a of S.arten) {
    const cb = el("input", { type: "checkbox", value: a.code, onchange: (ev) => {
      if (ev.target.checked) S.artwahl.add(a.code); else S.artwahl.delete(a.code);
      artSumme(); if (S.person) laden(); } });
    box.append(el("label", {}, cb, a.text || ("Art " + a.code)));
  }
}

function artSumme() {
  const namen = S.arten.filter((a) => S.artwahl.has(a.code)).map((a) => a.text);
  $("fart-sum").textContent = "Art: " + (namen.length ? namen.join(", ") : "alle");
}

function status(t) { $("status").textContent = t || ""; }

async function laden() {
  $("bereich").hidden = false;
  const p = S.person;
  $("vonwem").textContent = "von " + p.nachname + ", " + p.vorname;
  if (!S.eingerichtet) { S.docs = []; zeigeDocs(); status("Archiv nicht eingerichtet."); return; }
  status("Dokumente werden geladen …");
  const nr = ++S.ladeNr;
  let d;
  try { d = await rufen("dokumente", { patient: p.pid, arten: [...S.artwahl], von: $("fvon").value, bis: $("fbis").value }); }
  catch (e) { if (nr === S.ladeNr) { S.docs = []; zeigeDocs(); status(e.message); } return; }
  if (nr !== S.ladeNr) return;
  S.docs = (d.dokumente || []).map((x) => ({ ...x, schluessel: schluessel(x) }));
  S.seite = 0;
  S.gesamt = d.gesamt || 0;
  status(d.unbekannt ? "Diese Person ist im Praxisarchiv nicht abgelegt." : "");
  const k = $("kuerzung");
  k.hidden = !d.gekuerzt;
  k.textContent = d.gekuerzt ? "Geladen sind die neuesten " + S.docs.length + " von " + S.gesamt + " – mit Art oder Zeitraum eingrenzen." : "";
  const typen = [...new Set(S.docs.flatMap((x) => x.dateien.map((f) => f.endung)))].sort();
  const sel = $("ftyp"), alt = sel.value;
  sel.replaceChildren(el("option", { value: "" }, "alle"), ...typen.map((t) => el("option", { value: t }, t)));
  sel.value = typen.includes(alt) ? alt : "";
  zeigeDocs();
  volltextFragen();
}

let vtWarte = null, vtTakt = null;
function volltextSpaeter() { clearTimeout(vtWarte); S.seite = 0; zeigeDocs(); vtWarte = setTimeout(volltextFragen, 250); }

async function volltextFragen() {
  if (!S.person) return;
  clearTimeout(vtTakt);
  const nr = ++S.vtNr, p = S.person;
  let d;
  try { d = await rufen("volltext", { patient: p.pid, text: $("ftext").value }); } catch (_) { return; }
  if (nr !== S.vtNr || S.person !== p) return;
  S.vt = d.treffer || {};
  S.archivFehler = new Set(d.archiv_fehler || []);
  const h = d.holen || {};
  const teile = [];
  if (h.gesamt) teile.push(h.geholt >= h.gesamt ? "Dateien geladen (" + h.geholt + "/" + h.gesamt + ")" : "Dateien werden geladen: " + h.geholt + "/" + h.gesamt);
  if (h.bilder) teile.push(h.bilder_fertig >= h.bilder ? "Vorschauen fertig" : "Vorschauen " + h.bilder_fertig + "/" + h.bilder);
  if (h.seiten) teile.push(h.erkannt >= h.seiten && h.fertig ? "Text erkannt (" + h.seiten + " Seiten)" : "Text wird erkannt: " + h.erkannt + "/" + h.seiten + " Seiten");
  $("vorab").textContent = teile.join(" · ");
  zeigeDocs();
  if (h.gesamt && !h.fertig) vtTakt = setTimeout(volltextFragen, 2000);
}

function schluessel(d) {
  return [d.datum, d.art_code, d.beschreibung, d.freitext, d.seiten, d.dateien.map((f) => f.endung).join("+")].join("|");
}

function farbe(code) {
  let h = 0;
  for (const c of String(code)) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return FARBEN[h % FARBEN.length];
}

function sichtbar() {
  const t = $("ftext").value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const typ = $("ftyp").value;
  let liste = S.docs.filter((d) => {
    const text = (d.beschreibung + " " + d.freitext + " " + d.art).toLowerCase();
    // J127 (24): ein Wort passt, wenn es in Beschreibung, Freitext, Art oder im Volltext einer Datei steht.
    const passt = (w) => text.includes(w) || d.dateien.some((f) => (S.vt[w] || []).includes(f.kennung));
    return t.every(passt) && (!typ || d.dateien.some((f) => f.endung === typ));
  });
  const s = $("sort").value;
  liste = liste.slice().sort((a, b) => s === "alt" ? a.datum.localeCompare(b.datum)
    : s === "art" ? (a.art.localeCompare(b.art, "de") || b.datum.localeCompare(a.datum)) : b.datum.localeCompare(a.datum));
  return liste;
}

let beobachter = null;
function zeigeDocs() {
  const box = $("docs");
  box.replaceChildren();
  box.classList.toggle("liste-an", S.liste);
  if (beobachter) beobachter.disconnect();
  beobachter = "IntersectionObserver" in window ? new IntersectionObserver((es) => {
    for (const e of es) if (e.isIntersecting) { const img = e.target; img.src = img.dataset.src; beobachter.unobserve(img); }
  }, { rootMargin: "300px" }) : null;
  const liste = sichtbar();
  const seiten = Math.max(1, Math.ceil(liste.length / JE_SEITE));
  S.seite = Math.min(S.seite, seiten - 1);
  const von = S.seite * JE_SEITE, teil = liste.slice(von, von + JE_SEITE);
  $("anzahl").textContent = liste.length + (liste.length === 1 ? " Dokument" : " Dokumente") + (liste.length !== S.docs.length ? " (von " + S.docs.length + ")" : "");
  for (const d of teil) box.append(kachel(d));
  blaettern(liste.length, von, teil.length, seiten);
}

function blaettern(n, von, anzahl, seiten) {
  for (const id of ["blaettern-oben", "blaettern-unten"]) {
    const b = $(id);
    b.replaceChildren();
    b.hidden = seiten <= 1;
    if (seiten <= 1) continue;
    b.append(
      el("button", { type: "button", class: "umriss", disabled: S.seite === 0, onclick: () => { S.seite--; zeigeDocs(); } }, "‹ Zurück"),
      el("span", {}, (von + 1) + "–" + (von + anzahl) + " von " + n + " · Seite " + (S.seite + 1) + "/" + seiten),
      el("button", { type: "button", class: "umriss", disabled: S.seite >= seiten - 1, onclick: () => { S.seite++; zeigeDocs(); } }, "Weiter ›"));
  }
}

function aktuelleSeite() { const l = sichtbar(); return l.slice(S.seite * JE_SEITE, S.seite * JE_SEITE + JE_SEITE); }

function kachel(d) {
  const erste = d.dateien[0];
  const sel = S.sel.has(d.schluessel);
  let bild;
  if (erste && S.archivFehler.has(erste.kennung)) {
    bild = el("span", { class: "ohne" }, "Im Praxisarchiv nicht lesbar");   // J127 (37)
  } else if (erste) {
    bild = el("img", { alt: "", loading: "lazy", "data-src": mitSitzung(API + "vorschau/" + erste.kennung) });
    const buero = ["DOCX", "DOC", "XLSX", "XLS", "RTF"].includes(erste.endung);
    bild.addEventListener("error", () => bild.replaceWith(el("span", { class: "ohne" },
      erste.endung + (buero ? " – „Herunterladen“ öffnet die Datei" : " – keine Vorschau"))));
    if (beobachter) beobachter.observe(bild); else bild.src = bild.dataset.src;
  } else bild = el("span", { class: "ohne" }, "keine Datei");
  const etikett = el("span", { class: "etikett" }, d.art);
  etikett.style.background = farbe(d.art_code);
  const haken = el("input", { type: "checkbox", "aria-label": "Zum Versand auswählen", onchange: () => umschalten(d) });
  haken.checked = sel;
  const seiten = d.seiten ? d.seiten + (d.seiten === 1 ? " Seite" : " Seiten") : "";
  const typen = [...new Set(d.dateien.map((f) => f.endung))].join(", ");
  const akt = el("div", { class: "aktionen" },
    el("button", { type: "button", title: d.dateien.length > 1 ? "Alle Dateien als eine PDF ansehen" : "Im Browser ansehen",
                   disabled: !erste, onclick: () => ansehen(d) }, "Ansehen"),
    el("button", { type: "button", title: "Größere Vorschau, blätterbar", disabled: !erste, onclick: () => gross(d) }, "Vorschau"),
    el("button", { type: "button", title: d.dateien.length > 1 ? "Alle Originaldateien als ZIP" : "Herunterladen (unverändert)",
                   disabled: !erste, onclick: () => herunterladen(d) }, "Herunterladen"));
  return el("article", { class: "doc" + (sel ? " sel" : "") },
    el("div", { class: "bild" }, bild, el("label", { class: "haken" }, haken), etikett),
    el("div", { class: "inhalt" },
      el("h3", {}, d.beschreibung || "(ohne Beschreibung)"),
      d.freitext ? el("span", { class: "frei" }, d.freitext) : null,
      el("div", { class: "meta" }, el("span", {}, typen), el("span", {}, "Ablage " + d.datum_text), seiten ? el("span", {}, seiten) : null),
      akt));
}

// J127 (36): ein Dokument aus mehreren Dateien – Ansehen als eine PDF, Herunterladen als ZIP der Originale.
function dateiUrl(d, zusatz) {
  const [erste, ...weitere] = d.dateien.map((f) => f.kennung);
  return mitSitzung(API + "datei/" + erste + "?" + zusatz + (weitere.length ? "&alle=" + weitere.join(",") : ""));
}
function ansehen(d) { window.open(dateiUrl(d, "anzeige=1"), "_blank", "noopener"); }
function herunterladen(d) {
  const a = el("a", { href: dateiUrl(d, "laden=1"), download: "" });
  document.body.append(a); a.click(); a.remove();
}
function gross(d) {
  // J127 (31), (36): blätterbar über alle Seiten aller Dateien des Dokuments.
  const seiten = [];
  for (const f of d.dateien) for (let p = 1; p <= Math.max(1, f.seiten || 1); p++) seiten.push({ k: f.kennung, p });
  S.gross = { seiten, i: 0 };
  if (!$("gross").open) $("gross").showModal();
  grossZeigen();
}

function grossZeigen() {
  const g = S.gross, bild = $("grossbild"), hinweis = $("grosshinweis");
  if (!g) return;
  const { k, p } = g.seiten[g.i];
  bild.hidden = true;
  bild.removeAttribute("src");
  hinweis.textContent = S.archivFehler.has(k) ? "Im Praxisarchiv nicht lesbar." : "Vorschau wird erstellt …";
  $("gross-seite").textContent = g.seiten.length > 1 ? "Seite " + (g.i + 1) + " von " + g.seiten.length : "";
  $("gross-zurueck").disabled = g.i === 0;
  $("gross-weiter").disabled = g.i >= g.seiten.length - 1;
  $("gross-blaettern").hidden = g.seiten.length <= 1;
  if (S.archivFehler.has(k)) return;
  bild.onload = () => { bild.hidden = false; hinweis.textContent = ""; };
  bild.onerror = () => { hinweis.textContent = "Keine Vorschau – „Herunterladen“ liefert das Original."; };
  bild.src = mitSitzung(API + "vorschau/" + k + "?gross=1" + (p > 1 ? "&seite=" + p : ""));
}

function grossBlaettern(schritt) {
  const g = S.gross;
  if (!g) return;
  const i = Math.min(Math.max(g.i + schritt, 0), g.seiten.length - 1);
  if (i !== g.i) { g.i = i; grossZeigen(); }
}

// ------------------------------------------------------------ Auswahl zum Versand (J127 (13), (14))

function umschalten(d) {
  if (S.sel.has(d.schluessel)) S.sel.delete(d.schluessel); else S.sel.set(d.schluessel, d);
  zeigeAuswahl(); zeigeDocs();
}

function zeigeAuswahl() {
  $("selzahl").textContent = S.sel.size;
  const box = $("auswahl");
  box.replaceChildren();
  if (!S.sel.size) { box.append(el("small", {}, "Noch nichts ausgewählt – Haken an den Kacheln setzen.")); return; }
  for (const d of S.sel.values()) {
    box.append(el("span", { class: "chip" }, d.datum_text + " · " + d.art + " · " + (d.beschreibung || "ohne Beschreibung") + " · " + d.dateien.length + " Datei" + (d.dateien.length > 1 ? "en" : ""),
      el("button", { type: "button", "aria-label": "Aus der Auswahl entfernen", onclick: () => umschalten(d) }, "×")));
  }
}

function alleWaehlen(liste) { for (const d of liste) S.sel.set(d.schluessel, d); zeigeAuswahl(); zeigeDocs(); }

// ------------------------------------------------------------ Start

document.addEventListener("DOMContentLoaded", () => {
  $("q").addEventListener("input", eingabe);
  $("q").addEventListener("keydown", taste);
  $("q").addEventListener("focus", () => { if (S.treffer.length || $("zahltext").textContent) { $("liste").hidden = false; } });
  document.addEventListener("click", (e) => { if (!e.target.closest(".suche")) $("liste").hidden = true; });
  $("leeren").addEventListener("click", leeren);
  $("ftext").addEventListener("input", volltextSpaeter);
  for (const id of ["ftyp", "sort"]) $(id).addEventListener("input", () => { S.seite = 0; zeigeDocs(); });
  for (const id of ["fvon", "fbis"]) $(id).addEventListener("change", () => S.person && laden());
  $("freset").addEventListener("click", () => {
    $("ftext").value = ""; $("ftyp").value = ""; $("fvon").value = ""; $("fbis").value = "";
    S.artwahl.clear(); document.querySelectorAll("#fart-liste input").forEach((c) => { c.checked = false; }); artSumme();
    if (S.person) laden();
  });
  $("selseite").addEventListener("click", () => alleWaehlen(aktuelleSeite()));
  $("selalle").addEventListener("click", () => alleWaehlen(S.docs));
  $("selkeine").addEventListener("click", () => { S.sel.clear(); zeigeAuswahl(); zeigeDocs(); });
  $("ansicht").addEventListener("click", () => {
    S.liste = !S.liste;
    $("ansicht").textContent = S.liste ? "▦ Kacheln" : "☰ Liste";
    $("ansicht").setAttribute("aria-pressed", String(S.liste));
    zeigeDocs();
  });
  zeigeAuswahl();
  sitzungAnlegen().then(arten).catch((e) => status(e.message));
  setInterval(lebenszeichen, 30000);
  window.addEventListener("pagehide", abmelden);
  $("gross-zurueck").addEventListener("click", () => grossBlaettern(-1));
  $("gross-weiter").addEventListener("click", () => grossBlaettern(1));
  $("gross").addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") { e.preventDefault(); grossBlaettern(-1); }
    if (e.key === "ArrowRight") { e.preventDefault(); grossBlaettern(1); }
  });
  $("q").focus();
});
