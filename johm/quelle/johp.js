"use strict";
// Johp-Testseite (johp/AGENTS.md P3, P4, P5). Drei Spalten: Liste, Seitenbild, Feldvergleich.
// Alles mit DOM-Methoden; kein Wert aus einem Dokument wird als Markup eingesetzt.
const $ = id => document.getElementById(id);
const S = {liste: null, offen: null, seite: 1, seiten: 1, fertig: false, leerenBestaetigt: false, timer: null};

function el(tag, attrs, kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "on") for (const [ev, fn] of Object.entries(v)) node.addEventListener(ev, fn);
    else if (k === "text") node.textContent = v;
    else if (v === true) node.setAttribute(k, "");
    else if (v !== false && v != null) node.setAttribute(k, v);
  }
  for (const kid of [].concat(kids || [])) if (kid != null) node.append(kid);
  return node;
}
const note = (text, kind) => { const s = $("status"); s.textContent = text; s.dataset.kind = kind || ""; };
async function api(path, body) {
  const opt = {cache: "no-store"};
  if (body) { opt.method = "POST"; opt.headers = {"Content-Type": "application/json"}; opt.body = JSON.stringify(body); }
  const r = await fetch("api/" + path, opt);
  if (!r.ok) throw new Error(await r.text() || ("Fehler " + r.status));
  return r.json();
}
const zeit = s => s ? new Date(s * 1000).toLocaleString("de-DE", {dateStyle: "short", timeStyle: "short"}) : "";
const STATUS = {wartet: "wartet", liest: "wird gelesen …", fertig: "gelesen"};
const MARKE = {belegt: "im Text belegt", bildlesung: "am Bild gelesen, beide gleich", nicht_belegt: "nicht im Text", ungueltig: "verworfen", modellangabe: "nur Modell, nicht geprüft", leer: "leer"};
const LESER = {nuextract: "NuExtract", qwen: "Qwen"};
// P23: genau eine Person im Stamm ist sicher. Jeder Weg hat seine eigene Stufe und Zahl.
const STAMM = {bestaetigt: "Stamm bestätigt", aehnlich: "Stamm bestätigt (Schreibweise)", ergaenzt: "Stamm bestätigt (ergänzt)", name: "Stamm bestätigt (ohne Geb.-Datum)",
  abweichend: "Stamm bestätigt (ein Merkmal weicht ab)", einzeln: "Stamm bestätigt (nur ein Merkmal)", einzeln_abweichend: "Stamm bestätigt (ein Merkmal, eines weicht ab)",
  mehrere: "Stamm: mehrere", vorschlag: "Stamm: Vorschläge", keiner: "nicht im Stamm", fehler: "Stamm nicht erreichbar", keine_person: "Stamm: nicht gesucht"};
const PERSON = {barcode: "Person: Barcode", sicher: "Person: beide sicher", bild: "Person: am Bild gelesen", ein_modell: "Person: nur ein Modell", widerspruch: "Person: Widerspruch", keine: "keine Person"};

