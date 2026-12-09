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
            sid: "", vt: {}, vtNr: 0, holen: null, seite: 0, archivFehler: new Set(), gross: null,
            ansicht: "kacheln", dienstWeg: false, unlesbar: new Set(), hashes: {}, stempel: 0, karten: new Map(), dubletten: new Map(), chipArten: new Set(), personen: [], kartei: null,
            akte: null, akteFilter: { bereich: null, spalte: null }, akteQuartale: false };
const JE_SEITE = 100;   // J127 (29)

function el(tag, attrs, ...kinder) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style") e.style.cssText = v;   // über das CSSOM: ein style-Attribut sperrt die CSP der Seite (default-src 'self')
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
  if (!r.ok) {
    const e = new Error((d && d.fehler) || ("Fehler " + r.status));
    e.code = (d && d.code) || "";
    throw e;
  }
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
  // J127 (48): genau ein Treffer und privat versichert – blau statt grün.
  const privat = eins && String(S.treffer[0].versicherung || "").toUpperCase() === "PKV";
  ampel.classList.add(privat ? "blau" : (eins ? "gruen" : (n ? "gelb" : "rot")));
  ampel.title = privat ? "Genau ein Treffer · privat versichert" : "";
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
  if (neu) { S.sel.clear(); zeigeAuswahl(); $("pakete").hidden = true; $("pakete").replaceChildren(); }   // J127 (14)
  if (neu) S.listeGeladen = { pid: p.pid, fertig: laden() };   // 0.10.139: der Server kennt die Person erst nach der Dokumentliste
  if (neu) { chatLeerenAnzeige(); S.kartei = null; karteiZeile(); karteiLaden(); }   // J132, J133: Anzeige gehört zur Person
  if (neu) { S.akte = null; S.akteFilter = { bereich: null, spalte: null }; akteLeeren(); if (S.ansicht === "akte") akteLaden(); }   // J135
  if (!S.personen.some((x) => x.pid === p.pid)) S.personen.push(p);   // (38 h)
  zeigePersonen();
  if (!neu) laden();
  if (neu) { termineLeeren(); listeAbwarten(p.pid).then(() => { if (S.person && S.person.pid === p.pid) termineLaden(p); }); }   // J140 (13), (14)
}

