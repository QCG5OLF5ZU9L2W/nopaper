"use strict";
// Johp-Testseite (johp/AGENTS.md P3, P4). Alles mit DOM-Methoden; kein Wert aus einem Dokument wird als Markup eingesetzt.
const $ = id => document.getElementById(id);
const S = {liste: null, offen: null, seite: 1, leerenBestaetigt: false, timer: null};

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
const MARKE = {belegt: "im Text belegt", nicht_belegt: "nicht im Text", ungueltig: "verworfen", modellangabe: "nur Modell, nicht geprüft", leer: "leer"};
const LESER = {nuextract: "NuExtract", qwen: "Qwen"};

async function laden() {
  try {
    S.liste = await api("liste");
  } catch (e) { note(e.message, "error"); return; }
  $("ordner").textContent = S.liste.ordner;
  $("frist").textContent = S.liste.frist_stunden;
  const sel = $("schema");
  if (!sel.options.length) for (const [k, t] of Object.entries(S.liste.schemata)) sel.append(el("option", {value: k, text: t}));
  const body = $("liste").tBodies[0];
  body.replaceChildren(...S.liste.dokumente.map(d => el("tr", {"aria-current": String(d.id === S.offen), on: {click: () => oeffnen(d.id)}}, [
    el("td", {text: d.name}), el("td", {text: zeit(d.hochgeladen)}), el("td", {text: S.liste.schemata[d.schema] || d.schema}),
    el("td", {text: STATUS[d.status] || d.status}), el("td", {class: "codes", text: d.codes.join(", ")})])));
  if (!S.liste.dokumente.length) body.append(el("tr", {}, el("td", {colspan: 5, text: "Noch keine Dokumente."})));
  const wartend = S.liste.dokumente.filter(d => d.status !== "fertig").length;
  note(wartend ? `${wartend} Dokument(e) warten oder werden gelesen …` : `${S.liste.dokumente.length} Dokument(e) im Testordner.`);
  const offen = S.liste.dokumente.find(d => d.id === S.offen);
  if (offen && offen.status === "fertig" && $("detail").dataset.fertig !== "1") oeffnen(S.offen, true);
  clearTimeout(S.timer);
  S.timer = setTimeout(laden, wartend ? 4000 : 20000);
}

async function hochladen() {
  const files = [...$("dateien").files];
  if (!files.length) { note("Bitte zuerst eine oder mehrere PDF-Dateien wählen.", "warn"); return; }
  $("hoch").disabled = true;
  let n = 0;
  try {
    for (const f of files) {
      note(`Lade ${f.name} hoch …`);
      const r = await fetch("api/hochladen", {method: "POST", body: f, cache: "no-store",
        headers: {"Content-Type": "application/pdf", "X-Dateiname": encodeURIComponent(f.name), "X-Schema": $("schema").value}});
      if (!r.ok) throw new Error(f.name + ": " + (await r.text() || r.status));
      const {id} = await r.json();
      if (n === 0) S.offen = id;
      n++;
    }
    $("dateien").value = "";
    note(`${n} Datei(en) hochgeladen. John liest sie nacheinander.`);
  } catch (e) { note(e.message, "error"); }
  $("hoch").disabled = false;
  await laden();
  if (S.offen) oeffnen(S.offen);
}

async function leeren() {
  const b = $("leeren");
  if (!S.leerenBestaetigt) { S.leerenBestaetigt = true; b.textContent = "Wirklich alles löschen?"; setTimeout(() => { S.leerenBestaetigt = false; b.textContent = "Liste leeren"; }, 5000); return; }
  S.leerenBestaetigt = false; b.textContent = "Liste leeren";
  try { const r = await api("leeren", {}); note(`${r.geloescht} Dokument(e) gelöscht.`); } catch (e) { note(e.message, "error"); }
  S.offen = null; $("detail").hidden = true;
  laden();
}

function wertZelle(f) {
  if (!f) return el("td", {}, el("span", {class: "marke leer", text: "–"}));
  const verworfen = f.gelesen != null && f.uebernommen == null && f.status !== "leer";
  return el("td", {}, [
    el("span", {class: "wert" + (verworfen ? " verworfen" : ""), text: f.gelesen == null ? "–" : f.gelesen}),
    el("span", {class: "marke " + f.status, title: f.code || "", text: MARKE[f.status] + (f.code && f.status !== "modellangabe" ? " · " + f.code : "")})]);
}