// ---------------------------------------------------------------- Liste und Zählung
function summe(docs) {
  const z = {}, pers = {barcode: 0, sicher: 0, bild: 0, ein_modell: 0, widerspruch: 0, keine: 0};
  const st = {bestaetigt: 0, aehnlich: 0, name: 0, ergaenzt: 0, abweichend: 0, einzeln: 0, einzeln_abweichend: 0, mehrere: 0, vorschlag: 0, keiner: 0};
  const SICHER = ["bestaetigt", "aehnlich", "name", "ergaenzt", "abweichend", "einzeln", "einzeln_abweichend"];
  let abw = 0, fertig = 0, abgeglichen = 0;
  for (const d of docs) {
    if (d.status !== "fertig") continue;
    fertig++; abw += d.abweichungen || 0;
    if (d.stamm in st) { st[d.stamm]++; abgeglichen++; }
    if (d.person in pers) pers[d.person]++;
    for (const [k, w] of Object.entries(d.zaehlung || {})) {
      z[k] = z[k] || {belegt: 0, bildlesung: 0, leer: 0, verworfen: 0, modellangabe: 0, fehler: 0};
      for (const [s, n] of Object.entries(w)) z[k][s] = (z[k][s] || 0) + n;
    }
  }
  const box = $("summe");
  const stat = el("div", {}, [statistikTabelle(S.liste && S.liste.statistik), leserTabelle(S.liste && S.liste.statistik_leser)]);
  if (!fertig) { box.replaceChildren(el("span", {text: "Noch nichts gelesen."})); return; }
  const spalten = [["belegt", "belegt"], ["leer", "leer"], ["verworfen", "verw."], ["modellangabe", "Modell"]];
  if (Object.values(z).some(w => w.bildlesung)) spalten.splice(1, 0, ["bildlesung", "Bild"]);
  if (Object.values(z).some(w => w.fehler)) spalten.push(["fehler", "Fehler"]);
  const kopf = el("tr", {}, [el("th", {text: "Leser"}), ...spalten.map(([, t]) => el("th", {text: t}))]);
  const zeilen = Object.entries(z).map(([k, w]) => el("tr", {}, [el("td", {text: LESER[k] || k}),
    ...spalten.map(([s]) => el("td", {text: String(w[s] || 0)}))]));
  box.replaceChildren(el("div", {text: `${fertig} gelesen · ${abw} Feld(er) mit abweichender Lesung`}),
    el("div", {class: "personen"}, Object.entries(pers).map(([k, n]) => el("span", {class: "marke p-" + k, text: `${PERSON[k].replace("Person: ", "")} ${n}`}))),
    abgeglichen ? el("div", {class: "personen", title: "Abgleich mit dem Spiegel der Stammdaten (P23: genau eine Person im Stamm ist sicher)"}, [el("span", {class: "marke s-bestaetigt", text: `sicher zugeordnet ${SICHER.reduce((a, k) => a + st[k], 0)} von ${abgeglichen}`})].concat(Object.entries(st).filter(([k, n]) => n || !SICHER.includes(k) || k === "bestaetigt").map(([k, n]) => el("span", {class: "marke s-" + k, text: `${STAMM[k].replace("Stamm bestätigt (", "(")} ${n}`})))) : null,
    el("table", {}, [el("thead", {}, kopf), el("tbody", {}, zeilen)]), stat);
}

// P10: Erfolgsquote je Stufe aus den Urteilen „stimmt“/„falsch“, mit 95-%-Bereich (Clopper-Pearson).
function statistikTabelle(st) {
  if (!st) return null;
  const pz = x => x == null ? "–" : (Math.round(x * 1000) / 10).toLocaleString("de-DE") + " %";
  const zeilen = Object.entries(st).filter(([, w]) => w.geprueft).map(([k, w]) => el("tr", {}, [
    el("td", {}, el("span", {class: "marke p-" + k, text: PERSON[k].replace("Person: ", "")})),
    el("td", {text: `${w.richtig}/${w.geprueft}`}), el("td", {text: pz(w.quote)}), el("td", {class: "bereich", text: w.unten == null ? "–" : `${Math.floor(w.unten * 100)}–${Math.ceil(w.oben * 100)} %`})]));
  if (!zeilen.length) return el("div", {class: "statistik"}, "Erfolgsquote: noch keine Zuordnung bewertet.");
  return el("div", {class: "statistik"}, [el("div", {text: "Erfolgsquote der Zuordnung (95-%-Bereich):"}),
    el("table", {}, [el("thead", {}, el("tr", {}, ["Stufe", "richtig", "Quote", "Bereich"].map(t => el("th", {text: t})))), el("tbody", {}, zeilen)])]);
}

// P10a: Lesung je Modell bewerten, für jedes gelesene Dokument (auch Fehler, Widerspruch, keine Person).
function leserTabelle(st) {
  if (!st || !Object.keys(st).length) return null;
  const pz = x => (Math.round(x * 1000) / 10).toLocaleString("de-DE") + " %";
  return el("div", {class: "statistik"}, [el("div", {text: "Lesung je Modell (95-%-Bereich):"}),
    el("table", {}, [el("thead", {}, el("tr", {}, ["Modell", "richtig", "Quote", "Bereich"].map(t => el("th", {text: t})))),
      el("tbody", {}, Object.entries(st).map(([k, w]) => el("tr", {}, [el("td", {text: LESER[k] || k}),
        el("td", {text: `${w.richtig}/${w.geprueft}`}), el("td", {text: pz(w.quote)}),
        el("td", {class: "bereich", text: `${Math.floor(w.unten * 100)}–${Math.ceil(w.oben * 100)} %`})]))) ])]);
}

async function bewerten(id, urteil, leser) {
  try {
    await api("bewerten/" + id, leser ? {urteil, leser} : {urteil});
    await laden();
    oeffnen(id, true);
  } catch (e) { note(e.message, "error"); }
}

