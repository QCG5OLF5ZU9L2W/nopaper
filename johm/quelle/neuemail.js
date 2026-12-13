// SPDX-License-Identifier: AGPL-3.0-or-later
// J144: Neue Mail aus dem Mailarbeitsplatz. Empfänger in An, Cc, Bcc oder aus dem Spiegel; John formuliert aus
// Stichworten oder glättet den Text; darunter eingeklappt Mailverlauf, Dokumente aus dem Praxisarchiv und Karteikarte,
// je Mail und Dokument ein eigenes Dreieck und eine Vorschau beim Überfahren (J144 (8)–(13)). Anhänge – vom PC wie aus
// dem Archiv – gehen nie an der Mail, sondern als Paket über den Versanddienst; die Mail enthält den Link (J144 (19)–(25)).
// Der Entwurf lebt nur in dieser Seite; Verlauf, Bilder und Kartei nur im Arbeitsspeicher.
"use strict";

const NEU = { person: null, dateien: [], archiv: new Map(), aktion: "", dirty: false, busy: false, buch: [],
  sitzung: "", leben: null, doks: null, verlaufAn: "", texte: new Map(), paket: null };
const ARCHIV = "/johm/archiv/api/";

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

function adressen(id) { return el(id).value.split(/[,;\n]/).map((x) => x.trim()).filter(Boolean); }

// ---------------------------------------------------------------- Archiv-Sitzung (wie die Archiv-Seite)

async function archivRufen(name, body) {
  const r = await fetch(ARCHIV + name, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...(body || {}), sitzung: NEU.sitzung }) });
  let d = null;
  try { d = await r.json(); } catch (_) { /* kein JSON */ }
  if (!r.ok) {
    const e = new Error(r.status === 403 ? "Dieses Konto darf das Archiv nicht öffnen." : (d && d.fehler) || "Archiv nicht erreichbar.");
    e.status = r.status; e.code = d && d.code;
    if (e.code === "SITZUNG_ABGELAUFEN") archivEnde(false);
    throw e;
  }
  return d;
}

async function archivSitzung() {
  if (NEU.sitzung) return;
  const d = await archivRufen("sitzung", {});
  NEU.sitzung = d.sitzung;
  NEU.leben = setInterval(() => archivRufen("leben", {}).catch(() => { /* nächster Versuch */ }), 30000);
}

function archivEnde(melden) {
  if (NEU.leben) clearInterval(NEU.leben);
  if (NEU.sitzung && melden) archivRufen("ende", {}).catch(() => { /* läuft ohnehin ab */ });
  NEU.sitzung = ""; NEU.leben = null; NEU.doks = null; NEU.paket = null;
}

// ---------------------------------------------------------------- Öffnen, Schließen

function neuLeeren() {
  archivEnde(true);
  Object.assign(NEU, { person: null, dateien: [], dirty: false, verlaufAn: "", paket: null });
  NEU.archiv.clear(); NEU.texte.clear(); NEU.aktion = crypto.randomUUID();
  for (const id of ["nm-an", "nm-cc", "nm-bcc", "nm-betreff", "nm-stichworte", "nm-text", "nm-suche"]) el(id).value = "";
  for (const id of ["nm-treffer", "nm-person", "nm-verlauf", "nm-doks", "nm-kartei", "nm-ergebnis", "nm-ampel", "nm-termine"]) el(id).replaceChildren();
  neuAmpelFuer = "";
  for (const id of ["nm-s-verlauf", "nm-s-doks", "nm-s-kartei", "nm-s-termine", "nm-s-pc"]) el(id).open = false;
  el("nm-k-verlauf").textContent = "";
  el("nm-form").hidden = false; el("nm-ergebnis").hidden = true;
  el("nm-pc").value = ""; neuAnhaenge(); neuKoepfe(); neuStatus("");
}

function neuOeffnen() {
  if (!el("compose").hidden) return;
  if (typeof canLeave === "function" && !canLeave()) return;
  if (typeof reset === "function") reset();
  for (const x of el("list").children) x.setAttribute("aria-current", "false");
  neuLeeren();
  el("work").hidden = true;                    // 0.10.151: die neue Mail steht an Stelle der geöffneten Mail
  el("compose").hidden = false;
  el("compose").scrollIntoView({ block: "start" });
  el("nm-suche").focus({ preventScroll: true });
  api("compose-book", {}).then((d) => {
    NEU.buch = d.book || [];
    el("nm-buch").replaceChildren(...NEU.buch.map((b) => neuEl("button", { type: "button", class: "quiet", title: b.address,
      onclick: () => { const l = adressen("nm-an"); if (!l.some((x) => x.toLowerCase() === b.address.toLowerCase())) el("nm-an").value = [...l, b.address].join(", "); NEU.dirty = true; } }, b.name)));
  }).catch(() => { /* ohne feste Empfänger geht es auch */ });
}

function neuSchliessen(fragen) {
  if (el("compose").hidden) return true;
  if (fragen && NEU.dirty && !confirm("Neue Mail verwerfen?")) return false;
  neuLeeren(); el("compose").hidden = true;
  return true;
}