function vergleich(car) {
  const leser = Object.keys(car.leser || {});
  const pfade = [], label = {};
  for (const k of leser) for (const f of car.leser[k].felder || []) if (!(f.pfad in label)) { pfade.push(f.pfad); label[f.pfad] = f.label; }
  const kopf = el("tr", {}, [el("th", {text: "Feld"}), ...leser.map(k => {
    const e = car.leser[k];
    return el("th", {}, [el("div", {text: LESER[k] || k}), el("div", {class: "codes", text: [e.modell, e.lesart, e.dauer_s != null ? e.dauer_s + " s" : null].filter(Boolean).join(" · ")}),
      e.fehler ? el("div", {class: "fehler", text: e.fehler}) : null]);
  })]);
  const zeilen = pfade.map(p => el("tr", {}, [el("td", {text: label[p]}),
    ...leser.map(k => wertZelle((car.leser[k].felder || []).find(f => f.pfad === p)))]));
  const codes = el("tr", {}, [el("td", {text: "Prüfcodes"}), ...leser.map(k => el("td", {class: "codes", text: (car.leser[k].codes || []).join(", ") || "–"}))]);
  const patient = el("tr", {}, [el("td", {text: "Übernommen"}), ...leser.map(k => {
    const w = car.leser[k].werte;
    if (!w) return el("td", {text: "–"});
    if ("patient" in w) return el("td", {text: w.patient ? [w.patient.nachname, w.patient.vorname, w.patient.geburtsdatum].join(", ") : "keine Person"});
    return el("td", {text: [w.nachname, w.vorname, w.geburtsdatum].filter(Boolean).join(", ") || "–"});
  })]);
  return el("table", {class: "grid"}, [el("thead", {}, kopf), el("tbody", {}, [...zeilen, patient, codes])]);
}

async function oeffnen(id, still) {
  S.offen = id;
  for (const tr of $("liste").tBodies[0].rows) tr.setAttribute("aria-current", "false");
  let d;
  try { d = await api("dokument/" + id); } catch (e) { note(e.message, "error"); return; }
  if (!still) S.seite = 1;
  const box = $("detail");
  box.hidden = false;
  const car = d.sidecar;
  box.dataset.fertig = car && car.schema === d.meta.schema ? "1" : "0";
  const seiten = (car && car.seiten) || 1;
  const bild = el("img", {alt: "Seite " + S.seite + " von " + d.meta.name, src: `api/bild/${id}?seite=${S.seite}`});
  const blaettern = el("div", {class: "row"}, [
    el("button", {type: "button", class: "quiet", disabled: S.seite <= 1, text: "◀", on: {click: () => { S.seite--; oeffnen(id, true); }}}),
    el("span", {text: `Seite ${S.seite} von ${seiten}`}),
    el("button", {type: "button", class: "quiet", disabled: S.seite >= seiten, text: "▶", on: {click: () => { S.seite++; oeffnen(id, true); }}})]);
  const wahl = el("select", {}, Object.entries(S.liste ? S.liste.schemata : {}).map(([k, t]) => el("option", {value: k, text: t, selected: k === d.meta.schema})));
  const aktionen = el("div", {class: "row"}, [
    el("label", {}, ["Neu lesen als ", wahl]),
    el("button", {type: "button", text: "Neu lesen", on: {click: async () => { try { await api("neu/" + id, {schema: wahl.value}); note("Wird neu gelesen …"); laden(); oeffnen(id); } catch (e) { note(e.message, "error"); } }}}),
    car ? el("a", {href: "api/sidecar/" + id, download: id + ".johp.json", text: "Sidecar herunterladen"}) : null,
    el("button", {type: "button", class: "quiet", text: "Dokument löschen", on: {click: async () => { try { await api("loeschen/" + id, {}); S.offen = null; box.hidden = true; laden(); } catch (e) { note(e.message, "error"); } }}})]);
  let inhalt;
  if (!car || box.dataset.fertig !== "1") inhalt = el("p", {text: "Noch nicht gelesen. Die Anzeige erscheint, sobald John fertig ist."});
  else inhalt = el("div", {}, [
    el("p", {class: "codes", text: `Schema ${S.liste.schemata[car.schema] || car.schema} · Text: ${car.textquelle} · ${car.seiten} Seite(n) · ${car.dauer_s} s` +
      (car.hinweise && car.hinweise.length ? " · " + car.hinweise.join(", ") : "")}),
    car.hinweise && car.hinweise.includes("KEIN_TEXT_ZUR_PRUEFUNG") ? el("p", {class: "fehler", text: "Kein Text zur Prüfung: Werte konnten nicht gegen das Dokument geprüft werden."}) : null,
    vergleich(car)]);
  box.replaceChildren(el("h2", {text: d.meta.name}), aktionen, el("div", {class: "split"}, [el("div", {class: "seite"}, [blaettern, bild]), el("div", {}, inhalt)]));
}

$("hoch").addEventListener("click", hochladen);
$("leeren").addEventListener("click", leeren);
laden();