async function laden() {
  try { S.liste = await api("liste"); } catch (e) { note(e.message, "error"); planen(20000); return; }
  $("ordner").textContent = S.liste.ordner;
  $("frist").textContent = S.liste.frist_stunden;
  const sel = $("schema");
  if (!sel.options.length) for (const [k, t] of Object.entries(S.liste.schemata)) sel.append(el("option", {value: k, text: t}));
  const docs = S.liste.dokumente;
  $("liste").replaceChildren(...docs.map(d => el("li", {"aria-current": String(d.id === S.offen), "data-id": d.id, on: {click: () => oeffnen(d.id)}}, [
    el("span", {class: "name", text: d.name}),
    d.person ? el("span", {class: "marke p-" + d.person, text: PERSON[d.person] + urteilKurz(d.urteile || {})}) : null,
    d.stamm && d.stamm !== "keine_person" ? el("span", {class: "marke s-" + d.stamm, text: STAMM[d.stamm] || d.stamm}) : null,
    el("span", {class: "info", text: [zeit(d.hochgeladen), S.liste.schemata[d.schema] || d.schema, STATUS[d.status] || d.status,
      d.abweichungen ? d.abweichungen + " abweichend" : null, d.codes.length ? d.codes.join(", ") : null].filter(Boolean).join(" · ")})])));
  if (!docs.length) $("liste").append(el("li", {class: "leer", text: "Noch keine Dokumente."}));
  summe(docs);
  const wartend = docs.filter(d => d.status !== "fertig").length;
  if (!$("status").dataset.kind || $("status").dataset.kind === "info")
    note(wartend ? `${wartend} Dokument(e) warten oder werden gelesen …` : `${docs.length} Dokument(e) im Testordner.`, "info");
  const offen = docs.find(d => d.id === S.offen);
  if (S.offen && !offen) { S.offen = null; leerAnzeigen(); }
  else if (offen && offen.status === "fertig" && !S.fertig) oeffnen(S.offen, true);
  else if (!S.offen && docs.length) oeffnen(docs[0].id);
  planen(wartend ? 4000 : 20000);
}
function planen(ms) { clearTimeout(S.timer); S.timer = setTimeout(laden, ms); }

// ---------------------------------------------------------------- Hochladen und Leeren
async function hochladen() {
  const files = [...$("dateien").files];
  if (!files.length) return;
  $("hoch").disabled = true;
  let n = 0, erste = null;
  try {
    for (const f of files) {
      note(`Lade ${f.name} hoch …`, "info");
      const r = await fetch("api/hochladen", {method: "POST", body: f, cache: "no-store",
        headers: {"Content-Type": "application/pdf", "X-Dateiname": encodeURIComponent(f.name), "X-Schema": $("schema").value}});
      if (!r.ok) throw new Error(f.name + ": " + (await r.text() || r.status));
      const {id} = await r.json();
      erste = erste || id; n++;
    }
    note(`${n} Datei(en) hochgeladen. John liest sie nacheinander.`, "info");
  } catch (e) { note(e.message, "error"); }
  $("dateien").value = "";
  $("hoch").disabled = false;
  if (erste) S.offen = erste;
  await laden();
  if (erste) oeffnen(erste);
}

async function alleNeu() {
  const b = $("alleneu");
  if (!S.neuBestaetigt) { S.neuBestaetigt = true; b.textContent = "Wirklich alle neu lesen?"; setTimeout(() => { S.neuBestaetigt = false; b.textContent = "Alle neu lesen"; }, 5000); return; }
  S.neuBestaetigt = false; b.textContent = "Alle neu lesen";
  try { const r = await api("alle_neu", {}); note(`${r.neu} Dokument(e) werden neu gelesen.`, "info"); } catch (e) { note(e.message, "error"); }
  await laden();
  if (S.offen) oeffnen(S.offen);
}

async function stammAlle() {
  const b = $("stammalle");
  b.disabled = true; note("Gleiche mit dem Spiegel ab …", "info");
  try {
    const r = await api("stamm_alle", {});
    note("Stamm abgeglichen: " + (Object.entries(r.stufen).map(([k, n]) => `${STAMM[k] || k} ${n}`).join(" · ") || "nichts zu tun"), "info");
  } catch (e) { note(e.message, "error"); }
  b.disabled = false;
  await laden();
  if (S.offen) oeffnen(S.offen, true);
}

async function leeren() {
  const b = $("leeren");
  if (!S.leerenBestaetigt) { S.leerenBestaetigt = true; b.textContent = "Wirklich alles löschen?"; setTimeout(() => { S.leerenBestaetigt = false; b.textContent = "Liste leeren"; }, 5000); return; }
  S.leerenBestaetigt = false; b.textContent = "Liste leeren";
  try { const r = await api("leeren", {}); note(`${r.geloescht} Dokument(e) gelöscht.`, "info"); } catch (e) { note(e.message, "error"); }
  S.offen = null; leerAnzeigen(); laden();
}