// Zeilen der Bereiche: Anzahl und Hinweis neben dem Dreieck
function neuKoepfe() {
  const n = NEU.archiv.size + NEU.dateien.length;
  el("nm-k-doks").textContent = !NEU.person ? " · erst eine Person wählen" : NEU.doks ? ` · ${NEU.doks.length} Dokumente · ${NEU.archiv.size} gewählt` : "";
  if (!NEU.person) { el("nm-k-kartei").textContent = " · erst eine Person wählen"; el("nm-k-termine").textContent = " · erst eine Person wählen"; }
  else {
    if (!el("nm-kartei").childNodes.length) el("nm-k-kartei").textContent = " · aus dem Spiegel";
    if (!el("nm-termine").childNodes.length) el("nm-k-termine").textContent = "";
  }
  el("nm-k-pc").textContent = NEU.dateien.length ? ` · ${NEU.dateien.length}` : " · keine";
  el("nm-anhang-hinweis").textContent = n ? `${n} Anhang/Anhänge – gehen als Paket über den Versand, die Mail enthält den Link.` : "";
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
      const t = d.treffer || [];
      el("nm-treffer").replaceChildren(...t.map((p) => neuEl("button", { type: "button", onclick: () => neuPerson(p.pid) },
        p.nachname + (p.vorname ? ", " + p.vorname : "") + (p.geb ? " *" + p.geb : ""))),
        d.mehr ? neuEl("span", { class: "hint" }, "Weitere Treffer – bitte genauer suchen.") : "",
        !t.length && !d.kurz ? neuEl("span", { class: "hint" }, "Keine Person gefunden.") : "");
    } catch (e) { el("nm-treffer").replaceChildren(neuEl("span", { class: "fehler" }, e.message)); }
  }, 300);
}

async function neuPerson(pid) {
  let p;
  try { p = await api("compose-person", { pid }); } catch (e) { neuStatus(e.message, true); return; }
  archivEnde(true);                                      // neue Person: neue Sitzung, Auswahl leer
  NEU.person = p; NEU.archiv.clear(); NEU.dirty = true;
  for (const id of ["nm-treffer", "nm-doks", "nm-kartei", "nm-termine"]) el(id).replaceChildren();
  el("nm-suche").value = "";
  if (p.email && !adressen("nm-an").some((x) => x.toLowerCase() === p.email.toLowerCase())) el("nm-an").value = [...adressen("nm-an"), p.email].join(", ");
  const punkt = typeof ampel === "function" ? ampel(p.stamm, true) : null;      // J144 (27), J112
  el("nm-ampel").replaceChildren();
  el("nm-person").replaceChildren(...(punkt ? [punkt, " "] : []), neuEl("strong", {}, p.name), " ",
    p.email ? neuEl("span", { class: "hint" }, "· Adresse aus dem Spiegel eingesetzt") : neuEl("span", { class: "fehler" }, "· keine Mailadresse im Spiegel – bitte eintippen"),
    " ", neuEl("button", { type: "button", class: "quiet", onclick: neuPersonWeg }, "Person entfernen"));
  neuAnhaenge(); neuKoepfe();
  if (el("nm-s-doks").open) doksLaden();
  if (el("nm-s-kartei").open) karteiLadenNeu();
  if (el("nm-s-termine").open) termineLadenNeu();
}

function neuPersonWeg() {
  archivEnde(true);
  NEU.person = null; NEU.archiv.clear(); NEU.dirty = true;
  for (const id of ["nm-person", "nm-doks", "nm-kartei", "nm-termine"]) el(id).replaceChildren();
  neuAnhaenge(); neuKoepfe(); neuAmpelAn();
}

// J144 (27): ohne gewählte Person der Punkt zur ersten Adresse in „An“, wie bei einer eingehenden Mail
let neuAmpelTimer = null, neuAmpelFuer = "";
function neuAmpelAn() {
  clearTimeout(neuAmpelTimer);
  if (NEU.person) return;
  neuAmpelTimer = setTimeout(async () => {
    const an = (adressen("nm-an")[0] || "").toLowerCase();
    if (an === neuAmpelFuer) return;
    neuAmpelFuer = an;
    el("nm-ampel").replaceChildren();
    if (!/^[^@\s]+@[^@\s]+\.[a-z]{2,}$/i.test(an)) return;
    try {
      const st = await api("compose-light", { an });
      if (NEU.person || neuAmpelFuer !== an) return;
      const punkt = typeof ampel === "function" ? ampel(st, true) : null;
      el("nm-ampel").replaceChildren(...(punkt ? [punkt] : []));
    } catch (_) { /* ohne Punkt geht es auch */ }
  }, 500);
}

// ---------------------------------------------------------------- Vorschau beim Überfahren (J144 (11))

function vorschauAn(zeile, fuellen) {
  let timer = null;
  const tip = neuEl("div", { class: "nm-tip", role: "tooltip", hidden: true });
  zeile.append(tip);
  const kopfZeile = () => zeile.querySelector("summary");
  const setzen = () => {
    // fest am Fenster, damit der scrollende Bereich die Vorschau nicht abschneidet; unten kein Platz → darüber
    const r = kopfZeile().getBoundingClientRect();
    tip.style.left = Math.max(8, Math.min(r.left + 24, window.innerWidth - tip.offsetWidth - 8)) + "px";
    const unten = r.bottom + 4, oben = r.top - tip.offsetHeight - 4, h = tip.offsetHeight;
    // 0.10.149: die Vorschau nimmt keine Maus an (pointer-events: none) – sonst verließ der Zeiger die Zeile, sobald
    // sie über ihr lag, und sie flackerte nur kurz auf (Befund an den Testdokumenten aus nopaper)
    tip.style.top = (unten + h <= window.innerHeight - 8 ? unten : oben >= 8 ? oben : Math.max(8, window.innerHeight - h - 8)) + "px";
  };
  tip.addEventListener("groesse", () => { if (!tip.hidden) setzen(); });     // großes Bild geladen: neu ausrichten
  const zeigen = () => { clearTimeout(timer); timer = setTimeout(async () => { if (!tip.childNodes.length) await fuellen(tip); tip.hidden = false; setzen(); }, 250); };
  const weg = () => { clearTimeout(timer); tip.hidden = true; };
  const kopf = kopfZeile();
  kopf.addEventListener("mouseenter", zeigen); kopf.addEventListener("focus", zeigen);
  kopf.addEventListener("mouseleave", weg); kopf.addEventListener("blur", weg);
  zeile.querySelector("details").addEventListener("toggle", weg);
}