function zeigePersonen() {
  // J127 (38 h): alle in dieser Sitzung gewählten Personen; ein Klick wechselt ohne neue Suche.
  const box = $("personen");
  box.hidden = S.personen.length < 2;
  box.replaceChildren(el("span", { class: "dezent" }, "In dieser Sitzung:"), ...S.personen.map((p) =>
    el("button", { type: "button", class: "person" + (S.person && S.person.pid === p.pid ? " an" : ""),
                   onclick: () => { if (!S.person || S.person.pid !== p.pid) waehlen(p); } },
      p.nachname + ", " + p.vorname + (p.geb ? " *" + p.geb : ""))));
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

// J127 (46 b): Archiv-Dienst nicht erreichbar oder zu langsam – klarer Satz und „Erneut versuchen“
const NICHT_ERREICHBAR = "Der Archiv-Dienst auf rds-a ist nicht erreichbar. Läuft er? (siehe Betrieb des Archiv-Dienstes)";
const WIEDERHOLBAR = ["NICHT_ERREICHBAR", "ZEITUEBERSCHREITUNG"];
function fehlerZeigen(text, code) {
  status(text);
  if (WIEDERHOLBAR.includes(code) && S.person)
    $("status").append(" ", el("button", { type: "button", class: "umriss", id: "nochmal", onclick: () => laden() }, "Erneut versuchen"));
}

async function laden() {
  $("bereich").hidden = false;
  const p = S.person;
  $("vonwem").textContent = "von " + p.nachname + ", " + p.vorname;
  if (!S.eingerichtet) { S.docs = []; zeigeDocs(); status("Archiv nicht eingerichtet."); return; }
  status("Dokumente werden geladen …");
  const nr = ++S.ladeNr;
  let d;
  try { d = await rufen("dokumente", { patient: p.pid, arten: [...S.artwahl], von: $("fvon").value, bis: $("fbis").value }); }
  catch (e) { if (nr === S.ladeNr) { S.docs = []; zeigeDocs(); fehlerZeigen(e.message, e.code); } return; }
  if (nr !== S.ladeNr) return;
  S.docs = (d.dokumente || []).map((x) => ({ ...x, schluessel: schluessel(x) }));
  // J130: Die Auswahl übersteht ein Neuladen (Filter, neue Sitzung nach Neustart oder Frist); sie bekommt die
  // Kennungen der aktuellen Liste, weil der Archiv-Dienst bei jeder Abfrage neue vergibt.
  for (const x of S.docs) if (S.sel.has(x.schluessel)) S.sel.set(x.schluessel, x);
  S.seite = 0;
  S.karten = new Map();
  S.chipArten = new Set();
  S.stempel = 0;
  zeigeChips();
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
  paketeLaden();
}

let vtWarte = null, vtTakt = null;
function volltextSpaeter() { clearTimeout(vtWarte); S.seite = 0; zeigeDocs(); vtWarte = setTimeout(volltextFragen, 250); }

async function volltextFragen() {
  if (!S.person) return;
  clearTimeout(vtTakt);
  const nr = ++S.vtNr, p = S.person;
  let d;
  try { d = await rufen("volltext", { patient: p.pid, text: $("ftext").value, seit: S.stempel }); } catch (_) { return; }
  if (nr !== S.vtNr || S.person !== p) return;
  // J127 (38 a): nur die Zeile oben und einzelne Kacheln ändern sich, nie die ganze Liste.
  const vtVorher = JSON.stringify(S.vt), hashVorher = JSON.stringify(S.hashes);
  S.vt = d.treffer || {};
  S.archivFehler = new Set(d.archiv_fehler || []);
  S.unlesbar = new Set(d.unlesbar || []);
  S.hashes = d.hashes || {};
  S.stempel = d.stempel || S.stempel;
  const h = d.holen || {};
  const teile = [];
  if (h.gesamt) teile.push(h.geholt >= h.gesamt ? "Dateien geladen (" + h.geholt + "/" + h.gesamt + ")" : "Dateien werden geladen: " + h.geholt + "/" + h.gesamt);
  if (h.bilder) teile.push(h.bilder_fertig >= h.bilder ? "Vorschauen fertig" : "Vorschauen " + h.bilder_fertig + "/" + h.bilder);
  if (h.seiten) teile.push(h.erkannt >= h.seiten && h.fertig ? "Text erkannt (" + h.seiten + " Seiten)" : "Text wird erkannt: " + h.erkannt + "/" + h.seiten + " Seiten");
  S.dienstWeg = !!h.dienst_weg;
  if (h.dienst_weg) {
    teile.unshift("Archiv-Dienst nicht erreichbar – nicht alle Dateien geladen");
    if (h.fertig && !$("status").querySelector("button")) fehlerZeigen(NICHT_ERREICHBAR, "NICHT_ERREICHBAR");
  }
  $("vorab").textContent = teile.join(" · ");
  for (const k of d.geaendert || []) kachelNeu(k);
  if ((suchWoerter().length && JSON.stringify(S.vt) !== vtVorher) || JSON.stringify(S.hashes) !== hashVorher) zeigeDocs();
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

const BUERO = ["DOCX", "DOC", "XLSX", "XLS", "RTF", "ODT", "ODS"];

// J127 (38 c): Titel – Beschreibung, sonst Freitext, sonst Art und Datum.
function titel(d) { return d.beschreibung || d.freitext || (d.art + " · " + d.datum_text); }

function suchWoerter() { return $("ftext").value.trim().toLowerCase().split(/\s+/).filter(Boolean); }

function nurImText(d) {
  // J127 (38 j): mindestens ein Wort steht nur im erkannten Text, nicht in Beschreibung, Freitext oder Art.
  const meta = (d.beschreibung + " " + d.freitext + " " + d.art).toLowerCase();
  return suchWoerter().some((w) => !meta.includes(w) && d.dateien.some((f) => (S.vt[w] || []).includes(f.kennung)));
}

function sichtbar() {
  const t = suchWoerter();
  const typ = $("ftyp").value;
  let liste = S.docs.filter((d) => {
    const text = (d.beschreibung + " " + d.freitext + " " + d.art).toLowerCase();
    // J127 (24): ein Wort passt, wenn es in Beschreibung, Freitext, Art oder im Volltext einer Datei steht.
    const passt = (w) => text.includes(w) || d.dateien.some((f) => (S.vt[w] || []).includes(f.kennung));
    return t.every(passt) && (!typ || d.dateien.some((f) => f.endung === typ)) && (!S.chipArten.size || S.chipArten.has(d.art_code));   // (43 a): eine der gewählten Arten
  });
  const s = $("sort").value;
  liste = liste.slice().sort((a, b) => s === "alt" ? a.datum.localeCompare(b.datum)
    : s === "art" ? (a.art.localeCompare(b.art, "de") || b.datum.localeCompare(a.datum)) : b.datum.localeCompare(a.datum));
  return liste;
}

// J127 (38 i): Dokumente, deren Dateien alle denselben Inhalt haben wie ein früher abgelegtes.
function dubletten() {
  const erstes = new Map(), out = new Map();
  for (const d of S.docs.slice().sort((a, b) => a.datum.localeCompare(b.datum))) {
    const h = d.dateien.map((f) => S.hashes[f.kennung]);
    if (!h.length || h.some((x) => !x)) continue;
    const sig = h.join("+");
    if (erstes.has(sig)) out.set(d.schluessel, erstes.get(sig)); else erstes.set(sig, d);
  }
  return out;
}

// ------------------------------------------------------------ Kacheln (J127 (38 a): einzeln, wiederverwendet)

const beobachter = "IntersectionObserver" in window ? new IntersectionObserver((es) => {
  // beobachtet wird der sichtbare Platzhalter; das Bild selbst ist bis zum Laden versteckt
  for (const e of es) if (e.isIntersecting) { const img = e.target.bild || e.target; img.src = img.dataset.src; beobachter.unobserve(e.target); }
}, { rootMargin: "300px" }) : null;

// ------------------------------------------------------------ Zeit (J127 (39)–(41))

const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];

function jahrMonat(d) {
  const t = /^(\d{4})-(\d{2})/.exec(d.datum || "");
  return t ? [t[1], t[2]] : ["", ""];
}

function zeitGruppen(liste) {
  // Jahr -> { n, monate: Monat -> Anzahl }, in der Reihenfolge der Liste
  const g = new Map();
  for (const d of liste) {
    const [j, m] = jahrMonat(d);
    if (!g.has(j)) g.set(j, { n: 0, monate: new Map() });
    const x = g.get(j);
    x.n++;
    if (j) x.monate.set(m, (x.monate.get(m) || 0) + 1);
  }
  return g;
}

function zeigeSprung(gruppen, liste) {
  // J138 Nachtrag 20:11/20:12: Zeitleiste mit Schieberegler, übertragen aus Nextcloud Memories (zeitleiste.js,
  // AGPL-3.0-only). Kacheln, Liste, Zeitachse: am Fensterrand, scrollt die Seite; Akte: im Kasten der Dokumente.
  const box = $("sprung");
  const akte = S.ansicht === "akte";
  const an = [...gruppen.keys()].filter(Boolean).length > 1;
  box.hidden = !an;
  box.classList.toggle("im-fenster", !akte);
  $("bereich").classList.toggle("mit-sprung", an);
  if (!an) return;
  const posten = aktuelleSeite().map((d) => ({ el: S.karten.get(d.schluessel) && S.karten.get(d.schluessel).el, iso: d.datum || "" }))
    .filter((p) => p.el);
  Zeitleiste.setzen(box, akte ? $("docs") : null, posten, "Dokumente");
}

function weiterPruefen(box, knopf, auswahl, eins, viele) {
  // J138 Ergänzung 20:00: zeigen, dass es im Kasten weitergeht – weicher Rand unten und „▼ noch n …“, am Ende nichts
  const imKasten = box.scrollHeight > box.clientHeight + 4 && (box.classList.contains("im-kasten") || box.classList.contains("kasten-scroll"));
  const unten = box.scrollTop + box.clientHeight;
  const n = imKasten ? [...box.querySelectorAll(auswahl)].filter((e) => e.offsetTop + e.offsetHeight / 2 > unten).length : 0;
  knopf.hidden = !n;
  knopf.textContent = n ? "▼ noch " + n + " " + (n === 1 ? eins : viele) : "";
  box.parentElement.classList.toggle("mehr", !!n);
}

function docsWeiter() { weiterPruefen($("docs"), $("docs-weiter"), "article.doc", "Dokument", "Dokumente"); }
function akteWeiter() { weiterPruefen($("akte-zeit"), $("akte-weiter"), ".akte-eintrag", "Eintrag", "Einträge"); }

function kastenSprung(box, ziel) {
  // im Kasten scrollen, nicht die Seite
  if (box && ziel) box.scrollTo({ top: Math.max(0, ziel.offsetTop - 2), behavior: "smooth" });
}

function springen(liste, j, m, dok) {
  const i = dok ? liste.findIndex((d) => d.schluessel === dok.schluessel)
    : liste.findIndex((d) => { const [dj, dm] = jahrMonat(d); return dj === j && (!m || dm === m); });
  if (i < 0) return;
  const seite = Math.floor(i / JE_SEITE);
  if (seite !== S.seite) { S.seite = seite; zeigeDocs(); }
  // Zwischenzeile, sonst (Kacheln, (42)) die erste Kachel des Zeitraums
  const k = S.karten.get(liste[i].schluessel);
  const ziel = dok ? k && k.el : $(m ? "m-" + j + "-" + m : "j-" + j) || (k && k.el);
  if (ziel) ziel.scrollIntoView({ block: "start", behavior: "smooth" });
}

function sprungMarkieren() {
  if (S.ansicht === "akte") return;
  // Jahr des sichtbaren Bereichs hervorheben
  // (42): nach den Dokumenten selbst, damit es auch ohne Zwischenzeilen geht – das erste, das noch zu sehen ist
  const karten = document.querySelectorAll("#docs article.doc");
  let aktuell = karten.length ? karten[0].dataset.jahr : "";
  for (const k of karten) {
    const r = k.getBoundingClientRect();
    if ((r.top + r.bottom) / 2 > 140) { aktuell = k.dataset.jahr; break; }   // erste mindestens halb sichtbare Reihe
  }
  for (const b of document.querySelectorAll("#sprung .sprung-jahr")) b.classList.toggle("an", b.dataset.jahr === aktuell);
}

function ansichtSetzen(a) {
  S.ansicht = a;
  for (const b of document.querySelectorAll("#ansicht button")) b.setAttribute("aria-pressed", String(b.dataset.ansicht === a));
  $("akte").hidden = a !== "akte";     // J135: Akte oben, die Dokumente darunter als Kacheln
  if (a === "akte") akteLaden();
  zeigeDocs();
}

function zeigeChips() {
  // J127 (38 f), (43): Arten der Person mit Anzahl, wie die Tag-Filter von paperless – mehrere wählbar,
  // gewählte gefüllt mit „×“; Klick auf Chip oder „×“ nimmt nur diesen Filter weg.
  const zahl = new Map();
  for (const d of S.docs) zahl.set(d.art_code, { art: d.art, n: (zahl.get(d.art_code)?.n || 0) + 1 });
  const box = $("chips");
  box.replaceChildren(...[...zahl.entries()].sort((a, b) => b[1].n - a[1].n).map(([code, v]) => {
    const an = S.chipArten.has(code);
    const b = el("button", { type: "button", class: "artchip" + (an ? " an" : ""), "aria-pressed": String(an),
                             title: an ? "Filter „" + v.art + "“ entfernen" : "Nur „" + v.art + "“ zeigen",
                             onclick: () => artFilter(code, !an) },
      v.art + " ", el("span", { class: "zahl" }, String(v.n)), an ? el("span", { class: "x", "aria-hidden": "true" }, "×") : null);
    b.style.borderColor = farbe(code);
    if (an) b.style.background = farbe(code);
    return b;
  }));
  box.hidden = zahl.size < 2;
}

function artFilter(code, setzen) {
  if (setzen) S.chipArten.add(code); else S.chipArten.delete(code);
  S.seite = 0; zeigeChips(); zeigeDocs();
}

function filterMarkieren() {
  // J127 (43 c): „Filter zurücksetzen“ hervorheben, solange irgendein Filter wirkt
  const aktiv = !!($("ftext").value.trim() || $("ftyp").value || $("fvon").value || $("fbis").value || S.artwahl.size || S.chipArten.size);
  $("freset").classList.toggle("aktiv", aktiv);
}

function zeigeDocs() {
  const box = $("docs");
  box.classList.toggle("liste-an", S.ansicht === "liste");
  box.classList.toggle("zeit-an", S.ansicht === "zeit");     // J127 (39)
  box.classList.toggle("im-kasten", S.ansicht === "akte");   // J138 (5): in der Akte ein Kasten mit eigener Scrollleiste
  if (S.ansicht === "akte" && S.akte) { akteRaster(); akteZeitachse(); }   // J135: Dokumente auch in Raster und Zeitachse
  const liste = sichtbar();
  const seiten = Math.max(1, Math.ceil(liste.length / JE_SEITE));
  S.seite = Math.min(S.seite, seiten - 1);
  const von = S.seite * JE_SEITE, teil = liste.slice(von, von + JE_SEITE);
  $("anzahl").textContent = liste.length + (liste.length === 1 ? " Dokument" : " Dokumente") + (liste.length !== S.docs.length ? " (von " + S.docs.length + ")" : "");
  S.dubletten = dubletten();
  // J127 (40), (42): Zwischenzeilen je Jahr und Monat in der Sortierung nach Datum – nur in Liste und Zeitachse;
  // die Kacheln bleiben ein lückenloses Raster.
  const nachDatum = $("sort").value !== "art";
  const gruppen = zeitGruppen(liste);
  const zeilen = nachDatum && S.ansicht !== "kacheln";
  const teile = document.createDocumentFragment();
  let jahr = null, monat = null;
  for (const d of teil) {
    const [j, m] = jahrMonat(d);
    if (zeilen && j !== jahr) {
      jahr = j; monat = null;
      const n = gruppen.get(j).n;
      teile.append(el("h4", { class: "jahr", id: "j-" + (j || "ohne") }, (j || "ohne Datum") + " · " + n + (n === 1 ? " Dokument" : " Dokumente")));
    }
    if (zeilen && j && m !== monat && S.ansicht !== "akte") {
      monat = m;
      teile.append(el("h5", { class: "monat", id: "m-" + j + "-" + m }, MONATE[+m - 1] + " " + j + " · " + gruppen.get(j).monate.get(m)));
    }
    teile.append(karte(d));
  }
  box.replaceChildren(teile);     // vorhandene Kacheln werden nur verschoben, ihre Bilder bleiben geladen
  blaettern(liste.length, von, teil.length, seiten);
  filterMarkieren();
  zeigeSprung(nachDatum ? gruppen : new Map(), liste);
  docsWeiter();
}

function karte(d) {
  let k = S.karten.get(d.schluessel);
  if (!k) { k = kachel(d); S.karten.set(d.schluessel, k); }
  kachelZustand(k, d);
  return k.el;
}

function kachelNeu(kennung) {
  // J127 (38 a): nur die Kachel des Dokuments mit dieser Datei ersetzen
  const d = S.docs.find((x) => x.dateien.some((f) => f.kennung === kennung));
  if (!d) return;
  const alt = S.karten.get(d.schluessel);
  // Bild steht schon – nicht neu laden, kein Flackern. Bürodateien bekommen nach LibreOffice eine bessere Vorschau.
  if (alt && alt.fertig && !S.unlesbar.has(kennung) && !BUERO.includes(d.dateien[0].endung)) return;
  const neu = kachel(d, true);
  S.karten.set(d.schluessel, neu);
  kachelZustand(neu, d);
  if (alt && alt.el.isConnected) alt.el.replaceWith(neu.el);
}

function kachelZustand(k, d) {
  const sel = S.sel.has(d.schluessel);
  k.el.classList.toggle("sel", sel);
  k.haken.checked = sel;
  k.treffer.hidden = !nurImText(d);
  const original = S.dubletten && S.dubletten.get(d.schluessel);
  k.gleich.hidden = !original;
  k.gleich.textContent = original ? "gleiche Datei wie " + original.datum_text + ", " + titel(original) : "";
}

function kachel(d, neuLaden) {
  const erste = d.dateien[0];
  const karte = { fertig: false };
  let bild;
  if (erste && S.archivFehler.has(erste.kennung)) {
    bild = el("span", { class: "ohne" }, "Im Praxisarchiv nicht lesbar");   // J127 (37)
  } else if (erste && S.unlesbar.has(erste.kennung)) {
    bild = el("span", { class: "ohne" }, erste.endung + " – keine Vorschau");
  } else if (erste) {
    // J127 (38 d): Platzhalter, bis die Vorschau da ist
    const halter = el("span", { class: "ohne laedt" }, "wird geladen … (" + erste.endung + ")");
    const img = el("img", { alt: "", hidden: true,
                            "data-src": mitSitzung(API + "vorschau/" + erste.kennung + (neuLaden ? "?v=" + S.stempel : "")) });
    const buero = BUERO.includes(erste.endung);
    img.addEventListener("load", () => { img.hidden = false; halter.remove(); karte.fertig = true; });
    lupeAnbinden(img, erste.kennung);       // (47)
    img.addEventListener("error", () => { img.remove(); halter.classList.remove("laedt");
      halter.textContent = S.archivFehler.has(erste.kennung) ? "Im Praxisarchiv nicht lesbar"
        : erste.endung + (buero ? " – „Herunterladen“ öffnet die Datei" : " – keine Vorschau"); });
    halter.bild = img;
    if (beobachter) beobachter.observe(halter); else img.src = img.dataset.src;
    bild = el("span", { class: "bildfeld" }, halter, img);
  } else bild = el("span", { class: "ohne" }, "keine Datei");
  // (43 d): das Etikett setzt den Filter seiner Art, wie ein Tag auf einer Dokumentkarte in paperless
  const etikett = el("button", { type: "button", class: "etikett", title: "Nur „" + d.art + "“ zeigen",
                                 onclick: (e) => { e.stopPropagation(); artFilter(d.art_code, true); } }, d.art);
  etikett.style.background = farbe(d.art_code);
  const haken = el("input", { type: "checkbox", "aria-label": "Zum Versand auswählen", onchange: () => umschalten(d) });
  const seiten = d.seiten ? d.seiten + (d.seiten === 1 ? " Seite" : " Seiten") : "";
  const typen = [...new Set(d.dateien.map((f) => f.endung))].join(", ");
  const treffer = el("span", { class: "merk treffer", hidden: true }, "Treffer im Text");
  const gleich = el("span", { class: "merk gleich", hidden: true });
  const akt = el("div", { class: "aktionen" },
    el("button", { type: "button", title: d.dateien.length > 1 ? "Alle Dateien als eine PDF ansehen" : "Im Browser ansehen",
                   disabled: !erste, onclick: () => ansehen(d) }, "Ansehen"),
    el("button", { type: "button", title: "Größere Vorschau, blätterbar", disabled: !erste, onclick: () => gross(d) }, "Vorschau"),
    el("button", { type: "button", title: d.dateien.length > 1 ? "Alle Originaldateien als ZIP" : "Herunterladen (unverändert)",
                   disabled: !erste, onclick: () => herunterladen(d) }, "Herunterladen"));
  const [dj, dm] = jahrMonat(d);
  const tag = el("span", { class: "tag" }, dj ? (d.datum.slice(8, 10) || "") + "." + dm + "." : "–");   // (39)
  const artikel = el("article", { class: "doc", tabindex: "0", "data-schluessel": d.schluessel, "data-jahr": dj },
    tag,
    el("div", { class: "bild" }, bild, el("label", { class: "haken" }, haken), etikett),
    el("div", { class: "inhalt" },
      el("h3", {}, titel(d)),
      d.beschreibung && d.freitext ? el("span", { class: "frei" }, d.freitext) : null,
      treffer, gleich,
      el("div", { class: "meta" }, el("span", {}, typen), el("span", {}, "Ablage " + d.datum_text), seiten ? el("span", {}, seiten) : null),
      akt));
  artikel.style.setProperty("--farbe", farbe(d.art_code));
  artikel.addEventListener("keydown", (e) => {
    if (e.target !== artikel) return;
    if (e.key === "Enter") { e.preventDefault(); gross(d); }
    else if (e.key === " ") { e.preventDefault(); umschalten(d); }
  });
  return Object.assign(karte, { el: artikel, haken, treffer, gleich });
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

// ------------------------------------------------------------ Vorschau-Dialog (J127 (31), (36), (38 g))

function seitenVon(d) {
  const out = [];
  for (const f of d.dateien) for (let p = 1; p <= Math.max(1, f.seiten || 1); p++) out.push({ k: f.kennung, p });
  return out;
}

function gross(d, ende, liste, nurAnsehen) {
  // J130 (41): aus dem Versand-Dialog mit der Auswahl als Liste und ohne „Zum Versand“
  liste = liste || sichtbar();
  const seiten = seitenVon(d);
  S.gross = { d, liste, seiten, i: ende ? seiten.length - 1 : 0, zoom: 1, nurAnsehen: !!nurAnsehen };
  lupeWeg();
  if (!$("gross").open) $("gross").showModal();
  grossZeigen();
}

function grossNachbar(schritt) {
  const g = S.gross;
  const j = g.liste.findIndex((x) => x.schluessel === g.d.schluessel) + schritt;
  return j >= 0 && j < g.liste.length ? g.liste[j] : null;
}

function grossZeigen() {
  const g = S.gross, bild = $("grossbild"), hinweis = $("grosshinweis");
  if (!g) return;
  const { k, p } = g.seiten[g.i];
  g.zoom = 1;
  zoomSetzen();
  bild.hidden = true;
  bild.removeAttribute("src");
  hinweis.textContent = S.archivFehler.has(k) ? "Im Praxisarchiv nicht lesbar." : "Vorschau wird erstellt …";
  const pos = g.liste.findIndex((x) => x.schluessel === g.d.schluessel);
  $("gross-titel").textContent = titel(g.d) + " · " + g.d.datum_text;
  $("gross-seite").textContent = (g.seiten.length > 1 ? "Seite " + (g.i + 1) + " von " + g.seiten.length : "")
    + (g.liste.length > 1 && pos >= 0 ? (g.seiten.length > 1 ? " · " : "") + "Dokument " + (pos + 1) + " von " + g.liste.length : "");
  const wahl = $("gross-wahl");
  wahl.hidden = g.nurAnsehen;
  wahl.textContent = S.sel.has(g.d.schluessel) ? "✓ Zum Versand gewählt" : "Zum Versand";
  wahl.setAttribute("aria-pressed", String(S.sel.has(g.d.schluessel)));
  $("zone-links").hidden = g.i === 0 && !grossNachbar(-1);
  $("zone-rechts").hidden = g.i >= g.seiten.length - 1 && !grossNachbar(1);
  if (S.archivFehler.has(k)) return;
  bild.onload = () => { bild.hidden = false; hinweis.textContent = ""; };
  bild.onerror = () => { hinweis.textContent = S.dienstWeg ? NICHT_ERREICHBAR : "Keine Vorschau – „Herunterladen“ liefert das Original."; };
  bild.src = mitSitzung(API + "vorschau/" + k + "?gross=1" + (p > 1 ? "&seite=" + p : ""));
}

function grossBlaettern(schritt) {
  const g = S.gross;
  if (!g) return;
  const i = g.i + schritt;
  if (i >= 0 && i < g.seiten.length) { g.i = i; grossZeigen(); return; }
  const nachbar = grossNachbar(schritt);          // (38 g): nach der letzten Seite das nächste Dokument
  if (nachbar) gross(nachbar, schritt < 0, g.liste, g.nurAnsehen);
}

function zoomSetzen() {
  const g = S.gross, bild = $("grossbild"), rahmen = $("gross-rahmen");
  const z = g ? g.zoom : 1;
  rahmen.classList.toggle("gezoomt", z > 1);
  bild.style.width = z > 1 ? Math.round(rahmen.clientWidth * z) + "px" : "";
}

function grossWahl() {
  const g = S.gross;
  if (g && !g.nurAnsehen) { umschalten(g.d); grossZeigen(); }
}

// ------------------------------------------------------------ Vergrößerung beim Überfahren (J127 (47))

let lupeTakt = null, lupeFuer = null;
function lupeAnbinden(img, k, rahmen) {
  img.addEventListener("pointerenter", (e) => {
    if (e.pointerType !== "mouse" || $("gross").open) return;   // nur mit Maus, nicht über der großen Vorschau
    clearTimeout(lupeTakt);
    lupeTakt = setTimeout(() => lupeZeigen(img, k, rahmen), 500);
  });
  img.addEventListener("pointerleave", lupeWeg);
}

function lupeZeigen(img, k, rahmen) {
  if (!img.isConnected || S.archivFehler.has(k)) return;
  const box = $("lupe"), bild = $("lupe-bild"), hinweis = $("lupe-hinweis");
  // J130 (44): über einem offenen Dialog muss die Vergrößerung mit in die oberste Ebene – also in den Dialog
  const ebene = rahmen && rahmen.open ? rahmen : document.body;
  if (box.parentElement !== ebene) ebene.append(box);
  // waagerecht neben den Dialog (rahmen), sonst neben das Bild; senkrecht mittig zur Zeile bzw. zum Bild
  const z = img.getBoundingClientRect(), a = rahmen && rahmen.open ? rahmen.getBoundingClientRect() : z;
  const r = { left: a.left, right: a.right, top: z.top, height: z.height };
  const h = Math.round(window.innerHeight * 0.6), w = Math.round(h * 0.72);
  // rechts neben das Bild, sonst links; immer ganz im Fenster
  let x = r.right + 12;
  if (x + w > window.innerWidth - 8) x = r.left - 12 - w;
  x = Math.max(8, Math.min(x, window.innerWidth - w - 8));
  const y = Math.max(8, Math.min(r.top + r.height / 2 - h / 2, window.innerHeight - h - 8));
  box.style.left = x + "px"; box.style.top = y + "px"; box.style.width = w + "px"; box.style.height = h + "px";
  lupeFuer = k;
  bild.hidden = true;
  hinweis.textContent = "Vorschau wird erstellt …";
  bild.onload = () => { if (lupeFuer === k) { bild.hidden = false; hinweis.textContent = ""; } };
  bild.onerror = () => { if (lupeFuer === k) lupeWeg(); };    // ohne Vorschau: nichts zeigen
  bild.src = mitSitzung(API + "vorschau/" + k + "?gross=1");
  box.hidden = false;
}

function lupeWeg() {
  clearTimeout(lupeTakt);
  lupeFuer = null;
  const box = $("lupe");
  if (box.hidden) return;
  box.hidden = true;
  $("lupe-bild").removeAttribute("src");
}

// ------------------------------------------------------------ J135: Ansicht „Akte“

function akteLeeren() {
  for (const id of ["akte-zeit", "akte-diagnosen", "akte-raster", "akte-leiste"]) $(id).replaceChildren();
  $("akte-stand").textContent = ""; $("akte-filter").textContent = ""; $("akte-aufheben").hidden = true;
}

function listeAbwarten(pid) {
  // 0.10.139: Akte, Kartei und Termine prüft der Server gegen die Personen der Sitzung; dort steht eine Person erst,
  // wenn ihre Dokumentliste geladen ist. Ohne das Warten blieb die Akte im Anruf-Tab leer („Person ungültig“).
  const l = S.listeGeladen;
  return l && l.pid === pid ? Promise.resolve(l.fertig).catch(() => {}) : Promise.resolve();
}

async function akteLaden() {
  if (!S.person || (S.akte && S.akte.pid === S.person.pid)) { if (S.akte) akteZeigen(); return; }
  const pid = S.person.pid;
  if (S.akteLaedt === pid) return;       // zweiter Aufruf (Wählen und Ansicht „Akte“ zugleich): der erste lädt schon
  S.akteLaedt = pid;
  akteLeeren(); $("akte-stand").textContent = "Kartei wird geladen …";
  try {
    await listeAbwarten(pid);
    if (!S.person || S.person.pid !== pid) return;
    const d = await rufen("akte", { patient: pid });
    if (!S.person || S.person.pid !== pid) return;
    S.akte = { pid, ...d };
    akteZeigen();
  } catch (e) {
    if (S.person && S.person.pid === pid) $("akte-stand").textContent = e.message;
  } finally {
    if (S.akteLaedt === pid) S.akteLaedt = null;
  }
}

function akteFarbe(bereich) {
  const i = S.akte ? S.akte.bereiche.indexOf(bereich) : -1;
  return bereich === "Dokumente" ? "#0f3b35" : FARBEN[(i < 0 ? 7 : i) % FARBEN.length];
}

function akteSpalte(iso) {
  // Jahr („2026“) oder Quartal („2026 Q4“)
  if (!/^\d{4}-\d{2}/.test(iso || "")) return "";
  return S.akteQuartale ? iso.slice(0, 4) + " Q" + (Math.floor((+iso.slice(5, 7) - 1) / 3) + 1) : iso.slice(0, 4);
}

function akteSpalten() {
  // alle Jahre (bzw. die letzten zwölf Quartale) von der neuesten bis zur ältesten, lückenlos
  const iso = S.akte.eintraege.map((e) => e.datum).concat(S.docs.map((d) => d.datum || "")).filter((x) => /^\d{4}/.test(x)).sort();
  if (!iso.length) return [];
  const hoch = iso[iso.length - 1], tief = iso[0];
  const out = [];
  if (!S.akteQuartale) { for (let j = +hoch.slice(0, 4); j >= +tief.slice(0, 4); j--) out.push(String(j)); return out; }
  let j = +hoch.slice(0, 4), q = Math.floor((+hoch.slice(5, 7) - 1) / 3) + 1;
  for (let i = 0; i < 12; i++) { out.push(j + " Q" + q); if (--q < 1) { q = 4; j--; } }
  return out;
}

function akteZeigen() {
  const a = S.akte;
  $("akte-stand").textContent = a.fehlt ? a.fehlt : "Kartei: Stand " + (a.stand || "unbekannt") + " · " + a.eintraege.length
    + (a.eintraege.length === 1 ? " Eintrag" : " Einträge") + (a.alt ? " · älter als zwei Tage" : "");
  $("akte-stand").classList.toggle("warn", !!(a.fehlt || a.alt));
  $("akte-diagnosen").replaceChildren(...(a.diagnosen.length ? a.diagnosen.map((d) => el("div", { class: "akte-dg-zeile" },
    el("span", { title: d.text }, d.text), el("span", { class: "dezent" }, akteMonat(d.erst) + (d.zuletzt.slice(0, 7) !== d.erst.slice(0, 7) ? "–" + akteMonat(d.zuletzt) : "")),
    el("span", { class: "dezent zahl" }, d.anzahl + "×"))) : [el("p", { class: "dezent" }, "Keine Diagnosen in der Kartei.")]));
  akteRaster();
  akteZeitachse();
}

function akteDokZeile_an() {
  // Verweist die Kartei selbst auf das Archiv (J135 (4)), zählen die Dokumente dort; sonst eigene Zeile „Dokumente“
  return S.docs.length > 0 && !S.akte.eintraege.some((e) => e.archiv);
}

function akteMonat(iso) { return iso ? iso.slice(5, 7) + "." + iso.slice(0, 4) : "?"; }
function akteTag(iso) { return iso ? iso.slice(8, 10) + "." + iso.slice(5, 7) + "." + iso.slice(0, 4) : "ohne Datum"; }

function akteRaster() {
  const a = S.akte, spalten = akteSpalten(), f = S.akteFilter;
  const zeilen = a.bereiche.concat(akteDokZeile_an() ? ["Dokumente"] : []);
  const zahl = new Map();
  const zaehle = (b, iso) => { const k = b + "|" + akteSpalte(iso); zahl.set(k, (zahl.get(k) || 0) + 1); };
  for (const e of a.eintraege) zaehle(e.bereich, e.datum);
  if (akteDokZeile_an()) for (const d of S.docs) zaehle("Dokumente", d.datum || "");
  const max = Math.max(1, ...zahl.values());
  const raster = $("akte-raster");
  raster.style.gridTemplateColumns = "minmax(150px, 210px) repeat(" + spalten.length + ", minmax(44px, 1fr))";
  const teile = [el("span", {})].concat(spalten.map((s) => el("span", { class: "akte-sp" }, s)));
  for (const b of zeilen) {
    const blass = /termin|abrechnung/i.test(b);
    teile.push(el("button", { type: "button", class: "akte-zeile" + (f.bereich === b && !f.spalte ? " an" : ""), "aria-pressed": String(f.bereich === b && !f.spalte),
                              onclick: () => akteFiltern(f.bereich === b && !f.spalte ? null : b, null) },
      el("span", { class: "punkt", style: "background:" + akteFarbe(b) }), b));
    for (const s of spalten) {
      const n = zahl.get(b + "|" + s) || 0, an = f.bereich === b && f.spalte === s;
      const stufe = n ? Math.min(4, 1 + Math.floor(3 * n / max)) : 0;
      teile.push(el("button", { type: "button", class: "akte-zelle s" + stufe + (an ? " an" : "") + (blass ? " blass" : ""),
                                "aria-label": b + " " + s + ": " + n + (n === 1 ? " Eintrag" : " Einträge"), "aria-pressed": String(an),
                                onclick: () => akteFiltern(an ? null : b, an ? null : s) }, n ? String(n) : ""));
    }
  }
  raster.replaceChildren(...teile);
}

function akteFiltern(bereich, spalte) {
  S.akteFilter = { bereich, spalte };
  akteRaster(); akteZeitachse();
}

function akteNorm(t) { return (t || "").toLowerCase().replace(/^kommentar:\s*/, "").replace(/[^0-9a-zäöüß]+/g, " ").trim(); }

function akteDokument(e) {
  // J135 (4): Archivverweis nur, wenn am selben Tag genau ein Dokument mit derselben Beschreibung liegt
  if (!e.archiv || !e.datum) return null;
  const t = akteNorm(e.text);
  if (!t) return null;
  const passt = S.docs.filter((d) => {
    if ((d.datum || "") !== e.datum) return false;
    const teile = [d.beschreibung, d.freitext].map(akteNorm).filter((x) => x.length >= 2);
    return teile.length && teile.every((x) => t.includes(x));
  });
  return passt.length === 1 ? passt[0] : null;
}

function akteZeitachse() {
  const a = S.akte;
  if (!a) return;
  const f = S.akteFilter;
  const passt = (b, iso) => (!f.bereich || f.bereich === b) && (!f.spalte || akteSpalte(iso) === f.spalte);
  const posten = a.eintraege.filter((e) => passt(e.bereich, e.datum)).map((e) => ({ iso: e.datum, e }));
  const verknuepft = new Set(a.eintraege.map(akteDokument).filter(Boolean).map((d) => d.schluessel));
  const dokBereich = akteDokZeile_an() ? "Dokumente" : (a.eintraege.find((e) => e.archiv) || {}).bereich;
  if ($("akte-doks").checked) for (const d of S.docs)
    if (!verknuepft.has(d.schluessel) && passt(dokBereich, d.datum || "")) posten.push({ iso: d.datum || "", d });
  posten.sort((x, y) => (x.iso < y.iso ? 1 : x.iso > y.iso ? -1 : (y.e ? y.e.k : 0) - (x.e ? x.e.k : 0)));
  $("akte-filter").textContent = f.bereich || f.spalte ? [f.bereich, f.spalte].filter(Boolean).join(" · ") : "alle Bereiche, neueste zuerst";
  $("akte-aufheben").hidden = !(f.bereich || f.spalte);
  const box = $("akte-zeit"), teile = [];
  let gruppe = null;
  const zl = [];   // J138: Einträge für die Zeitleiste (Element und Datum)
  for (const p of posten.slice(0, 600)) {
    const g = p.iso ? MONATE[+p.iso.slice(5, 7) - 1] + " " + p.iso.slice(0, 4) : "ohne Datum";
    const j = p.iso ? p.iso.slice(0, 4) : "";
    if (g !== gruppe) { gruppe = g; teile.push(el("h4", { class: "akte-monat" }, g)); }
    const zeile = p.e ? akteZeile(p.e) : akteDokZeile(p.d);
    if (j) zl.push({ el: zeile, iso: p.iso });
    teile.push(zeile);
  }
  if (posten.length > 600) teile.push(el("p", { class: "dezent" }, (posten.length - 600) + " ältere Einträge – bitte im Raster ein Jahr wählen."));
  if (!posten.length) teile.push(el("p", { class: "dezent" }, "Keine Einträge für diese Auswahl."));
  box.replaceChildren(...teile);
  const leiste = $("akte-leiste");
  leiste.hidden = new Set(zl.map((x) => x.iso.slice(0, 4))).size < 2;
  if (!leiste.hidden) Zeitleiste.setzen(leiste, box, zl, "Einträge");
  akteWeiter();
}

function akteZeile(e) {
  const dok = akteDokument(e);
  let text = el("span", { class: "akte-text" }, e.text);
  if (dok) {
    const k = dok.dateien && dok.dateien[0] && dok.dateien[0].kennung;
    text = el("span", { class: "akte-text" }, el("button", { type: "button", class: "akte-ref", title: "Dokument öffnen: " + titel(dok), onclick: () => ansehen(dok) }, e.text));
    if (k) {
      const knopf = text.firstChild;
      lupeAnbinden(knopf, k);
      knopf.addEventListener("focus", () => lupeZeigen(knopf, k));
      knopf.addEventListener("blur", lupeWeg);
    }
  }
  return el("div", { class: "akte-eintrag" },
    el("span", { class: "akte-datum" }, akteTag(e.datum)),
    el("span", { class: "akte-art" }, el("span", { class: "punkt", style: "background:" + akteFarbe(e.bereich) }),
      e.art_text ? e.art_text + (e.art && e.art !== e.art_text ? " (" + e.art + ")" : "") : (e.art || "ohne Art")),
    text,
    el("span", { class: "akte-wer dezent" }, (e.arzt ? e.arzt + " · " : "") + "K" + e.k));
}

function akteDokZeile(d) {
  const k = d.dateien && d.dateien[0] && d.dateien[0].kennung;
  const knopf = el("button", { type: "button", class: "akte-ref", onclick: () => ansehen(d) }, titel(d));
  if (k) { lupeAnbinden(knopf, k); knopf.addEventListener("focus", () => lupeZeigen(knopf, k)); knopf.addEventListener("blur", lupeWeg); }
  return el("div", { class: "akte-eintrag akte-dok" },
    el("span", { class: "akte-datum" }, d.datum_text || akteTag(d.datum)),
    el("span", { class: "akte-art" }, el("span", { class: "punkt", style: "background:" + akteFarbe(akteDokZeile_an() ? "Dokumente" : (S.akte.eintraege.find((e) => e.archiv) || {}).bereich) }), "Dokument · " + d.art),
    el("span", { class: "akte-text" }, knopf),
    el("span", { class: "akte-wer dezent" }, "Archiv"));
}

// ------------------------------------------------------------ J136: Anruf-Tab (dieselbe Seite mit ?anruf=1)

const ANRUF = { an: new URLSearchParams(location.search).has("anruf"), quelle: null, letzt: null, geleert: false };
const ANRUF_LEER = {
  ruhe: "Kein Gespräch. Nimmt dieser Platz einen Anruf an, erscheint hier die Akte der anrufenden Person. Suchen geht jederzeit.",
  hintergrund: "Der Tab lag im Hintergrund und wurde geleert. Beim nächsten Anruf erscheint hier wieder die Akte.",
  wahl: "Bitte zuerst die Nebenstelle dieses Platzes wählen."
};

// J136 (2): die Nebenstelle steht in der Adresse (?anruf=21) – als Lesezeichen gemerkt, nichts im Speicher des Browsers
function anrufNebenGemerkt() { return new URLSearchParams(location.search).get("anruf") || ""; }
function anrufNebenMerken(n) { history.replaceState(null, "", "?anruf=" + encodeURIComponent(n || "1")); }

async function anrufStart() {
  $("anruf").hidden = false;
  document.title = "Anruf · John";
  const kopf = document.querySelector("header span");
  if (kopf) kopf.textContent = "Anruf";
  let d = { eingerichtet: false, nebenstellen: [] };
  try { d = await rufen("anruf_einstellung", {}); } catch (e) { $("anruf-anlage").textContent = e.message; }
  const sel = $("anruf-neben");
  sel.append(...d.nebenstellen.map((n) => el("option", { value: n.nummer }, n.nummer + (n.name ? " – " + n.name : ""))));
  const gemerkt = anrufNebenGemerkt();
  if (d.nebenstellen.some((n) => n.nummer === gemerkt)) sel.value = gemerkt;
  $("anruf-anlage").textContent = d.eingerichtet ? "" : "Telefonanlage nicht eingerichtet.";
  sel.addEventListener("change", () => { anrufNebenMerken(sel.value); anrufVerbinden(); });
  document.addEventListener("visibilitychange", () => { if (document.hidden) anrufLeeren("hintergrund"); });
  anrufVerbinden();
}

function anrufVerbinden() {
  if (ANRUF.quelle) { ANRUF.quelle.close(); ANRUF.quelle = null; }
  const n = $("anruf-neben").value;
  anrufBand(null);
  if (!n) { anrufLeerText("wahl"); return; }
  if (!S.person) anrufLeerText("ruhe");
  ANRUF.quelle = new EventSource(API + "anruf_strom?n=" + encodeURIComponent(n));
  ANRUF.quelle.onmessage = (ev) => { try { anrufZustand(JSON.parse(ev.data)); } catch (_) { /* unvollständig */ } };
  ANRUF.quelle.onopen = () => { $("anruf-anlage").textContent = ""; };
  ANRUF.quelle.onerror = () => { $("anruf-anlage").textContent = "Verbindung zu johm unterbrochen – wird erneut versucht."; };
}

function anrufLeerText(art) {
  const p = $("anruf-leer");
  p.textContent = ANRUF_LEER[art] || "";
  p.hidden = !p.textContent || !!S.person;
}

function anrufLeeren(grund) {
  // J136 (7): im Hintergrund wird die Seite geleert – Sitzung beenden (Arbeitsspeicher von johm frei), Anzeige leer
  if (!S.person && !S.personen.length) { anrufLeerText(grund); return; }
  abmelden();
  S.person = null; S.personen = []; S.docs = []; S.akte = null; S.kartei = null; S.sel.clear();
  akteLeeren(); chatLeerenAnzeige(); zeigeAuswahl(); zeigePersonen();
  $("bereich").hidden = true;
  $("gewaehlt").textContent = "Noch keine Person gewählt.";
  $("anruf-wahl").hidden = true; anrufBand(null);
  termineLeeren();   // J140
  ANRUF.geleert = true;
  anrufLeerText(grund);
  sitzungAnlegen().catch(() => { /* beim nächsten Aufruf */ });
}

// ------------------------------------------------------------ J140: Termine der Person (Archiv-Seite und Anruf-Tab)

const TERMINE = { auswahl: null, gebucht: null, email: "", telefon: "" };

function terminZeile(t) {
  return el("li", {}, t.tag + " " + t.zeit + "–" + t.bis + " · " + (t.raster || "Termin") + " · " + t.behandler + (t.doppelt ? " · Doppeltermin" : "") + " ",
    t.link ? el("a", { href: t.link, target: "_blank", rel: "noopener", class: "dezent" }, "im Kalender") : "");
}

function termineLeeren() {
  $("termine").hidden = true; $("termine").replaceChildren();
  TERMINE.gebucht = null; TERMINE.email = ""; TERMINE.telefon = "";
}

async function termineLaden(p, nurListe) {
  // J140 (1), (13), (14): auf der Archiv-Seite wie im Anruf-Tab, im Kasten unter „Gewählt“
  const box = $("termine");
  box.hidden = false;
  // Die Liste steht oben in einem eigenen Teil; Suche, Buchung und Bestätigung darunter bleiben beim Neuladen stehen.
  let liste = box.querySelector(".termine-liste");
  if (!liste || !nurListe) { liste = el("div", { class: "termine-liste" }); box.replaceChildren(liste); }
  liste.replaceChildren(el("p", { class: "dezent" }, "Termine werden gesucht …"));
  let d;
  try { d = await rufen("termine_vorhandene", { patient: p.pid }); }
  catch (e) { if (S.person && S.person.pid === p.pid) liste.replaceChildren(el("p", { class: "fehler" }, "Termine: " + e.message), sucheKnopf(p)); return; }
  if (!S.person || S.person.pid !== p.pid) return;
  const teile = [el("h3", {}, "Termine in den nächsten " + d.monate + " Monaten")];
  if (d.sicher.length) teile.push(el("ul", {}, d.sicher.map(terminZeile)));
  else teile.push(el("p", {}, "Kein Termin in den nächsten " + d.monate + " Monaten" + (p.besuch ? " · letzter Besuch " + p.besuch : "") + "."));
  if (d.vielleicht.length) teile.push(el("p", { class: "vielleicht" }, "Vielleicht (nur der Nachname passt – bitte prüfen):"), el("ul", { class: "vielleicht" }, d.vielleicht.map(terminZeile)));
  TERMINE.email = d.email || "";
  TERMINE.telefon = d.telefon || "";
  if (!box.querySelector(".suche-termin")) teile.push(sucheKnopf(p));
  liste.replaceChildren(...teile);
}

function sucheKnopf(p) {
  return el("div", { class: "zeile" }, el("button", { type: "button", class: "gross-knopf", onclick: () => sucheZeigen(p) }, "Termin buchen"));
}

function vorbelegtesTelefon() {
  // J140 (2), (13): im Anruf-Tab die Nummer des Anrufs, sonst die aus dem Spiegel (Mobil vor Festnetz)
  const ruf = ANRUF.an && ANRUF.letzt && ANRUF.letzt.zustand !== "ruhe" ? ANRUF.letzt.nummer || "" : "";
  return ruf || TERMINE.telefon || "";
}

async function sucheZeigen(p) {
  const box = $("termine");
  if (!TERMINE.auswahl) {
    try { TERMINE.auswahl = await rufen("termine_auswahl", {}); } catch (e) { box.append(el("p", { class: "fehler" }, e.message)); return; }
  }
  const A = TERMINE.auswahl;
  // J140 (10): Terminart und Tage wie in johm Mail; Ärztin und Tageszeit filtert die Wochenansicht
  const art = el("select", { "aria-label": "Terminart" }, el("option", { value: "" }, "alle Arten"), A.arten.map((a) => el("option", { value: a.key }, a.label)));
  const tage = el("input", { type: "number", min: "1", max: String(A.tage_max), value: String(A.tage), "aria-label": "Tage", class: "tage" });
  const doppelt = el("input", { type: "checkbox" });
  const grund = el("input", { type: "text", maxlength: "60", placeholder: "z. B. Zusatzuntersuchung", "aria-label": "Grund des Doppeltermins (in den Kalender)" });
  const grundFeld = el("label", { title: "Steht im Kalender in beiden Hälften: „…; Grund · Doppeltermin 1/2“ und „2/2“", hidden: true }, "Grund: ", grund);
  doppelt.addEventListener("change", () => { grundFeld.hidden = !doppelt.checked; plaetzeSuchen(); });
  const ergebnis = el("div", { class: "ergebnis" });
  const form = el("div", { class: "suche-termin" },
    el("div", { class: "zeile" }, el("strong", {}, "Termin buchen für " + p.nachname + ", " + p.vorname), art,
      el("label", {}, "Tage ", tage), el("button", { type: "button", onclick: () => plaetzeSuchen() }, "Suchen")),
    el("div", { class: "zeile doublerow" }, el("label", { title: "Zwei Plätze direkt hintereinander beim selben Behandler" }, doppelt, " Doppeltermin"), grundFeld),
    ergebnis);
  art.addEventListener("change", () => plaetzeSuchen());
  async function plaetzeSuchen() {
    ergebnis.replaceChildren(el("p", { class: "dezent" }, "Freie Plätze werden gesucht …"));
    let d;
    try { d = await rufen("termine_plaetze", { art: art.value, tage: +tage.value, doppelt: doppelt.checked }); }
    catch (e) { ergebnis.replaceChildren(el("p", { class: "fehler" }, e.message)); return; }
    if (!d.plaetze.length) { ergebnis.replaceChildren(el("p", {}, doppelt.checked ? "Kein Doppeltermin frei im Zeitraum." : "Kein freier Platz im Zeitraum.")); return; }
    const knoepfe = new Map();
    const buchen = el("div", { class: "buchen" });
    const waehlePlatz = (x) => {
      for (const [id, liste] of knoepfe) for (const k of liste) k.setAttribute("aria-pressed", String(id === x.id));
      buchenZeigen(p, x, () => (doppelt.checked ? grund.value : ""), buchen);
    };
    const chip = (x, text) => {
      const b = el("button", { type: "button", "aria-pressed": "false", onclick: () => waehlePlatz(x),
        title: x.label + (x.raster && !x.label.includes(x.raster) ? " · " + x.raster : "") + (x.minutes ? " (" + x.minutes + " Min)" : "") }, text);
      if (/^(#[0-9a-fA-F]{3,8}|[a-zA-Z]{3,20})$/.test(x.color || "")) b.style.borderLeft = "5px solid " + x.color;   // J29, über das CSSOM
      if (!knoepfe.has(x.id)) knoepfe.set(x.id, []);
      knoepfe.get(x.id).push(b);
      return b;
    };
    // J20: oben die frühesten Plätze, einer je Tag
    const beste = [];
    for (const x of d.plaetze) { if (!beste.some((o) => o.date === x.date)) beste.push(x); if (beste.length === 3) break; }
    const ansicht = Wochen.bauen(d.plaetze, chip, []);
    ergebnis.replaceChildren(el("p", { class: "hint" }, "Nächste freie Termine"),
      el("div", { class: "slots" }, beste.map((x) => chip(x, x.label + (x.minutes ? " (" + x.minutes + " Min)" : "")))),
      ansicht.leiste, ansicht.wochen, buchen);
  }
  box.querySelector(".suche-termin")?.remove();
  box.querySelectorAll(".termine-liste .zeile").forEach((z) => z.remove());   // der Knopf hat seine Arbeit getan
  box.append(form);
  plaetzeSuchen();
}

function buchenZeigen(p, x, grund, ziel) {
  // J140 (11): Platz gewählt – Telefon, E-Mail und der Button „Termin buchen“
  const tel = el("input", { type: "tel", value: vorbelegtesTelefon(), "aria-label": "Telefon", placeholder: "Telefon" });
  const mail = el("input", { type: "email", value: TERMINE.email || "", "aria-label": "E-Mail", placeholder: "E-Mail" });
  const meldung = el("p", {});
  const knopf = el("button", { type: "button", class: "gross-knopf" }, "Termin buchen");
  const teil = el("div", { class: "buchen-teil" },
    el("div", { class: "zeile" }, el("strong", {}, x.label), " für " + p.nachname + ", " + p.vorname),
    el("div", { class: "zeile" }, el("label", {}, "Telefon ", tel), el("label", {}, "E-Mail ", mail), knopf), meldung);
  knopf.addEventListener("click", async function terminBuchen() {
    knopf.disabled = true; meldung.className = ""; meldung.textContent = "Wird gebucht …";
    let d;
    try { d = await rufen("termine_buchen", { patient: p.pid, id: x.id, start: x.start, telefon: tel.value, email: mail.value, grund: grund() }); }
    catch (e) { meldung.className = "fehler"; meldung.textContent = e.message; knopf.disabled = false; return; }
    TERMINE.gebucht = d;
    meldung.className = "ok"; meldung.textContent = "Gebucht: " + d.text + ".";
    knopf.hidden = true;
    teil.append(bestaetigungZeigen(d));
    termineLaden(p, true);
  });
  ziel.replaceChildren(teil);
}

function bestaetigungZeigen(d) {
  const an = el("input", { type: "email", value: d.email || "", "aria-label": "Bestätigung an" });
  const meldung = el("p", {});
  const knopf = el("button", { type: "button" }, "Bestätigung senden");
  knopf.addEventListener("click", async function bestaetigungSenden() {
    if (!an.value.trim()) { meldung.className = "fehler"; meldung.textContent = "Keine Mailadresse – Bestätigung mündlich."; return; }
    knopf.disabled = true;
    try { const r = await rufen("termine_bestaetigen", { code: d.code, an: an.value.trim() }); meldung.className = "ok"; meldung.textContent = r.hinweis; }
    catch (e) { meldung.className = "fehler"; meldung.textContent = e.message; knopf.disabled = false; }
  });
  return el("div", { class: "zeile" }, d.email ? "Bestätigung per Mail (mit Absage-Link und Kalenderdatei) an" : "Keine Mailadresse im Spiegel – Bestätigung mündlich, oder Adresse eintragen:", an, knopf, meldung);
}

function anrufBand(d, text) {
  const b = $("anruf-band");
  if (!d) { b.hidden = true; b.replaceChildren(); return; }
  b.className = "anruf-band " + d;
  b.replaceChildren(...text);
  b.hidden = false;
}

function anrufPerson(p) { return p.nachname + ", " + p.vorname + (p.geb ? " *" + p.geb : ""); }

function anrufZustand(d) {
  $("anruf-anlage").textContent = d.anlage ? "Telefonanlage verbunden" : "Telefonanlage nicht verbunden";
  const z = d.zustand, pers = d.personen || [], nr = d.nummer || "Nummer unterdrückt";
  // 0.10.140: neu ist ein Zustand an seiner laufenden Nummer – die Zeit hat nur Sekunden; Klingeln und Annehmen in
  // derselben Sekunde galten sonst als derselbe Zustand, und die Person wurde nie gewählt.
  const neu = !ANRUF.letzt || ANRUF.letzt.folge !== d.folge || ANRUF.letzt.zustand !== d.zustand;
  ANRUF.letzt = d;
  if (z === "klingelt") {
    anrufBand("klingelt", [el("strong", {}, "Anruf klingelt"), el("span", {}, "Akte wird vorbereitet – sie erscheint an dem Platz, der abnimmt")]);
    if (!S.person) anrufLeerText("ruhe");
    return;
  }
  if (z === "gespraech" || z === "aufgelegt") {
    const seit = (d.seit || "").slice(11, 16);
    anrufBand(z === "gespraech" ? "gespraech" : "aufgelegt", [
      el("strong", {}, z === "gespraech" ? "Im Gespräch" : "Aufgelegt"),
      el("span", { class: "anruf-name" }, pers.length === 1 ? anrufPerson(pers[0]) : pers.length > 1 ? pers.length + " Personen mit dieser Nummer" : "Nummer nicht im Spiegel"),
      el("span", { class: "anruf-nummer" }, nr),
      el("span", { class: "rechts" }, z === "gespraech" ? "seit " + seit + " · angenommen an " + d.nebenstelle : "Akte bleibt bis zum nächsten Anruf")]);
    if (z === "gespraech" && neu) {
      ANRUF.geleert = false;
      const w = $("anruf-wahl");
      w.hidden = pers.length < 2;
      w.replaceChildren(...(pers.length > 1 ? pers.map((p) => el("div", { class: "anruf-person" },
        el("strong", {}, anrufPerson(p)), el("span", { class: "dezent" }, p.besuch ? "letzter Besuch " + p.besuch : ""),
        el("button", { type: "button", onclick: () => { w.hidden = true; waehlen(p); ansichtSetzen("akte"); } }, "Akte öffnen"))) : []));
      if (pers.length === 1) { $("anruf-leer").hidden = true; waehlen(pers[0]); ansichtSetzen("akte"); }
      else { $("anruf-leer").hidden = true; if (!pers.length) $("q").focus(); }
    }
    return;
  }
  anrufBand(null);
  if (!S.person) anrufLeerText(ANRUF.geleert ? "hintergrund" : "ruhe");
}

// ------------------------------------------------------------ Tastatur auf der Seite (J127 (38 k))

function kachelFokus(schritt, zeilenweise) {
  const karten = [...document.querySelectorAll("#docs article.doc")];
  if (!karten.length) return;
  let i = karten.indexOf(document.activeElement);
  if (zeilenweise && i >= 0) {
    const oben = karten[0].offsetTop;
    const spalten = Math.max(1, karten.filter((k) => k.offsetTop === oben).length);
    i += schritt * spalten;
  } else i += schritt;
  karten[Math.min(Math.max(i < 0 && document.activeElement === document.body ? 0 : i, 0), karten.length - 1)].focus();
}

// ------------------------------------------------------------ Auswahl zum Versand (J127 (13), (14))

function umschalten(d) {
  if (S.sel.has(d.schluessel)) S.sel.delete(d.schluessel); else S.sel.set(d.schluessel, d);
  zeigeAuswahl();
  const k = S.karten.get(d.schluessel);
  if (k) kachelZustand(k, d);          // (38 a): nur diese Kachel
}

function zeigeAuswahl() {
  $("selzahl").textContent = S.sel.size;
  $("versenden").disabled = !S.sel.size || !S.person;   // J130 (1)
  $("selleeren").hidden = !S.sel.size;      // J127 (44)
  const box = $("auswahl");
  box.replaceChildren();
  if (!S.sel.size) { box.append(el("small", {}, "Noch nichts ausgewählt – Haken an den Kacheln setzen.")); return; }
  for (const d of S.sel.values()) {
    box.append(el("span", { class: "chip" }, d.datum_text + " · " + d.art + " · " + titel(d) + " · " + d.dateien.length + " Datei" + (d.dateien.length > 1 ? "en" : ""),
      el("button", { type: "button", "aria-label": "Aus der Auswahl entfernen", onclick: () => umschalten(d) }, "×")));
  }
}

function alleWaehlen(liste) {
  // (38 i): von doppelten Ablagen nur eine
  for (const d of liste) if (!S.dubletten.has(d.schluessel)) S.sel.set(d.schluessel, d);
  zeigeAuswahl(); zeigeDocs();
}

// ------------------------------------------------------------ Versenden (J130)

function datumZeit(iso) {
  if (!iso) return "";
  const t = new Date(iso);
  return Number.isNaN(t.getTime()) ? "" : t.toLocaleString("de-DE", { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

function versandOeffnen() {
  if (!S.sel.size || !S.person) return;
  const p = S.person;
  $("vd-frage").hidden = false; $("vd-ergebnis").hidden = true;
  $("vd-link").textContent = ""; $("vd-code").textContent = ""; $("vd-pdfpw").textContent = ""; $("vd-teile").replaceChildren();
  $("vd-gesehen").checked = false; $("vd-los").disabled = true; $("vd-status").textContent = "";
  const liste = $("vd-liste");
  S.vdZuordnung = new Map(); S.vdZoNr = (S.vdZoNr || 0) + 1;   // J130 (35): Ergebnis der freiwilligen Prüfung je Dokument
  $("vd-zuordnung").disabled = false; $("vd-zo-status").textContent = "freiwillig – Versenden geht auch ohne";
  liste.replaceChildren(el("li", {}, el("strong", {}, p.nachname + ", " + p.vorname + (p.geb ? " *" + p.geb : ""))));
  const auswahl = [...S.sel.values()];
  for (const d of auswahl) liste.append(versandZeile(d, el("li", { "data-schluessel": d.schluessel },
    d.datum_text + " · " + d.art + " · " + titel(d) + " · " + d.dateien.length + " Datei" + (d.dateien.length > 1 ? "en" : "") + " · ",
    // J130 (41): Vorschau über dem Dialog, Blättern durch die Auswahl, nichts geht verloren
    el("button", { type: "button", class: "vd-ansehen", onclick: () => gross(d, false, auswahl, true) }, "ansehen"),
    el("span", { class: "vd-zo" }))));
  $("versand-dlg").showModal();
  versandPruefen();
}

// J130 (23), (27): vor dem Bereitstellen in PDF/A umwandeln; was nicht geht, wird genannt und nicht versendet.
// J130 (44): Überfahren einer Zeile im Versand-Dialog zeigt die erste Seite groß neben dem Dialog (wie J127 (47))
function versandZeile(d, li) {
  const erste = d.dateien[0];
  if (erste && !S.archivFehler.has(erste.kennung)) lupeAnbinden(li, erste.kennung, $("versand-dlg"));
  return li;
}

function versandKennungen() {
  const aktuell = new Map(S.docs.map((x) => [x.schluessel, x]));
  // J130 (38): „passt nicht“ bleibt draußen, außer die MFA hakt „trotzdem mitschicken“ an
  return [...S.sel.values()].filter((d) => { const z = S.vdZuordnung && S.vdZuordnung.get(d.schluessel); return !z || z.ergebnis !== "passt_nicht" || z.trotzdem; })
    .flatMap((d) => (aktuell.get(d.schluessel) || d).dateien.map((f) => f.kennung));
}

// ------------------------------------------------------------ J130 (35)–(40): Zuordnung prüfen (freiwillig)

function zuordnungZeigen(d) {
  const li = document.querySelector('#vd-liste li[data-schluessel="' + CSS.escape(d.schluessel) + '"]');
  const z = S.vdZuordnung.get(d.schluessel);
  if (!li || !z) return;
  const platz = li.querySelector(".vd-zo");
  li.classList.remove("zo-passt", "zo-nicht", "zo-keine");
  if (z.laeuft) { platz.replaceChildren(" · wird geprüft …"); return; }
  if (z.fehler) { platz.replaceChildren(" · Prüfung nicht möglich: " + z.fehler); return; }
  if (z.ergebnis === "passt") { li.classList.add("zo-passt"); platz.replaceChildren(" · ✓ passt zur Person"); return; }
  if (z.ergebnis === "keine") { li.classList.add("zo-keine");
    platz.replaceChildren(" · keine Person lesbar" + (z.stufe === "lesen_fehlgeschlagen" ? " (Lesen fehlgeschlagen)" : "")); return; }
  li.classList.add("zo-nicht");
  const g = z.gelesen || {};
  const haken = el("input", { type: "checkbox", onchange: (e) => { z.trotzdem = e.target.checked; versandPruefen(); } });
  haken.checked = !!z.trotzdem;
  platz.replaceChildren(" · ✗ andere Person gelesen: ", el("strong", {}, (g.name || "?") + (g.geburtsdatum ? " *" + g.geburtsdatum : "")),
    " – nicht im Paket ", el("label", { class: "vd-trotzdem" }, haken, " trotzdem mitschicken"));
}

async function zuordnungPruefen() {
  const nr = (S.vdZoNr = (S.vdZoNr || 0) + 1), p = S.person;
  const aktuell = new Map(S.docs.map((x) => [x.schluessel, x]));
  const docs = [...S.sel.values()];
  $("vd-zuordnung").disabled = true;
  let i = 0;
  for (const d of docs) {
    if (nr !== S.vdZoNr || S.person !== p || !$("versand-dlg").open) return;
    i++;
    $("vd-zo-status").textContent = "Dokument " + i + " von " + docs.length + " wird gelesen …";
    S.vdZuordnung.set(d.schluessel, { laeuft: true });
    zuordnungZeigen(d);
    let z;
    try {
      const r = await rufen("versand_zuordnung", { patient: p.pid, dateien: (aktuell.get(d.schluessel) || d).dateien.map((f) => f.kennung) });
      z = (r.dokumente || [])[0] || { ergebnis: "keine" };
    } catch (e) { z = { fehler: e.message }; }
    if (nr !== S.vdZoNr || !$("versand-dlg").open) return;
    S.vdZuordnung.set(d.schluessel, z);
    zuordnungZeigen(d);
  }
  const alle = [...S.vdZuordnung.values()];
  const zahl = (k) => alle.filter((z) => z.ergebnis === k).length;
  $("vd-zo-status").textContent = "Geprüft: " + zahl("passt") + " passt, " + zahl("passt_nicht") + " andere Person, " + zahl("keine") + " keine Person lesbar.";
  $("vd-zuordnung").disabled = false;
  versandPruefen();
}

function fehltListe(box, fehlen, satz) {
  box.replaceChildren();
  if (!fehlen || !fehlen.length) { box.hidden = true; return; }
  box.hidden = false;
  box.append(el("p", { class: "warn" }, satz),
    el("ul", {}, fehlen.map((f) => el("li", {}, [f.datum, f.art, f.beschreibung].filter(Boolean).join(" · ")))));
}

async function versandPruefen() {
  const box = $("vd-pruefung"), nr = (S.vdNr = (S.vdNr || 0) + 1);
  S.vdBereit = false; box.hidden = false;
  box.replaceChildren(el("p", { class: "status" }, "Dokumente werden in PDF/A umgewandelt …"));
  let r;
  try { r = await rufen("versand_pruefen", { patient: S.person.pid, dateien: versandKennungen() }); }
  catch (e) { if (nr === S.vdNr) box.replaceChildren(el("p", { class: "warn" }, e.message)); return; }
  if (nr !== S.vdNr) return;
  const n = r.dokumente, m = r.fehlen.length;
  fehltListe(box, r.fehlen, m + (m > 1 ? " Dokumente lassen" : " Dokument lässt") + " sich nicht in PDF/A umwandeln und "
    + (m > 1 ? "werden" : "wird") + " nicht versendet:");
  box.hidden = false;
  box.prepend(el("p", { class: n ? "dezent" : "warn" }, n ? n + (n > 1 ? " Dokumente" : " Dokument") + " als PDF/A bereit."
    : "Keines der Dokumente lässt sich umwandeln; es kann nichts bereitgestellt werden."));
  S.vdBereit = n > 0;
  $("vd-los").disabled = !(S.vdBereit && $("vd-gesehen").checked);
}

async function versandLos() {
  const ks = versandKennungen();
  $("vd-los").disabled = true; $("vd-status").textContent = "Paket wird gepackt und hochgeladen …";
  try {
    const r = await rufen("versenden", { patient: S.person.pid, dateien: ks, gesehen: $("vd-gesehen").checked });
    ergebnisZeigen(r, r.dateien + (r.dateien > 1 ? " Dokumente" : " Dokument") + " in "
      + (r.teile > 1 ? r.teile + " PDF-Teilen" : "einer PDF") + " · Vorgang " + r.vorgang + " · ");
    const m = (r.fehlen || []).length;
    fehltListe($("vd-fehlt"), r.fehlen, "Nicht im Paket, weil nicht umwandelbar (" + m + "):");
    paketeLaden();
  } catch (e) {
    $("vd-status").textContent = e.message; $("vd-los").disabled = !(S.vdBereit && $("vd-gesehen").checked);
  }
}

function ergebnisZeigen(r, vorne) {
  $("vd-frage").hidden = true; $("vd-ergebnis").hidden = false;
  $("vd-link").textContent = r.link; $("vd-code").textContent = r.code;
  // versand V17a: das Passwort der PDF gibt es nur jetzt; bei „Code erneut anzeigen“ fehlt es
  $("vd-pdfpw").textContent = r.pdf_passwort || "– nicht mehr anzeigbar –";
  $("vd-pdfpw-kopie").disabled = !r.pdf_passwort;
  const links = r.links || [r.link];
  $("vd-teile").hidden = links.length < 2;
  $("vd-teile").replaceChildren(...(links.length > 1 ? links.map((l, i) => el("li", {}, "Teil " + (i + 1) + " von " + links.length + ": ", el("code", {}, l))) : []));
  $("vd-link").parentElement.hidden = links.length > 1;
  $("vd-bis").textContent = (vorne || "") + "abholbar bis " + datumZeit(r.bis);
  S.vdGriff = r.griff || "";
  mailVorschlag();
}

// ------------------------------------------------------------ J131: Link per Mail, Abholschein

async function mailVorschlag() {
  const nr = (S.vdMailNr = (S.vdMailNr || 0) + 1);
  $("vd-an").value = ""; $("vd-mail").disabled = true; $("vd-mail-status").textContent = ""; S.vdKartei = "";
  if (!S.vdGriff) return;
  let v;
  try { v = await rufen("versand_mail_vorschlag", { patient: S.person.pid, griff: S.vdGriff }); }
  catch (e) { if (nr === S.vdMailNr) $("vd-mail-status").textContent = e.message; return; }
  if (nr !== S.vdMailNr) return;
  $("vd-an").value = v.an || ""; S.vdKartei = v.kartei || ""; S.vdAbsender = v.absender || "";
  anPruefen();
}

function anPruefen() {
  const an = $("vd-an").value.trim();
  $("vd-mail").disabled = !S.vdAbsender || !an;
  const teile = [S.vdAbsender ? "Absender: " + S.vdAbsender : "Kein Postfach freigegeben – nur Drucken möglich."];
  if (an && S.vdKartei && an.toLowerCase() !== S.vdKartei.toLowerCase()) teile.push("Nicht die Adresse aus der Kartei.");
  if (an && !S.vdKartei) teile.push("In der Kartei steht keine Mailadresse.");
  $("vd-mail-status").textContent = teile.join(" · ");
}

async function linkMailen() {
  $("vd-mail").disabled = true; $("vd-mail-status").textContent = "Mail wird gesendet …";
  try {
    const r = await rufen("versand_mail", { patient: S.person.pid, griff: S.vdGriff, an: $("vd-an").value.trim() });
    $("vd-mail-status").textContent = r.hinweis;
  } catch (e) { $("vd-mail-status").textContent = e.message; $("vd-mail").disabled = false; }
}

function scheinLeeren() { $("schein").replaceChildren(); document.body.classList.remove("druck"); }

async function drucken() {
  let r;
  try { r = await rufen("abholschein", { patient: S.person.pid, griff: S.vdGriff }); }
  catch (e) { $("vd-mail-status").textContent = e.message; return; }
  const qr = r.qr ? document.importNode(new DOMParser().parseFromString(r.qr, "image/svg+xml").documentElement, true) : null;
  const schein = $("schein");
  schein.replaceChildren(
    r.kopf && r.kopf.length ? el("div", { class: "sk-kopf" }, r.kopf.map((z) => el("div", {}, z))) : "",
    el("p", { class: "sk-text" }, r.text),
    el("div", { class: "sk-abholung" }, [qr || el("p", {}, "QR-Code nicht verfügbar"),
      el("div", {}, [el("div", {}, "Link:"), el("div", { class: "sk-link" }, r.link), el("div", {}, "Ihr persönlicher Code:"),
        el("div", { class: "sk-code" }, r.code), el("div", {}, "abholbar bis " + r.bis)])]));
  document.body.classList.add("druck");
  window.print();
  setTimeout(scheinLeeren, 1000);           // auch wenn „afterprint“ ausbleibt: der Code bleibt nicht im Dokument
}

async function kopieren(id, knopf) {
  try { await navigator.clipboard.writeText($(id).textContent); knopf.textContent = "Kopiert"; setTimeout(() => { knopf.textContent = "Kopieren"; }, 1500); }
  catch (_) { knopf.textContent = "Bitte markieren und kopieren"; }
}

async function paketeLaden() {
  const box = $("pakete"), p = S.person;
  if (!p) return;
  let r;
  try { r = await rufen("pakete", { patient: p.pid }); } catch (_) { box.hidden = true; return; }
  if (S.person !== p) return;
  box.replaceChildren();
  box.hidden = !r.eingerichtet || !r.pakete.length;
  if (box.hidden) return;
  box.append(el("strong", {}, "Gültige Pakete dieser Person (" + r.pakete.length + "): "));
  for (const x of r.pakete) {
    box.append(el("span", { class: "chip" }, "bereitgestellt " + datumZeit(x.angelegt) + " · bis " + datumZeit(x.bis),
      el("button", { type: "button", class: "umriss", onclick: () => paketZeigen(x.griff) }, "Link und Code anzeigen")));
  }
}

async function paketZeigen(griff) {
  try {
    const r = await rufen("paket", { patient: S.person.pid, griff });
    ergebnisZeigen({ ...r, griff }, "");
    $("versand-dlg").showModal();
  } catch (e) { status(e.message); paketeLaden(); }
}

// ------------------------------------------------------------ J132: Chat mit John über die Dokumente der Person

// [D3 S2], [D3], J133: [K12], J143 (6): [RL Mu-RL § 2 Abs. 8], [Praxis: Seite], [SS-02] als Link auf die Seite
const BELEG = new RegExp("\\[(?:D(\\d+)(?:\\s*,?\\s*S\\.?\\s*(\\d+))?|K(\\d+)|(RL [^\\]\\n]+|Praxis: [^\\]\\n]+|[A-Z]{1,4}-\\d{1,3}))\\]", "g");

function wissenLink(b) {
  // J143 (6): nur Links, die der Server für diese Antwort geliefert hat; ein gekürzter Beleg trifft seinen Abschnitt
  const w = S.wissen || {}, n = (x) => x.replace(/\s+/g, " ").trim().toLowerCase(), k = n(b);
  for (const [beleg, url] of Object.entries(w)) {
    const g = n(beleg);
    if (g === k || g.startsWith(k) || k.startsWith(g)) return /^https:\/\//.test(url) ? url : "";
  }
  return "";
}

function chatAuf(auf) {
  const an = auf === undefined ? $("chat").hidden : auf;
  $("chat").hidden = !an || !S.person;
  $("chat-auf").setAttribute("aria-expanded", String(!$("chat").hidden));
  if (!$("chat").hidden) { $("chat").scrollIntoView({ block: "nearest" }); $("chat-frage").focus({ preventScroll: true }); karteiLaden(); }
}

// J133: Kartei der Person aus dem Spiegel – Stand über dem Chat, Belege [K<n>] öffnen den Eintrag in einem Fenster.
function karteiZeile(hinweis) {
  const k = S.kartei, z = $("chat-kartei"), h = $("chat-kartei-hinweis");
  if (hinweis !== undefined) { h.textContent = hinweis || ""; h.hidden = !hinweis; }
  if (!k) { z.textContent = ""; return; }
  if (k.laedt) { z.textContent = "Kartei wird geladen …"; return; }
  if (k.fehlt) { z.textContent = ""; h.textContent = k.fehlt; h.hidden = false; return; }
  z.textContent = "Kartei: " + (k.stand ? "Stand " + k.stand + " · " : "") + k.anzahl + (k.anzahl === 1 ? " Eintrag" : " Einträge");
  if (k.alt) { h.textContent = "Kartei-Stand " + k.stand + " ist älter als zwei Tage."; h.hidden = false; }
}

async function karteiLaden() {
  if (!S.person || $("chat").hidden || (S.kartei && S.kartei.pid === S.person.pid)) return;
  const pid = S.person.pid;
  S.kartei = { pid, laedt: true, titel: {} }; karteiZeile("");
  try {
    await listeAbwarten(pid);
    const d = await rufen("kartei", { patient: pid });
    if (S.person && S.person.pid === pid) { S.kartei = { pid, ...d }; karteiZeile(); }
  } catch (e) {
    if (S.person && S.person.pid === pid) { S.kartei = null; karteiZeile(e.message); }
  }
}

async function karteiZeigen(k) {
  if (!S.person) return;
  $("kartei-kopf").textContent = "K" + k; $("kartei-text").textContent = "Eintrag wird geladen …";
  $("kartei-dlg").showModal();
  try {
    const e = await rufen("kartei_eintrag", { patient: S.person.pid, k });
    $("kartei-kopf").textContent = "K" + e.k + " · " + e.datum + " · " + e.art + (e.arzt ? " · " + e.arzt : "");
    $("kartei-text").textContent = e.text || "(ohne Text)";
  } catch (err) { $("kartei-text").textContent = err.message; }
}

function chatLeerenAnzeige() { $("chat-verlauf").replaceChildren(); $("chat-erkennung").hidden = true; S.chatNr = (S.chatNr || 0) + 1; }

function belegUrl(q, seite) {
  const [erste, ...weitere] = q.dateien;
  return mitSitzung(API + "datei/" + erste + "?anzeige=1" + (weitere.length ? "&alle=" + weitere.join(",") : "")) + (seite ? "#page=" + seite : "");
}

function belegTeile(text, quellen) {
  // Belege [D3 S2], [K12] als Knöpfe bzw. Links, der Rest als Text
  const teile = [];
  let rest = 0, m;
  BELEG.lastIndex = 0;
  while ((m = BELEG.exec(text))) {
    teile.push(text.slice(rest, m.index));
    if (m[4]) {
      const url = wissenLink(m[4]);
      teile.push(url ? el("a", { class: "beleg", href: url, target: "_blank", rel: "noopener", title: "Seite in der Nextcloud öffnen" }, m[4]) : m[0]);
      rest = BELEG.lastIndex;
      continue;
    }
    if (m[3]) {
      const k = Number(m[3]), t = (S.kartei && S.kartei.titel && S.kartei.titel[m[3]]) || "";
      teile.push(el("button", { type: "button", class: "beleg", title: t ? "Kartei-Eintrag " + t : "Kartei-Eintrag", onclick: () => karteiZeigen(k) },
        "K" + m[3] + (t ? " · " + t : "")));
      rest = BELEG.lastIndex;
      continue;
    }
    const q = quellen[m[1]];
    teile.push(q ? el("a", { class: "beleg", href: belegUrl(q, m[2]), target: "_blank", rel: "noopener", title: q.titel + (m[2] ? " · Seite " + m[2] : "") },
      "D" + m[1] + (m[2] ? " S" + m[2] : "")) : m[0]);
    rest = BELEG.lastIndex;
  }
  teile.push(text.slice(rest));
  return teile.filter((x) => x !== "");
}

function chatInline(text, quellen) {
  // J132 Nachtrag 2026-12-08 20:17: **fett**, `Code` – nur als Elemente, nie als Markup
  const teile = [];
  const re = /\*\*([^*\n]+?)\*\*|`([^`\n]+)`/g;
  let rest = 0, m;
  while ((m = re.exec(text))) {
    teile.push(...belegTeile(text.slice(rest, m.index), quellen));
    teile.push(m[1] !== undefined ? el("strong", {}, ...belegTeile(m[1], quellen)) : el("code", {}, m[2]));
    rest = re.lastIndex;
  }
  teile.push(...belegTeile(text.slice(rest), quellen));
  return teile;
}

function chatText(box, text, quellen) {
  // J132 Nachtrag 2026-12-08 20:17: Antworten des Modells sind Markdown – Absätze, Listen, Überschriften, fett
  const bloecke = [];
  let absatz = [], liste = null;
  const absatzEnde = () => {
    if (!absatz.length) return;
    const p = el("p", {});
    absatz.forEach((z, i) => { if (i) p.append(el("br")); p.append(...chatInline(z, quellen)); });
    bloecke.push(p); absatz = [];
  };
  for (const roh of text.replace(/\r/g, "").split("\n")) {
    const zeile = roh.replace(/\s+$/, "");
    const punkt = /^(\s*)(?:[*+-]|(\d+)[.)])\s+(.*)$/.exec(zeile);
    const kopf = /^\s*#{1,6}\s+(.*)$/.exec(zeile);
    if (punkt) {
      absatzEnde();
      const art = punkt[2] ? "ol" : "ul";
      if (!liste || liste.tagName.toLowerCase() !== art) { liste = el(art, {}); bloecke.push(liste); }
      liste.append(el("li", { class: punkt[1].length >= 2 ? "tiefer" : "" }, ...chatInline(punkt[3], quellen)));
      continue;
    }
    if (kopf) { absatzEnde(); liste = null; bloecke.push(el("p", { class: "chat-kopfzeile" }, el("strong", {}, ...chatInline(kopf[1], quellen)))); continue; }
    if (!zeile.trim()) { absatzEnde(); liste = null; continue; }
    if (liste && /^\s{2,}\S/.test(roh) && liste.lastChild) { liste.lastChild.append(" ", ...chatInline(zeile.trim(), quellen)); continue; }
    liste = null;
    absatz.push(zeile);
  }
  absatzEnde();
  box.classList.add("md");
  box.replaceChildren(...bloecke);
}

async function chatAnfrage(frage, nochmal) {
  const r = await fetch(API + "chat", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sitzung: S.sid, patient: S.person.pid, frage }) });
  if (r.status === 410 && !nochmal) { await sitzungAnlegen(); return chatAnfrage(frage, true); }
  if (!r.ok) {
    let d = null; try { d = await r.json(); } catch (_) { d = null; }
    throw new Error((d && d.fehler) || ("Fehler " + r.status));
  }
  return r;
}

async function chatSenden(ev) {
  if (ev) ev.preventDefault();
  const frage = $("chat-frage").value.trim();
  if (!frage || !S.person || S.chatLaeuft) return;
  const nr = S.chatNr = (S.chatNr || 0) + 1;
  S.chatLaeuft = true; $("chat-los").disabled = true;
  const verlauf = $("chat-verlauf");
  verlauf.append(el("div", { class: "chat-frage-bl" }, frage));
  const text = el("div", {}, "John liest die Akte …");
  const antwort = el("div", { class: "chat-antwort" }, text);
  verlauf.append(antwort); verlauf.scrollTop = verlauf.scrollHeight;
  $("chat-frage").value = "";
  let roh = "", quellen = {};
  try {
    const r = await chatAnfrage(frage);
    const leser = r.body.getReader(), dek = new TextDecoder();
    let puffer = "";
    for (;;) {
      const { value, done } = await leser.read();
      if (done || nr !== S.chatNr) break;
      puffer += dek.decode(value, { stream: true });
      let i;
      while ((i = puffer.indexOf("\n")) >= 0) {
        const zeile = puffer.slice(0, i).trim(); puffer = puffer.slice(i + 1);
        if (!zeile) continue;
        const d = JSON.parse(zeile);
        if (d.art === "start") {
          quellen = d.quellen || {}; $("chat-erkennung").hidden = !d.erkennung; S.wissen = d.wissen || {};
          if (d.kartei && d.kartei.hinweis) karteiZeile(d.kartei.hinweis);
        }
        else if (d.art === "text") { roh += d.t; chatText(text, roh, quellen); verlauf.scrollTop = verlauf.scrollHeight; }
        else if (d.art === "fehler") { roh += (roh ? "\n\n" : "") + d.text; chatText(text, roh, quellen); }
      }
    }
    if (!roh && nr === S.chatNr) text.textContent = "Keine Antwort erhalten.";
    if (roh) antwort.append(el("div", { class: "chat-aktion" },
      el("button", { type: "button", class: "leise", onclick: (e) => kopierenText(roh.replace(BELEG, "").replace(/\*\*/g, "").replace(/^(\s*)[*+]\s+/gm, "$1- ").replace(/[ \t]+\n/g, "\n"), e.target) }, "Kopieren")));
  } catch (e) {
    if (nr === S.chatNr) text.textContent = e.message;
  } finally {
    S.chatLaeuft = false; $("chat-los").disabled = false;
  }
}

async function kopierenText(text, knopf) {
  try { await navigator.clipboard.writeText(text); knopf.textContent = "Kopiert"; setTimeout(() => { knopf.textContent = "Kopieren"; }, 1500); }
  catch (_) { knopf.textContent = "Bitte markieren und kopieren"; }
}

async function chatVerlaufLeeren() {
  chatLeerenAnzeige();
  if (S.person) { try { await rufen("chat_leeren", { patient: S.person.pid }); } catch (_) { /* Sitzung weg: nichts zu leeren */ } }
}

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
    S.chipArten.clear(); zeigeChips();     // (43 c)
    if (S.person) laden(); else filterMarkieren();
  });
  $("selseite").addEventListener("click", () => alleWaehlen(aktuelleSeite()));
  $("selalle").addEventListener("click", () => alleWaehlen(S.docs));
  const auswahlLeeren = () => { S.sel.clear(); zeigeAuswahl(); zeigeDocs(); };
  $("selkeine").addEventListener("click", auswahlLeeren);
  $("selleeren").addEventListener("click", auswahlLeeren);   // (44): dasselbe, oben im Kasten
  for (const b of document.querySelectorAll("#ansicht button")) b.addEventListener("click", () => ansichtSetzen(b.dataset.ansicht));
  $("akte-aufheben").addEventListener("click", () => akteFiltern(null, null));      // J135
  for (const id of ["akte-zeit", "docs"]) $(id).addEventListener("scroll", lupeWeg, { passive: true });   // J138: Lupe im Kasten
  let weiterTakt = 0;
  const weiterSpaeter = () => { if (!weiterTakt) weiterTakt = requestAnimationFrame(() => { weiterTakt = 0; docsWeiter(); akteWeiter(); }); };
  for (const id of ["akte-zeit", "docs"]) $(id).addEventListener("scroll", weiterSpaeter, { passive: true });
  window.addEventListener("resize", weiterSpaeter, { passive: true });
  for (const [k, b] of [["docs-weiter", "docs"], ["akte-weiter", "akte-zeit"]])
    $(k).addEventListener("click", () => $(b).scrollBy({ top: $(b).clientHeight * 0.85, behavior: "smooth" }));
  $("akte-doks").addEventListener("change", akteZeitachse);
  for (const [id, q] of [["akte-jahre", false], ["akte-quartale", true]]) $(id).addEventListener("click", () => {
    S.akteQuartale = q; S.akteFilter.spalte = null;
    $("akte-jahre").setAttribute("aria-pressed", String(!q)); $("akte-quartale").setAttribute("aria-pressed", String(q));
    if (S.akte) { akteRaster(); akteZeitachse(); }
  });
  let markTakt = 0;
  window.addEventListener("scroll", lupeWeg, { passive: true });          // (47)
  $("versand-dlg").addEventListener("scroll", lupeWeg, { passive: true }); // J130 (44)
  $("versand-dlg").addEventListener("keydown", (e) => {                     // Esc: erst die Vergrößerung, nicht der Dialog
    if (e.key === "Escape" && !$("lupe").hidden) { e.preventDefault(); e.stopPropagation(); lupeWeg(); }
  }, true);
  $("versand-dlg").addEventListener("cancel", (e) => { if (!$("lupe").hidden) { e.preventDefault(); lupeWeg(); } });
  $("versand-dlg").addEventListener("close", () => { lupeWeg(); document.body.append($("lupe")); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") lupeWeg(); });
  $("gross").addEventListener("toggle", lupeWeg);
  window.addEventListener("scroll", () => {
    if (markTakt) return;
    markTakt = requestAnimationFrame(() => { markTakt = 0; sprungMarkieren(); });
  }, { passive: true });
  $("versenden").addEventListener("click", versandOeffnen);
  $("vd-gesehen").addEventListener("change", (e) => { $("vd-los").disabled = !(S.vdBereit && e.target.checked); });
  $("vd-los").addEventListener("click", versandLos);
  $("vd-link-kopie").addEventListener("click", (e) => kopieren("vd-link", e.target));
  $("vd-pdfpw-kopie").addEventListener("click", (e) => kopieren("vd-pdfpw", e.target));
  $("vd-zuordnung").addEventListener("click", zuordnungPruefen);
  $("vd-code-kopie").addEventListener("click", (e) => kopieren("vd-code", e.target));
  $("vd-an").addEventListener("input", anPruefen);
  $("chat-auf").addEventListener("click", () => chatAuf());
  $("chat-zu").addEventListener("click", () => chatAuf(false));
  $("chat-leeren").addEventListener("click", chatVerlaufLeeren);
  $("chat-form").addEventListener("submit", chatSenden);
  $("chat-frage").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) chatSenden(e); });
  $("vd-mail").addEventListener("click", linkMailen);
  $("vd-druck").addEventListener("click", drucken);
  window.addEventListener("afterprint", scheinLeeren);
  // J130 (4): Link und Code stehen nur, solange der Dialog offen ist
  $("versand-dlg").addEventListener("close", () => { $("vd-link").textContent = ""; $("vd-code").textContent = ""; $("vd-pdfpw").textContent = "";
    S.vdNr = (S.vdNr || 0) + 1; S.vdBereit = false; fehltListe($("vd-fehlt"), []); $("vd-pruefung").replaceChildren();
    S.vdMailNr = (S.vdMailNr || 0) + 1; S.vdGriff = ""; $("vd-an").value = ""; $("vd-mail-status").textContent = ""; });
  zeigeAuswahl();
  sitzungAnlegen().then(arten).catch((e) => status(e.message));
  if (ANRUF.an) anrufStart();     // J136
  setInterval(lebenszeichen, 30000);
  window.addEventListener("pagehide", abmelden);
  // (38 g): Klick links/rechts blättert, Mitte zoomt, Mausrad zoomt, Wischen blättert
  $("zone-links").addEventListener("click", () => grossBlaettern(-1));
  $("zone-rechts").addEventListener("click", () => grossBlaettern(1));
  $("grossbild").addEventListener("click", () => { const g = S.gross; if (!g) return; g.zoom = g.zoom > 1 ? 1 : 2.5; zoomSetzen(); });
  $("gross-rahmen").addEventListener("wheel", (e) => {
    const g = S.gross;
    if (!g || !e.ctrlKey && !$("gross-rahmen").classList.contains("gezoomt") && e.deltaY > 0) return;
    e.preventDefault();
    g.zoom = Math.min(4, Math.max(1, g.zoom * (e.deltaY < 0 ? 1.2 : 1 / 1.2)));
    zoomSetzen();
  }, { passive: false });
  let wischX = null;
  $("gross-rahmen").addEventListener("touchstart", (e) => { wischX = e.touches.length === 1 ? e.touches[0].clientX : null; }, { passive: true });
  $("gross-rahmen").addEventListener("touchend", (e) => {
    if (wischX === null || (S.gross && S.gross.zoom > 1)) return;
    const dx = e.changedTouches[0].clientX - wischX;
    if (Math.abs(dx) > 50) grossBlaettern(dx < 0 ? 1 : -1);
    wischX = null;
  });
  $("gross-wahl").addEventListener("click", grossWahl);
  $("gross-voll").addEventListener("click", () => {
    if (document.fullscreenElement) document.exitFullscreen(); else $("gross").requestFullscreen?.();
  });
  $("gross").addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") { e.preventDefault(); grossBlaettern(-1); }
    else if (e.key === "ArrowRight") { e.preventDefault(); grossBlaettern(1); }
    else if (e.key === " ") { e.preventDefault(); grossWahl(); }
  });
  $("gross").addEventListener("close", () => { S.gross = null; });
  // (38 k): Tastatur auf der Seite
  document.addEventListener("keydown", (e) => {
    if ($("gross").open) return;
    const tippen = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "");
    if (e.key === "/" && !tippen) { e.preventDefault(); $("ftext").focus(); return; }
    if (tippen) return;
    const aufKachel = document.activeElement?.matches?.("article.doc");
    if (!aufKachel && !["ArrowDown", "ArrowRight"].includes(e.key)) return;
    if (!aufKachel && !document.querySelector("#docs article.doc")) return;
    if (e.key === "ArrowRight") { e.preventDefault(); kachelFokus(1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); kachelFokus(-1); }
    else if (e.key === "ArrowDown") { e.preventDefault(); kachelFokus(1, true); }
    else if (e.key === "ArrowUp") { e.preventDefault(); kachelFokus(-1, true); }
  });
  $("q").focus();
});