// ---------------------------------------------------------------- Detail
function leerAnzeigen() {
  $("bild").replaceChildren(el("p", {class: "leer", text: "Dokument links wählen."}));
  $("felder").replaceChildren();
}

function wertZelle(f) {
  if (!f) return el("td", {}, el("span", {class: "marke leer", text: "–"}));
  const verworfen = f.gelesen != null && f.uebernommen == null && !["leer", "bildlesung"].includes(f.status);
  return el("td", {}, [
    el("span", {class: "wert" + (verworfen ? " verworfen" : ""), text: f.gelesen == null ? "–" : f.gelesen}),
    el("span", {class: "marke " + f.status, title: f.code || "", text: MARKE[f.status] + (f.code && f.status !== "modellangabe" ? " · " + f.code : "")})]);
}

function vergleich(car, abweichend) {
  const leser = Object.keys(car.leser || {});
  const pfade = [], label = {};
  for (const k of leser) for (const f of car.leser[k].felder || []) if (!(f.pfad in label)) { pfade.push(f.pfad); label[f.pfad] = f.label; }
  const kopf = el("tr", {}, [el("th", {text: "Feld"}), ...leser.map(k => {
    const e = car.leser[k];
    return el("th", {}, [el("div", {text: LESER[k] || k}), el("div", {class: "codes", text: [e.modell, e.lesart, e.dauer_s != null ? e.dauer_s + " s" : null].filter(Boolean).join(" · ")}),
      e.fehler ? el("div", {class: "fehler", text: e.fehler}) : null]);
  })]);
  const zeilen = pfade.map(p => el("tr", {class: abweichend.includes(p) ? "abweichung" : null}, [
    el("td", {}, [label[p], abweichend.includes(p) ? el("div", {}, el("span", {class: "marke abw", text: "Lesungen weichen ab"})) : null]),
    ...leser.map(k => wertZelle((car.leser[k].felder || []).find(f => f.pfad === p)))]));
  const codes = el("tr", {}, [el("td", {text: "Prüfcodes"}), ...leser.map(k => el("td", {class: "codes", text: (car.leser[k].codes || []).join(", ") || "–"}))]);
  const person = el("tr", {}, [el("td", {text: "Übernommen"}), ...leser.map(k => {
    const w = car.leser[k].werte;
    if (!w) return el("td", {text: "–"});
    if ("patient" in w) return el("td", {text: w.patient ? [w.patient.nachname, w.patient.vorname, w.patient.geburtsdatum].join(", ") : "keine Person"});
    return el("td", {text: [w.nachname, w.vorname, w.geburtsdatum].filter(Boolean).join(", ") || "–"});
  })]);
  return el("table", {class: "grid spalten"}, [el("thead", {}, kopf), el("tbody", {}, [person, ...zeilen, codes])]);
}

// P8: die Werte, wie sie im Sidecar stehen (je Leser `werte`), zusätzlich zum Feldvergleich.
function urteilKurz(u) {
  const w = Object.entries(u);
  if (!w.length) return "";
  const falsch = w.filter(([, v]) => v === "falsch").map(([k]) => LESER[k] || k);
  return falsch.length ? " ✗ " + falsch.join(", ") : " ✓";
}

// Knöpfe ✓/✗ je Modell; nochmal klicken nimmt das Urteil zurück.
function urteilZeile(d) {
  const u = d.meta.urteile || {};
  const leser = Object.keys(d.sidecar.leser || {});
  const alleRichtig = leser.length && leser.every(k => u[k] === "richtig");
  return el("div", {class: "row urteil"}, [
    el("span", {text: "Lesung geprüft:"}),
    ...leser.flatMap(k => [el("strong", {text: LESER[k] || k}),
      el("button", {type: "button", class: u[k] === "richtig" ? "gewaehlt" : "quiet", text: "✓", title: "stimmt",
        on: {click: () => bewerten(d.id, u[k] === "richtig" ? null : "richtig", k)}}),
      el("button", {type: "button", class: u[k] === "falsch" ? "gewaehlt falsch" : "quiet", text: "✗", title: "falsch",
        on: {click: () => bewerten(d.id, u[k] === "falsch" ? null : "falsch", k)}})]),
    el("button", {type: "button", class: alleRichtig ? "gewaehlt" : "quiet", text: "beide ✓",
      on: {click: () => bewerten(d.id, alleRichtig ? null : "richtig")}}),
    el("span", {class: "codes", text: "Tasten: S beide stimmen · N NuExtract falsch · Q Qwen falsch"})]);
}