// ---------------------------------------------------------------- Mailverlauf (J144 (9))

function eigenerText(text) {
  const zeilen = [];
  for (const z of String(text || "").split("\n")) {
    if (/^\s*>/.test(z) || /^(Am|On) .{4,120}(schrieb|wrote)/.test(z) || /^-{2,}\s*(Ursprüngliche|Original)/i.test(z)) break;
    zeilen.push(z);
  }
  return zeilen.join("\n").trim();
}

async function mailText(an, ref) {
  const schluessel = an + "\0" + ref;
  if (!NEU.texte.has(schluessel)) NEU.texte.set(schluessel, (await api("compose-trail-mail", { an, ref })).text || "");
  return NEU.texte.get(schluessel);
}

async function verlaufLaden() {
  const box = el("nm-verlauf");
  const an = (adressen("nm-an")[0] || (NEU.person && NEU.person.email) || "").toLowerCase();
  if (!an) { box.replaceChildren(neuEl("p", { class: "hint" }, "Erst eine Adresse in „An“ eingeben oder eine Person wählen.")); el("nm-k-verlauf").textContent = ""; return; }
  if (an === NEU.verlaufAn && box.childNodes.length) return;
  NEU.verlaufAn = an;
  box.replaceChildren(neuEl("p", { class: "hint" }, "Verlauf wird geladen …"));
  let liste;
  try { liste = await api("compose-trail", { an }); } catch (e) { box.replaceChildren(neuEl("p", { class: "fehler" }, e.message)); return; }
  if (NEU.verlaufAn !== an) return;
  el("nm-k-verlauf").textContent = ` · ${an} · letzte 6 Monate · ${liste.length} Mails`;
  if (!liste.length) { box.replaceChildren(neuEl("p", { class: "hint" }, "Keine Mails mit dieser Adresse in den letzten sechs Monaten.")); return; }
  box.replaceChildren(...liste.map((m) => {
    const inhalt = neuEl("pre", { class: "nm-mailtext" });
    const d = neuEl("details", { class: "nm-zeile-d" },
      neuEl("summary", {}, neuEl("span", { class: "nm-pfeil", "aria-hidden": "true" }, m.way === "von" ? "↙" : "↗"),
        neuEl("span", { class: "hint" }, m.when || ""), neuEl("span", {}, (m.way === "von" ? "von " : "an ") + "· " + (m.subject || "(ohne Betreff)"))),
      inhalt);
    d.addEventListener("toggle", async () => {
      if (!d.open || inhalt.textContent) return;
      inhalt.textContent = "Wird geladen …";
      try { inhalt.textContent = await mailText(an, m.ref); } catch (e) { inhalt.textContent = e.message; }
    });
    const zeile = neuEl("div", { class: "nm-zeile" }, d);
    vorschauAn(zeile, async (tip) => {
      try {
        const t = eigenerText(await mailText(an, m.ref));
        tip.append(neuEl("div", { class: "hint" }, (m.when || "") + " · " + m.way + " " + an), neuEl("div", { class: "nm-tiptext" }, t.length > 1500 ? t.slice(0, 1500) + " …" : t || "[kein Text]"));
      } catch (e) { tip.append(e.message); }
    });
    return zeile;
  }));
}

// ---------------------------------------------------------------- Dokumente aus dem Praxisarchiv (J144 (10))

function bild(k, seite, gross) {
  return ARCHIV + "vorschau/" + encodeURIComponent(k) + "?s=" + encodeURIComponent(NEU.sitzung) + (seite > 1 ? "&seite=" + seite : "") + (gross ? "&gross=1" : "");
}

async function personInSitzung() {
  // Der Server kennt die Person in der Sitzung erst nach ihrer Dokumentliste (wie auf der Archiv-Seite).
  await archivSitzung();
  if (!NEU.doks) NEU.doks = (await archivRufen("dokumente", { patient: NEU.person.pid })).dokumente || [];
}