// P11: Barcode der Blankoformularbedruckung, mit Abgleich je Modell.
function barcodeBlock(car, abgleich) {
  const b = car.barcode;
  if (!b) return null;
  const zeilen = [["Nachname", b.nachname], ["Vorname", b.vorname], ["Geburtsdatum", b.geburtsdatum],
    ["Versichertennummer", b.versichertennummer ? b.versichertennummer + (b.vnr_gueltig ? " (Prüfziffer stimmt)" : " (Prüfziffer falsch)") : null],
    ["Kostenträgerkennung", b.kostentraegerkennung], ["Ausstellungsdatum", b.ausstellungsdatum]];
  const urteil = v => v === true ? "dieselbe Person" : v === false ? "andere Person – Modell liegt falsch" : "keine Person übernommen";
  return el("div", {class: "barcode"}, [
    el("h3", {text: `Barcode · Muster ${b.muster} · Seite ${b.seite}`}),
    el("table", {class: "grid"}, el("tbody", {}, zeilen.map(([k, v]) => el("tr", {}, [el("td", {text: k}),
      el("td", {class: v == null ? "codes" : null}, el("code", {text: v == null ? "–" : String(v)}))])))),
    el("p", {class: "codes", text: Object.entries(abgleich).map(([k, v]) => `${LESER[k] || k}: ${urteil(v)}`).join(" · ")})]);
}

// P18: Abgleich mit dem Spiegel. Die Werte in der Spalte „Spiegel“ kommen aus dem Stamm, nicht vom Dokument,
// und stehen nicht im Sidecar.
function stammBlock(st) {
  if (!st || !st.stufe || st.stufe === "aus") return null;
  const tag = t => t ? t.split("-").reverse().join(".") : "";
  const stand = st.stand ? " · Stand " + new Date(st.stand).toLocaleString("de-DE", {dateStyle: "short", timeStyle: "short"}) : "";
  const titel = st.stufe === "fehler" && st.grund === "rechte" ? "Stamm: Leserechte fehlen" : st.stufe === "fehler" && st.grund === "anmeldung" ? "Stamm: Anmeldung abgelehnt" : STAMM[st.stufe] || st.stufe;
  const kopf = el("h3", {}, [el("span", {class: "marke gross s-" + st.stufe, text: titel}), el("span", {class: "quelle", text: " Daten aus dem Spiegel" + stand})]);
  const g = st.gelesen || {};
  const les = k => { const w = [].concat(g[k] || []).map(x => k === "geburtsdatum" ? tag(x) : x); return w.length ? w.join(" / ") : null; };
  const zelle = (wert, urteil) => el("td", {class: "aus-spiegel" + (urteil === "nein" ? " anders" : urteil === "teil" || urteil === "aehnlich" ? " teil" : urteil === "fehlt" ? " neu" : ""),
    title: {ja: "stimmt mit der Lesung überein", teil: "ein ganzer Teil des Namens stimmt überein", aehnlich: "ähnliche Schreibweise (ein oder zwei Zeichen anders)", nein: "weicht von der Lesung ab", fehlt: "nicht gelesen – aus dem Stamm"}[urteil] || null},
    [el("code", {text: wert == null || wert === "" ? "–" : wert}), urteil === "fehlt" ? el("span", {class: "codes", text: " aus dem Stamm ergänzt"}) : urteil === "nein" ? el("span", {class: "codes", text: " weicht ab"}) : null]);
  const vermerk = st.hinweis === "uneins" ? el("p", {class: "codes", text: "Die Modelle waren sich uneins; der Stamm entscheidet."})
    : st.hinweis === "verworfen" ? el("p", {class: "codes", text: "Gesucht mit Lesungen, die die Prüfung nicht übernommen hat."}) : null;
  const WORT = {ja: "✓", teil: "nur ein Teil stimmt", aehnlich: "ähnlich geschrieben", nein: "weicht ab", fehlt: "nicht gelesen"};
  const grund = u => [["Nachname", u.nachname], ["Vorname", u.vorname], ["Geburtsdatum", u.geburtsdatum]].map(([n, w]) => `${n} ${WORT[w] || "–"}`).join(" · ");
  let inhalt;
  if (st.person) {
    const p = st.person, u = p.passt || {};
    const zeile = (name, gel, sp, urteil) => el("tr", {}, [el("td", {text: name}), el("td", {}, el("code", {text: gel == null || gel === "" ? "–" : gel})), zelle(sp, urteil)]);
    inhalt = [el("table", {class: "grid spalten"}, [
      el("thead", {}, el("tr", {}, [el("th", {text: ""}), el("th", {text: "gelesen (Dokument)"}), el("th", {text: "Spiegel (Stamm)"})])),
      el("tbody", {}, [zeile("Nachname", les("nachname"), p.nachname, u.nachname), zeile("Vorname", les("vorname"), p.vorname, u.vorname),
        zeile("Geburtsdatum", les("geburtsdatum"), tag(p.geburtsdatum), u.geburtsdatum),
        zeile("Ablageschlüssel", null, p.patid_ext), zeile("zuletzt da", null, p.letzter_besuch ? tag(p.letzter_besuch) : "noch kein Besuch erfasst"),
        zeile("Behandler", null, p.behandler)])]),
      vermerk,
      (() => {  // P23: sagt, worauf die Zuordnung beruht; kein „bitte prüfen“ mehr bei genau einer Person
        const N = {nachname: "Nachname", vorname: "Vorname", geburtsdatum: "Geburtsdatum"};
        const worauf = (st.passend || []).map(k => N[k]).join(" und ");
        const satz = {aehnlich: "Genau eine Person im Stamm passt; ein Name ist im Stamm anders geschrieben oder länger bzw. kürzer (z. B. zweiter Vorname).",
          ergaenzt: `Nicht alles wurde gelesen; genau eine Person im Stamm passt zu ${worauf}.`,
          name: "Auf dem Dokument wurde kein Geburtsdatum gelesen; genau eine Person im Stamm trägt diesen Namen.",
          abweichend: `${N[st.weicht] || "Ein Merkmal"} weicht ab; genau eine Person im Stamm passt zu ${worauf}.`,
          einzeln: `Gelesen wurde nur: ${worauf}, von beiden Modellen gleich. Genau eine Person im Stamm passt dazu.`,
          einzeln_abweichend: `Nur ${worauf} passt, von beiden Modellen gleich gelesen; ${N[st.weicht] || "ein weiteres Merkmal"} weicht ab. Genau eine Person im Stamm passt dazu.`}[st.stufe];
        return satz ? el("p", {class: st.stufe === "einzeln_abweichend" || st.stufe === "abweichend" ? "anders" : "codes", text: satz}) : null;
      })(),
      st.vnr_gleich === true ? el("p", {class: "gleich", text: "Versichertennummer aus dem Barcode stimmt mit dem Stamm überein."}) : null,
      st.vnr_gleich === false ? el("p", {class: "anders", text: "Versichertennummer aus dem Barcode weicht vom Stamm ab – bitte prüfen."}) : null];
  } else if (st.stufe === "mehrere" || st.stufe === "vorschlag" || st.stufe === "keiner") {
    const v = st.vorschlaege || [];
    const satz = st.stufe === "mehrere" ? `${st.treffer} Personen im Stamm passen gleich gut – nicht eindeutig. ` + (st.vnr_verschieden ? "Die Versichertennummern unterscheiden sich: verschiedene Personen, Handarbeit." : "Vermutlich doppelt angelegt.")
      : st.stufe === "vorschlag" ? (st.treffer === 1 ? "Eine Person passt, aber nur in einem Merkmal, das nur ein Modell gelesen hat – nicht sicher:" : "Keine eindeutige Person. Diese Personen aus dem Stamm passen teilweise:")
      : "Kein Treffer im Stamm. Das heißt nicht „unbekannte Person“: Der Spiegel hat den Stand der letzten Befüllung.";
    const gelesenZeile = [les("nachname"), les("vorname"), les("geburtsdatum")].some(Boolean)
      ? el("p", {}, [el("span", {class: "codes", text: "gelesen: "}), el("code", {text: [les("nachname"), les("vorname"), les("geburtsdatum")].map(x => x || "–").join(" · ")})]) : null;
    inhalt = [el("p", {class: st.stufe === "keiner" ? null : "anders", text: satz}), gelesenZeile, v.length ? el("table", {class: "grid vorschlaege"}, [
      el("thead", {}, el("tr", {}, ["Ablageschlüssel", "Nachname", "Vorname", "Geburtsdatum", "zuletzt da", "Behandler", "passt"].map(t => el("th", {text: t})))),
      el("tbody", {}, v.map(p => el("tr", {}, [zelle(p.patid_ext), zelle(p.nachname, p.passt.nachname === "fehlt" ? null : p.passt.nachname), zelle(p.vorname, p.passt.vorname === "fehlt" ? null : p.passt.vorname),
        zelle(tag(p.geburtsdatum), p.passt.geburtsdatum === "fehlt" ? null : p.passt.geburtsdatum), zelle(p.letzter_besuch ? tag(p.letzter_besuch) : "–"), zelle(p.behandler), el("td", {class: "codes", text: grund(p.passt || {})})])))]) : null, vermerk];
  } else if (st.stufe === "fehler") {
    inhalt = el("p", {class: "fehler", text: {rechte: "Der Benutzer darf im Spiegel nicht alle nötigen Spalten lesen (Ablageschlüssel, Namensvorsatz, Versichertennummer).",
      anmeldung: "Der Spiegel lehnt die Anmeldung ab (Benutzer oder Kennwort)."}[st.grund] || "Der Spiegel war nicht erreichbar."});
  } else {
    inhalt = el("p", {class: "codes", text: "Nicht gesucht: Auf dem Dokument wurde weder Name noch Geburtsdatum gelesen."});
  }
  return el("div", {class: "spiegel"}, [kopf].concat(inhalt));
}