async function doksLaden() {
  const box = el("nm-doks");
  if (!NEU.person) { box.replaceChildren(neuEl("p", { class: "hint" }, "Erst oben eine Person aus dem Spiegel wählen.")); neuKoepfe(); return; }
  if (box.childNodes.length && NEU.doks) return;
  box.replaceChildren(neuEl("p", { class: "hint" }, "Dokumente werden geladen …"));
  const pid = NEU.person.pid;
  try { await personInSitzung(); } catch (e) { box.replaceChildren(neuEl("p", { class: "fehler" }, e.message)); return; }
  if (!NEU.person || NEU.person.pid !== pid) return;
  neuKoepfe();
  if (!NEU.doks.length) { box.replaceChildren(neuEl("p", { class: "hint" }, "Keine Dokumente im Praxisarchiv.")); return; }
  box.replaceChildren(...NEU.doks.map((doc, i) => {
    const ks = (doc.dateien || []).map((f) => f.kennung);
    const titel = [doc.art, doc.beschreibung].filter(Boolean).join(" · ") + " (" + (doc.dateien || []).map((f) => f.endung).join(", ") + (doc.seiten ? ", " + doc.seiten + " S." : "") + ")";
    const haken = neuEl("input", { type: "checkbox", "aria-label": "Dokument wählen: " + titel, onchange: (ev) => {
      if (ev.target.checked) NEU.archiv.set(i, { ks, titel }); else NEU.archiv.delete(i);
      NEU.dirty = true; NEU.paket = null; neuAnhaenge(); neuKoepfe();
    } });
    haken.checked = NEU.archiv.has(i);
    const seiten = neuEl("div", { class: "nm-seiten" });
    const d = neuEl("details", { class: "nm-zeile-d" },
      neuEl("summary", {}, haken, neuEl("span", { class: "hint" }, doc.datum_text || ""), neuEl("span", {}, titel)), seiten);
    d.addEventListener("toggle", () => {
      if (!d.open || seiten.childNodes.length) return;
      for (const f of doc.dateien || []) {
        const n = Math.min(f.seiten || 1, 6);
        for (let s = 1; s <= n; s++) {
          seiten.append(neuEl("a", { href: ARCHIV + "datei/" + encodeURIComponent(f.kennung) + "?s=" + encodeURIComponent(NEU.sitzung), target: "_blank", rel: "noopener", title: "Groß öffnen (neuer Tab)" },
            neuEl("img", { src: bild(f.kennung, s), alt: "Seite " + s, loading: "lazy" })));
        }
        if ((f.seiten || 1) > 6) seiten.append(neuEl("span", { class: "hint" }, "… weitere Seiten im großen Dokument"));
      }
    });
    // Der Haken steht in der Zeile selbst: ein Klick darauf wählt nur aus, das Dreieck klappt nicht auf (HTML: das
    // Eingabefeld hat seine eigene Aktivierung)
    const zeile = neuEl("div", { class: "nm-zeile nm-dok" }, d);
    vorschauAn(zeile, async (tip) => {
      if (ks[0]) {                                     // J144 (26): groß genug zum Lesen
        const b = neuEl("img", { src: bild(ks[0], 1, true), alt: "", class: "nm-tipbild" });
        b.addEventListener("load", () => tip.dispatchEvent(new Event("groesse")));
        b.addEventListener("error", () => { b.replaceWith(neuEl("div", { class: "nm-keinbild" }, "Keine Vorschau verfügbar")); tip.dispatchEvent(new Event("groesse")); });
        tip.append(b);
      }
      tip.append(neuEl("div", {}, neuEl("strong", {}, [doc.art, doc.beschreibung].filter(Boolean).join(" · ")),
        neuEl("div", { class: "hint" }, (doc.datum_text || "") + (doc.seiten ? " · " + doc.seiten + (doc.seiten === 1 ? " Seite" : " Seiten") : ""))));
    });
    return zeile;
  }));
}

// ---------------------------------------------------------------- Karteikarte (J144 (12))

async function karteiLadenNeu() {
  const box = el("nm-kartei");
  if (!NEU.person) { box.replaceChildren(neuEl("p", { class: "hint" }, "Erst oben eine Person aus dem Spiegel wählen.")); return; }
  if (box.childNodes.length) return;
  box.replaceChildren(neuEl("p", { class: "hint" }, "Karteikarte wird geladen …"));
  let d;
  try { await personInSitzung(); d = await archivRufen("akte", { patient: NEU.person.pid }); }
  catch (e) { box.replaceChildren(neuEl("p", { class: "fehler" }, e.message)); return; }
  const es = d.eintraege || [];
  el("nm-k-kartei").textContent = ` · aus dem Spiegel · ${es.length} Einträge`;
  box.replaceChildren(
    d.fehlt ? neuEl("p", { class: "fehler" }, d.fehlt) : "",
    d.stand ? neuEl("p", { class: "hint" }, "Stand " + d.stand) : "",
    (d.diagnosen || []).length ? neuEl("p", {}, neuEl("strong", {}, "Diagnosen: "), d.diagnosen.map((x) => x.text).join(" · ")) : "",
    ...es.map((e) => neuEl("details", { class: "nm-zeile-d nm-kk" },
      neuEl("summary", {}, neuEl("span", { class: "hint" }, e.datum || ""), neuEl("span", {}, [e.art_text || e.art, e.arzt].filter(Boolean).join(" · ") + " – " + (e.text || "").slice(0, 90) + ((e.text || "").length > 90 ? " …" : ""))),
      neuEl("pre", { class: "nm-mailtext" }, e.text || ""))));
}

// ---------------------------------------------------------------- Termine (J144 (28)–(32))

const TERM = { auswahl: null, vorhanden: null, gewaehlt: new Map() };

function terminZeileNeu(t) {
  return neuEl("div", { class: "nm-termin" }, neuEl("span", { class: "hint" }, t.tag + " " + t.zeit + "–" + t.bis),
    neuEl("span", {}, (t.raster || "Termin") + " · " + t.behandler + (t.doppelt ? " · Doppeltermin" : "")));
}

function textAnhaengen(satz) {
  // in den Text der neuen Mail, vor dem Gruß, wenn es einen gibt; sonst ans Ende
  const t = el("nm-text"), alt = t.value.replace(/\s+$/, "");
  const gruss = alt.search(/\n(Freundliche|Viele|Beste|Mit freundlichen|Herzliche) Grüße/);
  t.value = gruss > 0 ? alt.slice(0, gruss).replace(/\s+$/, "") + "\n\n" + satz + "\n" + alt.slice(gruss) : (alt ? alt + "\n\n" : "") + satz;
  NEU.dirty = true;
}

async function termineLadenNeu() {
  const box = el("nm-termine");
  if (!NEU.person) { box.replaceChildren(neuEl("p", { class: "hint" }, "Erst oben eine Person aus dem Spiegel wählen.")); return; }
  if (box.childNodes.length) return;
  box.replaceChildren(neuEl("p", { class: "hint" }, "Termine werden gesucht …"));
  const pid = NEU.person.pid;
  let d;
  try {
    await personInSitzung();
    d = await archivRufen("termine_vorhandene", { patient: pid });
    if (!TERM.auswahl) TERM.auswahl = await archivRufen("termine_auswahl", {});
  } catch (e) { box.replaceChildren(neuEl("p", { class: "fehler" }, "Termine: " + e.message)); return; }
  if (!NEU.person || NEU.person.pid !== pid) return;
  TERM.vorhanden = d; TERM.gewaehlt.clear();
  el("nm-k-termine").textContent = ` · ${d.sicher.length} vorhanden in ${d.monate} Monaten`;
  // (29): vorhandene Termine
  const vorhanden = neuEl("div", {}, neuEl("h4", {}, "Vorhandene Termine (nächste " + d.monate + " Monate)"),
    d.sicher.length ? d.sicher.map(terminZeileNeu) : neuEl("p", { class: "hint" }, "Kein Termin in den nächsten " + d.monate + " Monaten."),
    d.vielleicht.length ? [neuEl("p", { class: "hint" }, "Vielleicht (nur der Nachname passt – bitte prüfen):"), ...d.vielleicht.map(terminZeileNeu)] : []);
  // (30), (31): freie Plätze
  const A = TERM.auswahl;
  const art = neuEl("select", { "aria-label": "Terminart" }, neuEl("option", { value: "" }, "alle Arten"), A.arten.map((a) => neuEl("option", { value: a.key }, a.label)));
  const tage = neuEl("input", { type: "number", min: "1", max: String(A.tage_max), value: String(A.tage), "aria-label": "Tage", class: "nm-tage" });
  const doppelt = neuEl("input", { type: "checkbox" });
  const grund = neuEl("input", { type: "text", maxlength: "60", placeholder: "z. B. Zusatzuntersuchung", "aria-label": "Grund des Doppeltermins" });
  const grundFeld = neuEl("label", { hidden: true, class: "nm-inline" }, "Grund: ", grund);
  const ergebnis = neuEl("div", { class: "nm-plaetze" });
  const aktion = neuEl("div", { class: "nm-terminaktion" });
  async function suchen() {
    TERM.gewaehlt.clear(); aktion.replaceChildren();
    ergebnis.replaceChildren(neuEl("p", { class: "hint" }, "Freie Plätze werden gesucht …"));
    let r;
    try { r = await archivRufen("termine_plaetze", { art: art.value, tage: +tage.value, doppelt: doppelt.checked }); }
    catch (e) { ergebnis.replaceChildren(neuEl("p", { class: "fehler" }, e.message)); return; }
    if (!r.plaetze.length) { ergebnis.replaceChildren(neuEl("p", {}, doppelt.checked ? "Kein Doppeltermin frei im Zeitraum." : "Kein freier Platz im Zeitraum.")); return; }
    const knoepfe = new Map();
    const chip = (x, text) => {
      const b = neuEl("button", { type: "button", "aria-pressed": "false", title: x.label + (x.raster ? " · " + x.raster : "") + (x.minutes ? " (" + x.minutes + " Min)" : "") }, text);
      b.addEventListener("click", () => {
        if (TERM.gewaehlt.has(x.id)) TERM.gewaehlt.delete(x.id);
        else if (TERM.gewaehlt.size >= 3) { aktionZeigen("Höchstens drei Plätze markieren."); return; }
        else TERM.gewaehlt.set(x.id, x);
        for (const [id, l] of knoepfe) for (const k of l) k.setAttribute("aria-pressed", String(TERM.gewaehlt.has(id)));
        aktionZeigen();
      });
      if (/^(#[0-9a-fA-F]{3,8}|[a-zA-Z]{3,20})$/.test(x.color || "")) b.style.borderLeft = "5px solid " + x.color;
      if (!knoepfe.has(x.id)) knoepfe.set(x.id, []);
      knoepfe.get(x.id).push(b);
      return b;
    };
    const beste = [];
    for (const x of r.plaetze) { if (!beste.some((o) => o.date === x.date)) beste.push(x); if (beste.length === 3) break; }
    const ansicht = Wochen.bauen(r.plaetze, chip, []);
    ergebnis.replaceChildren(neuEl("p", { class: "hint" }, "Nächste freie Termine"),
      neuEl("div", { class: "slots" }, beste.map((x) => chip(x, x.label))), ansicht.leiste, ansicht.wochen);
    aktionZeigen();
  }
  function aktionZeigen(fehler) {
    const n = TERM.gewaehlt.size;
    const liste = [...TERM.gewaehlt.values()];
    aktion.replaceChildren(
      neuEl("p", { class: fehler ? "fehler" : "hint" }, fehler || (n ? n + " Platz/Plätze markiert: " + liste.map((x) => x.label).join(" · ") : "Plätze anklicken: einen zum Buchen, bis zu drei als Vorschlag.")),
      neuEl("div", { class: "actions" },
        neuEl("button", { type: "button", disabled: n !== 1, onclick: () => buchenFormular(liste[0], doppelt.checked ? grund.value : "", aktion) }, "Termin buchen …"),
        neuEl("button", { type: "button", class: "quiet", disabled: !n, onclick: () => {
          // (31): unverbindlich, ohne Reservierung – anders als ein Angebot nach J12
          textAnhaengen("Folgende Termine wären derzeit frei:\n" + liste.map((x) => "– " + x.label).join("\n")
            + "\nBitte antworten Sie uns, welcher Ihnen passt; die Termine sind noch nicht für Sie reserviert.");
          neuStatus("Vorschlag in den Text übernommen – nichts gebucht oder reserviert.");
        } }, "Als Vorschlag in den Text")));
  }
  doppelt.addEventListener("change", () => { grundFeld.hidden = !doppelt.checked; suchen(); });
  art.addEventListener("change", suchen);
  box.replaceChildren(vorhanden,
    neuEl("h4", {}, "Freie Plätze"),
    neuEl("div", { class: "actions" }, art, neuEl("label", { class: "nm-inline" }, "Tage ", tage),
      neuEl("label", { class: "nm-inline", title: "Zwei Plätze direkt hintereinander beim selben Behandler" }, doppelt, " Doppeltermin"), grundFeld,
      neuEl("button", { type: "button", class: "quiet", onclick: suchen }, "Suchen")),
    ergebnis, aktion);
  suchen();
}

function buchenFormular(x, grund, ziel) {
  // (30): sofort buchen wie auf der Archiv-Seite; Telefon und Mail aus dem Spiegel, änderbar
  const v = TERM.vorhanden || {};
  const tel = neuEl("input", { type: "tel", value: v.telefon || "", "aria-label": "Telefon", placeholder: "Telefon" });
  const mail = neuEl("input", { type: "email", value: v.email || NEU.person.email || "", "aria-label": "E-Mail", placeholder: "E-Mail" });
  const meldung = neuEl("p", { class: "hint" });
  const knopf = neuEl("button", { type: "button" }, "Termin buchen");
  knopf.addEventListener("click", () => buchenNeu(x, grund, tel.value, mail.value, knopf, meldung));
  ziel.replaceChildren(neuEl("p", {}, neuEl("strong", {}, x.label), " für " + NEU.person.name),
    neuEl("div", { class: "actions" }, neuEl("label", { class: "nm-inline" }, "Telefon ", tel), neuEl("label", { class: "nm-inline" }, "E-Mail ", mail), knopf), meldung);
}

async function buchenNeu(x, grund, tel, mailadresse, knopf, meldung) {
  knopf.disabled = true; meldung.className = "hint"; meldung.textContent = "Wird gebucht …";
  let d;
  try { d = await archivRufen("termine_buchen", { patient: NEU.person.pid, id: x.id, start: x.start, telefon: tel, email: mailadresse, grund }); }
  catch (e) { meldung.className = "fehler"; meldung.textContent = e.message; knopf.disabled = false; return; }
  neuStatus("Gebucht: " + d.text + ".");
  const box = el("nm-termine");
  const an = neuEl("input", { type: "email", value: d.email || "", "aria-label": "Bestätigung an" });
  const bmeldung = neuEl("span", { class: "hint" });
  const senden = neuEl("button", { type: "button" }, "Bestätigung senden");
  senden.addEventListener("click", async () => {
    if (!an.value.trim()) { bmeldung.textContent = "Keine Mailadresse – Bestätigung mündlich."; return; }
    senden.disabled = true;
    try { bmeldung.textContent = (await archivRufen("termine_bestaetigen", { code: d.code, an: an.value.trim() })).hinweis; }
    catch (e) { bmeldung.textContent = e.message; senden.disabled = false; }
  });
  box.replaceChildren(
    neuEl("p", { class: "ok" }, "Gebucht: " + d.text + "."),
    neuEl("div", { class: "actions" }, "Bestätigung (Kalenderdatei, Absage-Link) an ", an, senden, bmeldung),
    neuEl("div", { class: "actions" }, neuEl("button", { type: "button", class: "quiet", onclick: () => { textAnhaengen("Ihr Termin: " + d.text + "."); neuStatus("Termin in den Text übernommen."); } }, "Termin in den Text übernehmen"),
      neuEl("button", { type: "button", class: "quiet", onclick: () => { box.replaceChildren(); termineLadenNeu(); } }, "Termine neu laden")));
}

// ---------------------------------------------------------------- Anhänge (J144 (19)–(25))

function neuGroesse(n) { return n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB"; }

function neuAnhaenge() {
  const teile = NEU.dateien.map((f, i) => neuEl("span", { class: "nm-anhang" }, f.name + " (" + neuGroesse(f.groesse) + ") ",
    neuEl("button", { type: "button", class: "quiet", "aria-label": "Anhang entfernen", onclick: () => { NEU.dateien.splice(i, 1); NEU.paket = null; neuAnhaenge(); neuKoepfe(); } }, "×")));
  for (const a of NEU.archiv.values()) teile.push(neuEl("span", { class: "nm-anhang" }, "Archiv: " + a.titel));
  el("nm-anhaenge").replaceChildren(...teile);
  el("nm-pc").disabled = !NEU.person;
  el("nm-pc-hinweis").textContent = NEU.person ? "" : "Anhänge gehen über den Versand an eine Person – bitte oben zuerst die Person wählen.";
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
    if (f.size > 60 * 1048576) { neuStatus("Zu groß (höchstens 60 MB je Datei): " + f.name, true); continue; }
    try { NEU.dateien.push({ name: f.name, groesse: f.size, daten: await neuDateiLesen(f) }); }
    catch (e) { neuStatus(e.message, true); }
  }
  el("nm-pc").value = ""; NEU.dirty = true; NEU.paket = null; neuAnhaenge(); neuKoepfe();
}

async function paketBauen() {
  // Dateien vom PC in die Sitzung, dann alles wie auf der Archiv-Seite versenden (J130): ein Paket, ein Passwort.
  if (NEU.paket) return NEU.paket;
  await personInSitzung();
  const ks = [];
  for (const a of NEU.archiv.values()) ks.push(...a.ks);
  for (const f of NEU.dateien) {
    neuStatus("Datei wird übertragen: " + f.name + " …");
    ks.push((await archivRufen("hochladen", { patient: NEU.person.pid, name: f.name, daten: f.daten })).kennung);
  }
  neuStatus("Paket wird gebaut (PDF, verschlüsselt) …");
  NEU.paket = await archivRufen("versenden", { patient: NEU.person.pid, dateien: ks, gesehen: true });
  return NEU.paket;
}

// ---------------------------------------------------------------- John schreibt mit (J144 (3))

async function neuSchreiben(art) {
  if (NEU.busy) return;
  NEU.busy = true; neuStatus(art === "feinschliff" ? "John glättet den Text …" : "John formuliert …");
  try {
    if (art === "feinschliff") {
      el("nm-text").value = (await api("compose-write", { art, text: el("nm-text").value })).text;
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

// ---------------------------------------------------------------- Senden (J144 (4), (6), (15)–(24))

async function neuSenden() {
  if (NEU.busy) return;
  const an = adressen("nm-an"), cc = adressen("nm-cc"), bcc = adressen("nm-bcc");
  if (!an.length) { neuStatus("Bitte einen Empfänger in „An“ eingeben oder eine Person suchen.", true); return; }
  if (an.length + cc.length + bcc.length > 5) { neuStatus("Höchstens fünf Empfänger in An, Cc und Bcc zusammen.", true); return; }
  if (!el("nm-betreff").value.trim() || !el("nm-text").value.trim()) { neuStatus("Betreff und Text fehlen.", true); return; }
  const anhaenge = NEU.archiv.size + NEU.dateien.length;
  if (anhaenge) {
    if (!NEU.person) { neuStatus("Anhänge gehen über den Versand an eine Person – bitte die Person wählen.", true); return; }
    if (an.length !== 1 || cc.length || bcc.length) { neuStatus("Mit Anhängen geht die Mail an genau einen Empfänger in „An“; Cc und Bcc bitte leeren.", true); return; }
    if (!NEU.person.email || an[0].toLowerCase() !== NEU.person.email.toLowerCase()) { neuStatus("Mit Anhängen geht die Mail nur an die Adresse aus dem Spiegel (" + (NEU.person.email || "keine hinterlegt") + ").", true); return; }
  }
  const bekannt = new Set(NEU.buch.map((b) => b.address.toLowerCase()));
  if (NEU.person && NEU.person.email) bekannt.add(NEU.person.email.toLowerCase());
  const zeile = (a) => "  • " + a + (bekannt.has(a.toLowerCase()) ? "" : "   ← bitte Schreibweise prüfen");
  const teile = [["An", an], ["Cc", cc], ["Bcc", bcc]].filter(([, l]) => l.length).map(([n, l]) => n + ":\n" + l.map(zeile).join("\n"));
  const versandSatz = anhaenge ? `\n\n${anhaenge} Anhang/Anhänge gehen als Paket über den Versanddienst; die Mail enthält den Link, das Passwort bekommen Sie danach angezeigt.\nMit OK bestätigen Sie, dass Sie alle Dokumente angesehen haben.` : "";
  if (!confirm("Neue Mail senden?\n\n" + teile.join("\n") + "\n\nBetreff: " + el("nm-betreff").value.trim() + versandSatz)) return;
  NEU.busy = true; el("nm-senden").disabled = true;
  try {
    const paket = anhaenge ? await paketBauen() : null;
    neuStatus("Wird gesendet …");
    const d = await apiCode("compose-send", {
      aktion: NEU.aktion, an: an.join(", "), cc: cc.join(", "), bcc: bcc.join(", "),
      betreff: el("nm-betreff").value, text: el("nm-text").value,
      versand: paket ? { sitzung: NEU.sitzung, patient: NEU.person.pid, griff: paket.griff } : null,
    });
    NEU.dirty = false;
    if (paket) ergebnisZeigen(d.notice, paket);
    else { neuSchliessen(false); notice(d.notice || "Gesendet."); }
  } catch (e) { neuStatus(e.message, true); }
  finally { NEU.busy = false; el("nm-senden").disabled = false; }
}

function ergebnisZeigen(hinweis, paket) {
  // (21): Code, Passwort und Abholschein für die MFA, wie nach dem Versand auf der Archiv-Seite (J130 (18), J131 (3))
  el("nm-form").hidden = true;
  const box = el("nm-ergebnis");
  box.hidden = false;
  box.replaceChildren(
    neuEl("p", { class: "ok" }, hinweis),
    neuEl("p", {}, "Code zum Abholen: ", neuEl("code", { class: "nm-code" }, paket.code)),
    paket.pdf_passwort ? neuEl("p", {}, "Passwort der PDF: ", neuEl("code", { class: "nm-code" }, paket.pdf_passwort)) : "",
    neuEl("p", { class: "hint" }, "Die Mail enthält nur den Link. Code und Passwort bitte auf anderem Weg weitergeben – Abholschein oder Telefon; SMS folgt."),
    neuEl("div", { class: "actions" },
      neuEl("button", { type: "button", onclick: () => scheinDrucken(paket) }, "Abholschein drucken"),
      neuEl("button", { type: "button", class: "quiet", onclick: () => neuSchliessen(false) }, "Fertig")));
}

async function scheinDrucken(paket) {
  let r;
  try { r = await archivRufen("abholschein", { patient: NEU.person.pid, griff: paket.griff }); }
  catch (e) { el("nm-ergebnis").append(neuEl("p", { class: "fehler" }, e.message)); return; }
  const qr = r.qr ? document.importNode(new DOMParser().parseFromString(r.qr, "image/svg+xml").documentElement, true) : null;
  el("schein").replaceChildren(
    r.kopf && r.kopf.length ? neuEl("div", { class: "sk-kopf" }, r.kopf.map((z) => neuEl("div", {}, z))) : "",
    neuEl("p", { class: "sk-text" }, r.text),
    neuEl("div", { class: "sk-abholung" }, qr || neuEl("p", {}, "QR-Code nicht verfügbar"),
      neuEl("div", {}, neuEl("div", {}, "Link:"), neuEl("div", { class: "sk-link" }, r.link), neuEl("div", {}, "Ihr persönlicher Code:"),
        neuEl("div", { class: "sk-code" }, r.code), neuEl("div", {}, "abholbar bis " + r.bis))));
  document.body.classList.add("druck");
  window.print();
  setTimeout(() => { el("schein").replaceChildren(); document.body.classList.remove("druck"); }, 1000);   // der Code bleibt nicht im Dokument
}

// ---------------------------------------------------------------- Einbinden

el("newmail").addEventListener("click", neuOeffnen);
el("nm-abbrechen").addEventListener("click", () => neuSchliessen(true));
el("nm-senden").addEventListener("click", neuSenden);
el("nm-entwurf").addEventListener("click", () => neuSchreiben("entwurf"));
el("nm-feinschliff").addEventListener("click", () => neuSchreiben("feinschliff"));
el("nm-suche").addEventListener("input", neuSuchen);
el("nm-pc").addEventListener("change", neuPcDateien);
el("nm-s-verlauf").addEventListener("toggle", () => { if (el("nm-s-verlauf").open) verlaufLaden(); });
el("nm-s-doks").addEventListener("toggle", () => { if (el("nm-s-doks").open) doksLaden(); });
el("nm-s-kartei").addEventListener("toggle", () => { if (el("nm-s-kartei").open) karteiLadenNeu(); });
el("nm-s-termine").addEventListener("toggle", () => { if (el("nm-s-termine").open) termineLadenNeu(); });
for (const id of ["nm-an", "nm-cc", "nm-bcc", "nm-betreff", "nm-stichworte", "nm-text"]) el(id).addEventListener("input", () => { NEU.dirty = true; });
el("nm-an").addEventListener("input", neuAmpelAn);
// Eine Mail in der Liste öffnen schließt die neue Mail (mit Rückfrage, wenn schon etwas geschrieben ist).
el("list").addEventListener("click", (ev) => {
  // 0.10.152: jede Zeile der Liste ist ein Knopf direkt in #list – mit data-id nur die vom Server gelieferten, ohne die
  // nach „Aktualisieren“ neu gebauten; geprüft wird deshalb die Lage, nicht das Merkmal
  const zeile = ev.target.closest("button");
  if (!zeile || zeile.parentElement !== el("list") || el("compose").hidden) return;
  if (!neuSchliessen(true)) { ev.stopImmediatePropagation(); ev.preventDefault(); }
}, true);
window.addEventListener("beforeunload", (ev) => { if (!el("compose").hidden && NEU.dirty) ev.preventDefault(); });
window.addEventListener("pagehide", () => archivEnde(true));
// Beim Scrollen verschwindet eine offene Vorschau (sie steht fest am Fenster).
document.addEventListener("scroll", () => { for (const t of document.querySelectorAll(".nm-tip")) t.hidden = true; }, true);
// 0.10.151: Solange die neue Mail offen ist, bleibt die geöffnete Mail verborgen – auch wenn ihr Laden erst danach
// fertig wird. Eine Mail aus der Liste schließt die neue Mail vorher (oben), dann darf sie wieder erscheinen.
new MutationObserver(() => { if (!el("compose").hidden && !el("work").hidden) el("work").hidden = true; })
  .observe(el("work"), { attributes: true, attributeFilter: ["hidden"] });