function sidecarWerte(car) {
  const leser = Object.keys(car.leser || {});
  const flach = w => {
    const out = {};
    for (const [k, v] of Object.entries(w || {})) {
      if (v && typeof v === "object") for (const [k2, v2] of Object.entries(v)) out[`${k}.${k2}`] = v2;
      else out[k] = v;
    }
    return out;
  };
  const werte = Object.fromEntries(leser.map(k => [k, flach(car.leser[k].werte)]));
  const schluessel = [];
  for (const k of leser) for (const s of Object.keys(werte[k])) if (!schluessel.includes(s)) schluessel.push(s);
  const zelle = v => el("td", {class: v == null ? "codes" : null}, el("code", {text: v == null ? "null" : String(v)}));
  return el("div", {class: "sidecar"}, [
    el("h3", {text: "Werte im Sidecar"}),
    el("table", {class: "grid"}, [
      el("thead", {}, el("tr", {}, [el("th", {text: "Schlüssel"}), ...leser.map(k => el("th", {text: LESER[k] || k}))])),
      el("tbody", {}, schluessel.map(s => el("tr", {}, [el("td", {}, el("code", {text: s})), ...leser.map(k => zelle(werte[k][s]))])))])]);
}

function seiteZeigen(id) {
  const img = $("seitenbild");
  if (!img) return;
  img.src = `api/bild/${id}?seite=${S.seite}`;
  img.alt = `Seite ${S.seite}`;
  $("seitenzahl").textContent = `Seite ${S.seite} von ${S.seiten}`;
  $("zurueck").disabled = S.seite <= 1;
  $("vor").disabled = S.seite >= S.seiten;
}
function blaettern(schritt) {
  if (!S.offen) return;
  const neu = Math.min(Math.max(1, S.seite + schritt), S.seiten);
  if (neu !== S.seite) { S.seite = neu; seiteZeigen(S.offen); }
}

async function oeffnen(id, still) {
  const wechsel = id !== S.offen || !still;
  S.offen = id;
  for (const li of $("liste").children) li.setAttribute("aria-current", String(li.dataset.id === id));
  const aktiv = [...$("liste").children].find(li => li.dataset.id === id);
  if (aktiv) aktiv.scrollIntoView({block: "nearest"});
  let d;
  try { d = await api("dokument/" + id); } catch (e) { note(e.message, "error"); return; }
  if (S.offen !== id) return; // inzwischen anderes Dokument gewählt
  const car = d.sidecar;
  S.fertig = !!(car && car.schema === d.meta.schema);
  const seiten = (car && car.seiten) || 1;
  if (wechsel) S.seite = 1;
  S.seiten = seiten;
  const wahl = el("select", {}, Object.entries(S.liste ? S.liste.schemata : {}).map(([k, t]) => el("option", {value: k, text: t, selected: k === d.meta.schema})));
  $("bild").replaceChildren(
    el("h2", {text: d.meta.name}),
    el("div", {class: "row"}, [
      el("button", {type: "button", class: "quiet", id: "zurueck", text: "◀", on: {click: () => blaettern(-1)}}),
      el("span", {id: "seitenzahl"}),
      el("button", {type: "button", class: "quiet", id: "vor", text: "▶", on: {click: () => blaettern(1)}})]),
    el("img", {id: "seitenbild"}));
  seiteZeigen(id);
  const aktionen = el("div", {class: "row"}, [
    el("label", {}, ["Neu lesen als ", wahl]),
    el("button", {type: "button", text: "Neu lesen", on: {click: async () => { try { await api("neu/" + id, {schema: wahl.value}); S.fertig = false; note("Wird neu gelesen …", "info"); laden(); oeffnen(id, true); } catch (e) { note(e.message, "error"); } }}}),
    car ? el("a", {href: "api/sidecar/" + id, download: id + ".johp.json", text: "Sidecar"}) : null,
    el("button", {type: "button", class: "quiet", text: "Löschen", on: {click: async () => {
      const docs = S.liste ? S.liste.dokumente : [];
      const i = docs.findIndex(x => x.id === id);
      try { await api("loeschen/" + id, {}); } catch (e) { note(e.message, "error"); return; }
      const nachbar = docs[i + 1] || docs[i - 1];
      S.offen = nachbar ? nachbar.id : null;
      if (!S.offen) leerAnzeigen();
      await laden();
      if (S.offen) oeffnen(S.offen);
    }}})]);
  let inhalt;
  if (!S.fertig) inhalt = el("p", {text: "Noch nicht gelesen. Die Anzeige erscheint, sobald John fertig ist."});
  else inhalt = el("div", {}, [
    el("p", {class: "codes", text: `Schema ${S.liste.schemata[car.schema] || car.schema} · Text: ${car.textquelle} · ${car.seiten} Seite(n) · ${car.dauer_s} s` +
      (car.hinweise && car.hinweise.length ? " · " + car.hinweise.join(", ") : "")}),
    urteilZeile(d),
    d.person ? el("p", {}, el("span", {class: "marke gross p-" + d.person, text: PERSON[d.person] +
      ({barcode: " – aus dem Barcode des Formulars (Muster " + ((car.barcode || {}).muster || "?") + ")", sicher: " – beide Modelle übernehmen dieselbe Person", bild: " – nicht im Text, beide Modelle lesen gleich, bitte prüfen", ein_modell: " – bitte prüfen", widerspruch: " – die Modelle lesen verschiedene Personen", keine: ""}[d.person] || "")})) : null,
    car.hinweise && car.hinweise.includes("KEIN_TEXT_ZUR_PRUEFUNG") ? el("p", {class: "fehler", text: "Kein Text zur Prüfung: Werte konnten nicht gegen das Dokument geprüft werden."}) : null,
    barcodeBlock(car, d.barcode_abgleich || {}),
    stammBlock(d.stamm),
    vergleich(car, d.abweichungen || []),
    sidecarWerte(car)]);
  $("felder").replaceChildren(aktionen, inhalt);
  if (wechsel) $("felder").scrollTop = 0;
}

function umschalten(id, leser) {
  const d = (S.liste ? S.liste.dokumente : []).find(x => x.id === id);
  const jetzt = d && d.urteile ? d.urteile[leser] : null;
  bewerten(id, jetzt === "falsch" ? null : "falsch", leser);
}

function naechstes(schritt) {
  const docs = S.liste ? S.liste.dokumente : [];
  if (!docs.length) return;
  const i = docs.findIndex(d => d.id === S.offen);
  const j = i < 0 ? 0 : Math.min(Math.max(0, i + schritt), docs.length - 1);
  if (docs[j].id !== S.offen) oeffnen(docs[j].id);
}

document.addEventListener("keydown", e => {
  if (e.altKey || e.ctrlKey || e.metaKey || /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return;
  const k = e.key;
  if (k === "ArrowDown" || k === "j" || k === "J") { e.preventDefault(); naechstes(1); }
  else if (k === "ArrowUp" || k === "k" || k === "K") { e.preventDefault(); naechstes(-1); }
  else if ((k === "s" || k === "S") && S.offen) { e.preventDefault(); bewerten(S.offen, "richtig"); }
  else if ((k === "n" || k === "N") && S.offen) { e.preventDefault(); umschalten(S.offen, "nuextract"); }
  else if ((k === "q" || k === "Q") && S.offen) { e.preventDefault(); umschalten(S.offen, "qwen"); }
  else if (k === "ArrowRight") { e.preventDefault(); blaettern(1); }
  else if (k === "ArrowLeft") { e.preventDefault(); blaettern(-1); }
});
$("hoch").addEventListener("click", () => $("dateien").click());
$("dateien").addEventListener("change", hochladen);
$("leeren").addEventListener("click", leeren);
$("alleneu").addEventListener("click", alleNeu);
$("stammalle").addEventListener("click", stammAlle);
laden();
