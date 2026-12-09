"use strict";
// Settings of the calendar extension. Everything is built with DOM methods; no value is ever put into markup.
const $ = id => document.getElementById(id);
const S = {settings: null, rev: 0, sources: {}, fixed: {}, history: [], found: null, dirty: false, vp: null};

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
const changed = () => { S.dirty = true; note("Ungespeicherte Änderungen.", "warn"); };
async function api(action, body) {
  const opt = {cache: "no-store"};
  if (body) { opt.method = "POST"; opt.headers = {"Content-Type": "application/json"}; opt.body = JSON.stringify(body); }
  const r = await fetch("api/" + action, opt);
  if (!r.ok) throw new Error(await r.text() || ("Fehler " + r.status));
  return r.json();
}
const fold = t => String(t).trim().toLowerCase();
const S_ = () => S.settings;

function section(title, hint, kids) {
  return el("section", {class: "box"}, [el("h2", {text: title}), hint ? el("p", {class: "hint", text: hint}) : null, ...kids]);
}
function source(key) {
  const src = S.sources[key] || "fehlt";
  return el("span", {class: "src", title: "Woher der Wert kommt", text: src === "Admin" ? "hier eingestellt" : src === "Datei" ? "aus kalender.json" : "fehlt"});
}
function numberField(label, key, min, max) {
  return el("label", {}, [label + " ", el("input", {type: "number", min, max, value: S_()[key] ?? "", on: {input: e => { S_()[key] = Number(e.target.value); changed(); }}}), source(key)]);
}
function chips(options, chosen, onToggle, label) {
  return el("div", {class: "chips", role: "group", "aria-label": label}, options.map(o => {
    const on = chosen.some(c => fold(c) === fold(o));
    return el("button", {type: "button", "aria-pressed": String(on), text: o, on: {click: () => { onToggle(o, !on); render(); changed(); }}});
  }));
}
function rasters() {
  const all = new Map();
  const add = t => { if (t && !all.has(fold(t))) all.set(fold(t), t.trim()); };
  (S_().free_titles || []).forEach(add);
  (S_().doctors || []).forEach(d => (d.rasters || []).forEach(add));
  Object.values(S_().appointment_types || {}).forEach(k => (k.free_titles || []).forEach(add));
  if (S.found) S.found.forEach(c => Object.keys(c.rasters).forEach(add));
  return [...all.values()].sort((a, b) => a.localeCompare(b, "de"));
}
function rasterCount(t) {
  if (!S.found) return null;
  return S.found.filter(c => (S_().calendars || []).some(x => x.path === c.path)).reduce((n, c) => n + (c.rasters[t] || 0), 0);
}

// J114 (1): the settings in areas with a menu. The fields are the same as before, only grouped; one Save for all.
const PAGES = [["kalender", "Kalender"], ["terminarten", "Terminarten"], ["behandler", "Ärztinnen und Ärzte"],
  ["nachrueckliste", "Nachrückliste"], ["vorlagen", "Mailvorlagen"], ["versand", "Versand"], ["system", "System"]];
const page = () => { const h = location.hash.slice(1); return PAGES.some(p => p[0] === h) ? h : "kalender"; };
function menu() {
  return el("div", {class: "adminnav", role: "navigation", "aria-label": "Bereiche"}, PAGES.map(([key, title]) =>
    el("button", {type: "button", "aria-current": page() === key ? "page" : false, text: title,
      on: {click: () => { location.hash = key; }}})));
}
function modeField() {
  const s = S_();
  return el("div", {class: "row"}, [
    el("label", {}, [el("input", {type: "radio", name: "mode", checked: s.mode === "preview", on: {change: () => { s.mode = "preview"; changed(); }}}), " Vorschau"]),
    el("label", {}, [el("input", {type: "radio", name: "mode", checked: s.mode === "live", on: {change: () => { s.mode = "live"; changed(); }}}), " Live"]),
    source("mode")]);
}
function mailboxesField() {
  const s = S_();
  return el("label", {}, ["Postfächer mit Kalender (eine Adresse je Zeile) ", source("mailboxes"),
    el("textarea", {rows: 2, on: {input: e => { s.mailboxes = e.target.value.split(/\s*\n\s*/).map(x => x.trim()).filter(Boolean); changed(); }}}, (s.mailboxes || []).join("\n"))]);
}
function areaField() {
  const s = S_();
  return el("label", {}, ["Fachgebiet der Praxis (hilft John, Dringlichkeit einzuordnen, z. B. „Gynäkologie und Geburtshilfe“) ",
    el("input", {type: "text", maxlength: 80, value: s.fachgebiet || "", on: {input: e => { s.fachgebiet = e.target.value; changed(); }}}), source("fachgebiet")]);
}
function followupField() {
  const s = S_();
  return el("label", {}, [el("input", {type: "checkbox", checked: !!s.followup_links, on: {change: e => { s.followup_links = e.target.checked; changed(); }}}),
    " Nachtrag mit Absage- und Verlegungslink an Patientinnen, deren Buchungsbestätigung die Links noch nicht hatte (höchstens 20 je Durchlauf, einmal je Termin) ", source("followup_links")]);
}
function visitplanField() {
  const s = S_();
  return el("label", {}, ["Terminarten für die Nachrückliste von VisitPlan (je Zeile „terminart=Kürzel“, z. B. vorsorge=KV; ohne Zeile nimmt John das Kürzel, das als freies Raster der Terminart eingetragen ist) ", source("visitplan_types"),
    el("textarea", {rows: 3, on: {input: e => { const m = {}; for (const line of e.target.value.split("\n")) { const [k, v] = line.split("=").map(x => (x || "").trim()); if (k && v) m[k] = v; } s.visitplan_types = m; changed(); }}},
      Object.entries(s.visitplan_types || {}).map(([k, v]) => k + "=" + v).join("\n"))]);
}
function privacyField() {
  const s = S_();
  return el("label", {}, ["Datenschutzhinweise der Praxis im Web (Link in jeder Mail, die John selbst schreibt, z. B. https://praxis.example.org/datenschutz) ",
    el("input", {type: "url", maxlength: 200, value: s.privacy_url || "", on: {input: e => { s.privacy_url = e.target.value.trim(); changed(); }}}), source("privacy_url")]);
}
function colorFields() {
  const s = S_();
  return [el("label", {}, ["Farbe für frei gewordene Termine nach Absage per Mail (#RRGGBB oder Farbname, leer = keine) ",
      el("input", {type: "text", maxlength: 20, value: s.freed_color || "", on: {input: e => { s.freed_color = e.target.value.trim(); changed(); }}}), source("freed_color")]),
    el("label", {}, ["Farbe für Termine mit gemeldeter Verspätung (J63; #RRGGBB oder Farbname, leer = keine; ohne Eintrag orange) ",
      el("input", {type: "text", maxlength: 20, value: s.late_color ?? "", on: {input: e => { s.late_color = e.target.value.trim(); changed(); }}}), source("late_color")])];
}
function optionalNumber(text, key, low, high) {
  return el("label", {}, [text + " ", el("input", {type: "number", min: low, max: high, value: S_()[key] ?? "",
    on: {input: e => { if (e.target.value) S_()[key] = Number(e.target.value); else delete S_()[key]; changed(); }}}), source(key)]);
}
function searchFields() {
  return el("div", {}, [el("div", {class: "row"}, [numberField("Suchzeitraum (Tage)", "default_days", 1, 1460), numberField("Obergrenze für die MFA (Tage)", "max_days_mfa", 1, 1460)]),
    // J113: the appointment dialogue by mail in rounds.
    el("div", {class: "row"}, [optionalNumber("Runden der Terminabstimmung (J113; leer = 3)", "rounds", 1, 6),
      optionalNumber("Erweiterung ab Runde 2 (Wochen; leer = 4)", "round_weeks", 1, 26),
      optionalNumber("Neubeginn der Zählung nach (Tagen; leer = 30)", "round_restart_days", 1, 365)])]);
}
function holdFields() {
  return el("div", {class: "row"}, [numberField("Bestätigungsfrist (Stunden)", "hold_hours", 1, 120), el("label", {}, ["Kontrollfenster vor Fristende (Wochen, J109; leer = 4) ", el("input", {type: "number", min: 1, max: 12, value: S_().control_weeks ?? "",
    on: {input: e => { if (e.target.value) S_().control_weeks = Number(e.target.value); else delete S_().control_weeks; changed(); }}}), source("control_weeks")])]);
}
function renderCalendars() {
  const s = S_();
  s.calendars = s.calendars || [];
  const rows = [];
  const known = new Map((S.found || []).map(c => [c.path, c]));
  const paths = [...new Set([...s.calendars.map(c => c.path), ...known.keys()])];
  for (const path of paths) {
    const f = known.get(path), entry = s.calendars.find(c => c.path === path);
    const swatch = el("span", {class: "swatch"}); if (f && f.color) swatch.style.background = f.color;
    const total = f ? Object.values(f.rasters).reduce((a, b) => a + b, 0) : null;
    rows.push(el("tr", {class: entry ? "" : "off"}, [
      el("td", {}, el("input", {type: "checkbox", checked: !!entry, "aria-label": "Kalender prüfen", on: {change: e => {
        const v = vpCalendar(path);
        if (e.target.checked) s.calendars.push(v ? Object.assign({path, label: vpLabel(v.p)}, v.year ? {year: Number(v.year)} : {}) : {path, label: (f && f.name || path).slice(0, 20)});
        else s.calendars = s.calendars.filter(c => c.path !== path);
        render(); changed(); }}})),
      el("td", {}, [swatch, " ", f ? f.name : path, el("div", {class: "hint", text: path}),
        vpCalendar(path) ? el("div", {class: "vp", text: "VisitPlan: " + vpCalendar(path).p.name + ", " + (vpCalendar(path).year || "alle Jahre")}) : null,
        entry && vpCalendar(path) && !(s.visitplan_links || {})[vpCalendar(path).p.id] && (s.doctors || []).length
          ? el("div", {class: "hint warn", text: "Nicht mit einem Behandler verknüpft: Er gilt als eigener Behandler, und die Regel „ein Kalender je Jahr“ sieht seinen alten Kalender nicht. Unter „Ärztinnen und Ärzte“ verknüpfen."}) : null]),
      el("td", {}, entry ? el("input", {type: "text", maxlength: 20, value: entry.label, "aria-label": "Kürzel", on: {input: e => { entry.label = e.target.value; changed(); }}}) : ""),
      el("td", {}, entry ? el("select", {"aria-label": "Art", on: {change: e => { entry.blocks_only = e.target.value === "block"; if (!entry.blocks_only) delete entry.blocks_only; changed(); }}}, [
        el("option", {value: "slots", selected: !entry.blocks_only, text: "Termine"}), el("option", {value: "block", selected: !!entry.blocks_only, text: "nur Sperrhinweise"})]) : ""),
      el("td", {}, entry ? el("input", {type: "number", min: 2000, max: 2100, placeholder: "alle", style: "width:6em", value: entry.year ?? "", "aria-label": "Jahr (J77)",
        title: "Nur in diesem Jahr suchen (J77). Leer: jedes Jahr.",
        on: {input: e => { const y = parseInt(e.target.value, 10); if (y >= 2000 && y <= 2100) entry.year = y; else delete entry.year; changed(); }}}) : ""),
      el("td", {text: f ? (f.writable ? "ja" : "nein") : "?"}),
      el("td", {text: total == null ? "?" : String(total)})]));
  }
  return section("Kalender", "Welche Nextcloud-Kalender John liest. Das Kürzel erscheint in Johns Vorschlägen und dient der Zuordnung zu Behandlern. „Nur Sperrhinweise“: Einträge dort sperren Zeiten, sind aber keine Plätze. Je Behandler und Jahr darf nur ein Terminkalender angehakt sein (J119): Umschalten auf VisitPlan heißt, den neuen Kalender anhaken und den alten abhaken.", [
    vpNote(),
    el("div", {class: "row"}, [el("button", {type: "button", text: S.found ? "Erneut aus Nextcloud lesen" : "Kalender aus Nextcloud lesen", on: {click: discover}}), source("calendars")]),
    el("table", {class: "grid"}, [el("thead", {}, el("tr", {}, ["prüfen", "Kalender", "Kürzel", "Art", "Jahr", "Schreibrecht", "freie Raster (8 Wochen)"].map(t => el("th", {text: t})))), el("tbody", {}, rows)])]);
}

function renderRasters() {
  const s = S_();
  s.free_titles = s.free_titles || [];
  const list = rasters();
  return section("Raster", "Rastertitel, die einen freien Platz bedeuten (Titel mit Doppelpunkt, z. B. „Termin:“). Nur markierte Raster bietet John per Mail an. Eintragen aus dem Chat geht in jedes freie Raster.", [
    el("table", {class: "grid"}, [el("thead", {}, el("tr", {}, ["frei für Vorschläge", "Raster", "gefunden"].map(t => el("th", {text: t})))),
      el("tbody", {}, list.map(t => el("tr", {}, [
        el("td", {}, el("input", {type: "checkbox", checked: s.free_titles.some(x => fold(x) === fold(t)), "aria-label": "frei für Vorschläge", on: {change: e => {
          s.free_titles = s.free_titles.filter(x => fold(x) !== fold(t)); if (e.target.checked) s.free_titles.push(t); render(); changed(); }}})),
        el("td", {text: t}), el("td", {text: rasterCount(t) == null ? "?" : String(rasterCount(t))})])))]),
    el("div", {class: "row"}, [el("input", {type: "text", id: "newraster", placeholder: "weiteres Raster, z. B. Vorsorge:", maxlength: 16}),
      el("button", {type: "button", text: "hinzufügen", on: {click: () => { const v = $("newraster").value.trim(); if (!/^[^\s:]{1,15}:$/.test(v)) { note("Raster als Wort mit Doppelpunkt eingeben.", "error"); return; }
        s.free_titles.push(v); render(); changed(); }}}), source("free_titles")])]);
}

function renderKinds() {
  const s = S_();
  s.appointment_types = s.appointment_types || {};
  const free = s.free_titles || [];
  const rows = Object.entries(s.appointment_types).map(([key, k]) => el("div", {class: "card"}, [
    el("div", {class: "row"}, [
      el("label", {}, ["Bezeichnung für Patientinnen ", el("input", {type: "text", value: k.label || "", maxlength: 60, on: {input: e => { k.label = e.target.value; changed(); }}})]),
      el("span", {class: "hint", text: "Kennung: " + key}),
      el("label", {}, [el("input", {type: "radio", name: "urgent", checked: k.urgent === true, on: {change: () => { Object.values(s.appointment_types).forEach(x => delete x.urgent); k.urgent = true; delete k.pregnancy; render(); changed(); }}}), " Akut"]),
      el("label", {}, [el("input", {type: "radio", name: "pregnancy", checked: k.pregnancy === true, on: {change: () => { Object.values(s.appointment_types).forEach(x => delete x.pregnancy); k.pregnancy = true; delete k.urgent; render(); changed(); }}}), " Schwangerschaft"]),
      el("label", {}, ["eigene Frist (Stunden) ", el("input", {type: "number", min: 1, max: s.hold_hours || 120, value: k.hold_hours ?? "", on: {input: e => { if (e.target.value) k.hold_hours = Number(e.target.value); else delete k.hold_hours; changed(); }}})]),
      el("button", {type: "button", class: "quiet", text: "entfernen", on: {click: () => { if (confirm("Terminart „" + (k.label || key) + "“ entfernen?")) { delete s.appointment_types[key]; render(); changed(); } }}})]),
    // J108: what the type is for, read by John when he assigns a request to a type; patients never see it.
    el("div", {class: "row"}, [el("label", {class: "wide"}, ["Wofür (für John) ", el("input", {type: "text", value: k.description || "", maxlength: 200, size: 80,
      placeholder: "z. B. jährliche Krebsfrüherkennung; nicht: Kontrolle nach auffälligem Befund",
      on: {input: e => { const v = e.target.value.replace(/\s+/g, " "); if (v.trim()) k.description = v; else delete k.description; changed(); }}})])]),
    chips(free, k.free_titles || [], (t, on) => { k.free_titles = (k.free_titles || []).filter(x => fold(x) !== fold(t)); if (on) k.free_titles.push(t); }, "Raster der Terminart")]));
  return section("Terminarten", "Was John in Mails erkennt und anbietet. Jede Terminart besteht aus einem oder mehreren freien Rastern. Ohne genannten Anlass sucht John in allen freien Rastern.", [
    ...rows,
    el("div", {class: "row"}, [el("input", {type: "text", id: "newkind", placeholder: "Kennung, z. B. vorsorge", maxlength: 20}),
      el("button", {type: "button", text: "Terminart hinzufügen", on: {click: () => { const v = $("newkind").value.trim().toLowerCase();
        if (!/^[a-z0-9_]{1,20}$/.test(v) || v === "allgemein" || v === "manuell" || s.appointment_types[v]) { note("Kennung: Kleinbuchstaben, Ziffern, _; nicht doppelt.", "error"); return; }
        s.appointment_types[v] = {label: "", free_titles: []}; render(); changed(); }}}), source("appointment_types")]),
    holdFields()]);
}
function renderPregnancy() {
  const s = S_();
  return section("Schwangerschaft, Rückfragen und Zusätze", null, [
    el("div", {class: "row"}, [
      el("span", {class: "hint", text: "Schwangerschaft (J69): John sucht nur im Raster der Terminart „Schwangerschaft“; ohne sie vergibt die MFA den Termin. Woche als Woche+Tag, gezählt ab dem ersten Tag der letzten Periode."}),
      el("label", {}, ["frühestens SSW ", el("input", {type: "text", maxlength: 5, size: 5, value: s.pregnancy_from ?? "6+1", on: {input: e => { s.pregnancy_from = e.target.value.trim(); changed(); }}}), source("pregnancy_from")]),
      el("label", {}, ["spätestens SSW ", el("input", {type: "text", maxlength: 5, size: 5, value: s.pregnancy_to ?? "8+0", on: {input: e => { s.pregnancy_to = e.target.value.trim(); changed(); }}}), source("pregnancy_to")]),
      el("button", {type: "button", class: "quiet", text: "keine Terminart für Schwangere", on: {click: () => { Object.values(s.appointment_types).forEach(x => delete x.pregnancy); render(); changed(); }}})]),
    el("label", {}, ["Satz im Entwurf bei medizinischen Fragen (J69; John beantwortet sie nie; leer = Vorgabe) ",
      el("input", {type: "text", maxlength: 300, size: 80, placeholder: "Ihre Fragen besprechen wir gern mit Ihnen persönlich, beim Rückruf oder beim Termin.", value: s.medical_reply || "", on: {input: e => { s.medical_reply = e.target.value; changed(); }}}), source("medical_reply")]),
    el("label", {}, ["Infolink Schwangerschaft (J70; steht im Entwurf bei Schwangerschaft und einer Frage zu Verhalten, Ernährung oder Sport; leer = kein Link) ",
      el("input", {type: "url", maxlength: 300, size: 80, value: s.pregnancy_info_url || "", on: {input: e => { s.pregnancy_info_url = e.target.value.trim(); changed(); }}}), source("pregnancy_info_url")]),
    el("label", {}, ["Satz mit Infolink ({link} steht für die Adresse; leer = Vorgabe) ",
      el("input", {type: "text", maxlength: 400, size: 80, placeholder: "Allgemeine Informationen zu Ernährung und Bewegung in der Schwangerschaft finden Sie beim Netzwerk Gesund ins Leben: {link}. Ihre persönlichen Fragen besprechen wir gern mit Ihnen beim Termin.", value: s.pregnancy_info_text || "", on: {input: e => { s.pregnancy_info_text = e.target.value; changed(); }}}), source("pregnancy_info_text")]),
    el("label", {}, ["Doppeltermin, wenn die Mail einen dieser Zusätze nennt (J64; je Zeile ein Wort, z. B. Brustultraschall; leer = nie) ", source("double_extras"),
      el("textarea", {rows: 3, on: {input: e => { s.double_extras = e.target.value.split(/\s*\n\s*/).map(x => x.trim()).filter(Boolean); changed(); }}}, (s.double_extras || []).join("\n"))])]);
}
function renderCalendarWork() {
  const s = S_();
  return section("Suche und Kalenderkopie", null, [searchFields(),
    el("div", {class: "row"}, [
      el("label", {}, ["Kalenderkopie im Arbeitsspeicher (J78) ",
        el("select", {on: {change: e => { s.calendar_copy = e.target.value; changed(); }}}, [
          ["an", "an: Suche aus der Kopie (schnell)"], ["probe", "Probe: Nextcloud zählt, Abweichungen ins Protokoll (langsam)"], ["aus", "aus: jede Suche bei Nextcloud"]]
          .map(([v, t]) => el("option", {value: v, selected: (s.calendar_copy || "an") === v, text: t}))), source("calendar_copy")]),
      el("label", {}, ["Hintergrundprüfung alle (Minuten) ", el("input", {type: "number", min: 1, max: 15, value: s.background_minutes ?? 2, style: "width:5em",
        on: {input: e => { const m = parseInt(e.target.value, 10); if (m >= 1 && m <= 15) s.background_minutes = m; else delete s.background_minutes; changed(); }}}), source("background_minutes")])]),
    el("label", {}, ["Sperrwörter für ganztägige Einträge (J94; ein ganztägiger Eintrag sperrt die Terminsuche in seinem Kalender nur, wenn er eines dieser Wörter enthält; sonst ist er ein Hinweis; eines je Zeile; leer = kein ganztägiger Eintrag sperrt) ", source("day_blocks"),
      el("textarea", {rows: 5, placeholder: "urlaub\ngeschlossen\npraxis zu\nbetriebsferien\nfortbildung\nkongress\nkrank\nabwesend\nnichts eintragen\nkeine termine\nkeine sprechstunde\nfeiertag\nbrückentag",
        on: {input: e => { const w = e.target.value.split(/\s*\n\s*/).map(x => x.trim()).filter(Boolean); if (w.length) s.day_blocks = w; else delete s.day_blocks; changed(); }}}, (s.day_blocks || []).join("\n"))]),
    el("label", {}, ["Freie Tage zusätzlich zu den bundesweiten Feiertagen (je Zeile JJJJ-MM-TT, jährlich MM-TT) ", source("extra_holidays"),
      el("textarea", {rows: 3, on: {input: e => { s.extra_holidays = e.target.value.split(/\s*\n\s*/).map(x => x.trim()).filter(Boolean); changed(); }}}, (s.extra_holidays || []).join("\n"))]), ...colorFields()]);
}
function renderSystem() {
  const s = S_();
  return section("Betrieb", "Vorschau: John zeigt Vorschläge, reserviert und bucht aber nichts. Live: John reserviert beim Senden und wertet Antworten aus.", [
    modeField(), mailboxesField(), areaField(), followupField(), privacyField(),
    el("label", {}, [el("input", {type: "checkbox", checked: s.chat_thinking !== false, on: {change: e => { s.chat_thinking = e.target.checked; changed(); }}}),
      " Denkmodus im Chatfeld (J98; John denkt vor jeder Antwort im Chat nach: versteht mehr, antwortet aber langsamer; Arbeit im Hintergrund immer ohne) ", source("chat_thinking")]),
    el("label", {}, ["Regelwerk der Praxis (J89; Ordner des Kollektivs in den Dateien des Nextcloud-Kontos von John; leer = aus) ",
      el("input", {type: "text", maxlength: 200, size: 60, value: s.rules_path ?? ".Kollektive/Praxis/Praxis-Regelwerk", on: {input: e => { s.rules_path = e.target.value.trim(); changed(); }}}), source("rules_path")]),
    el("label", {}, ["Richtlinien im Wortlaut (J141; Ordner mit einer Unterseite je Richtlinie, Readme.md mit Steckbrief und Freigabe; leer = aus) ",
      el("input", {type: "text", maxlength: 200, size: 60, value: s.guidelines_path ?? ".Kollektive/Praxis/Richtlinien", on: {input: e => { s.guidelines_path = e.target.value.trim(); changed(); }}}), source("guidelines_path")]),
    el("label", {}, ["Richtlinien: höchstens Zeichen je Aufruf (J141; 2.000–60.000, Vorgabe 30.000) ",
      el("input", {type: "number", min: 2000, max: 60000, step: 1000, value: s.guidelines_max ?? 30000, on: {input: e => { s.guidelines_max = Number(e.target.value); changed(); }}}), source("guidelines_max")])]);
}
function renderWaitlist() {
  return section("Nachrückliste", "Wie John Nachrücker an VisitPlan übergibt. Die Texte der Mails zur Nachrückliste stehen unter Mailvorlagen.", [visitplanField()]);
}
// J114 (2): every mail of John as a template. Empty change = default; KI-Hinweis and privacy line always fixed.
function preview(text) {
  const sample = (S.texts && S.texts.sample) || {};
  return String(text).replace(/\{([a-z_]+)\}/g, (m, k) => sample[k] ?? m);
}
// J119: VisitPlan as an additional source. Its data is only shown; stored here are links and what only John needs.
function vpIdents() {
  const out = [];
  for (const p of (S.vp && S.vp.practitioners) || []) for (const [year, ident] of Object.entries(p.calendars || {})) out.push({p, year, ident});
  return out;
}
function vpCalendar(path) { return vpIdents().find(v => path === v.ident || path.startsWith(v.ident + "_shared_by_")) || null; }
function vpLabel(p) {
  const linked = (S_().visitplan_links || {})[p.id];
  const doc = (S_().doctors || []).find(d => d.name === linked);
  if (doc && (doc.calendars || []).length) return doc.calendars[0];
  return p.name.split(/\s+/).filter(w => !/^(dr|prof|med|dipl)\.?$/i.test(w)).map(w => w[0]).join("").toUpperCase().slice(0, 20) || p.id.slice(0, 20);
}
function vpNote() {
  if (!S.vp) return el("p", {class: "hint", text: "VisitPlan: Planungsdaten werden gelesen …"});
  if (S.vp.error) return el("p", {class: "hint warn", text: "VisitPlan: " + S.vp.error + " John arbeitet mit den Angaben auf dieser Seite."});
  return el("p", {class: "hint", text: "VisitPlan: " + S.vp.practitioners.length + " Behandler, " + S.vp.types.length + " Terminarten, " + S.vp.closed + (S.vp.closed === 1 ? " Schließtag" : " Schließtage") + " gelesen (zusätzlich zu dieser Seite)."});
}
const withColon = c => c.endsWith(":") ? c : c + ":";
function isVariant(t, b) {
  return t !== b && /^s[A-Z]/.test(t.code) && (fold(t.code.slice(1)) === fold(b.code) || (b.name && t.name.startsWith(b.name + "_")));
}
function vpFamilies() {
  const types = (S.vp && S.vp.types) || [];
  const fams = [];
  for (const t of types) if (!types.some(b => isVariant(t, b))) fams.push({base: t, members: [t]});
  for (const t of types) { const b = types.find(x => isVariant(t, x)); const f = b && fams.find(x => x.base === b); if (f) f.members.push(t); }
  return fams;
}
function kindsOf(fam) {
  const codes = fam.members.map(m => fold(withColon(m.code)));
  return Object.entries(S_().appointment_types || {}).filter(([, k]) => (k.free_titles || []).some(t => codes.includes(fold(t))));
}
function addCodes(kind, fam) {
  const s = S_();
  s.free_titles = s.free_titles || [];
  for (const m of fam.members) {
    // 0.10.91: the spelling of an existing raster wins ("akut:" stays "akut:" for VisitPlan's "AKUT:").
    let c = withColon(m.code);
    const known = s.free_titles.find(x => fold(x) === fold(c));
    if (known) c = known; else s.free_titles.push(c);
    if (!(kind.free_titles || []).some(x => fold(x) === fold(c))) (kind.free_titles = kind.free_titles || []).push(c);
  }
}
function renderVpTypes() {
  const s = S_();
  if (!S.vp || S.vp.error) return section("Terminarten aus VisitPlan", null, [vpNote()]);
  s.visitplan_ignored = s.visitplan_ignored || [];
  const offeredBy = fam => S.vp.practitioners.filter(p => fam.members.some(m => p.types.includes(m.code))).map(p => p.name).join(", ") || "niemand";
  const fams = vpFamilies();
  const open = fams.filter(f => !kindsOf(f).length && !s.visitplan_ignored.includes(f.base.code));
  const kinds = Object.entries(s.appointment_types || {});
  const rows = fams.map(f => {
    const mapped = kindsOf(f), hidden = s.visitplan_ignored.includes(f.base.code);
    const status = mapped.length ? "gehört zu: " + mapped.map(([k, v]) => (v.label || k) + " (" + k + ")").join(", ")
      : hidden ? "nicht angeboten" : "neu aus VisitPlan, noch nicht zugeordnet – John bietet sie nicht per Mail an";
    const pick = el("select", {"aria-label": "Terminart wählen"}, kinds.map(([k, v]) => el("option", {value: k, text: (v.label || k) + " (" + k + ")"})));
    const actions = mapped.length ? [] : hidden
      ? [el("button", {type: "button", class: "quiet", text: "wieder einblenden", on: {click: () => { s.visitplan_ignored = s.visitplan_ignored.filter(c => c !== f.base.code); render(); changed(); }}})]
      : [el("button", {type: "button", text: "Als neue Terminart übernehmen", on: {click: () => {
            let key = (f.base.name || f.base.code).toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss").replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 16) || "art";
            if (key === "allgemein" || key === "manuell") key += "_vp";
            let n = 2, unique = key; while (s.appointment_types[unique]) unique = key.slice(0, 17) + "_" + n++;
            s.appointment_types[unique] = {label: (f.base.name || f.base.code).slice(0, 60), free_titles: []};
            addCodes(s.appointment_types[unique], f); render(); changed(); }}}),
         kinds.length ? pick : null,
         kinds.length ? el("button", {type: "button", text: "Zu dieser Terminart hinzufügen", on: {click: () => { addCodes(s.appointment_types[pick.value], f); render(); changed(); }}}) : null,
         el("button", {type: "button", class: "quiet", text: "nicht anbieten", on: {click: () => { s.visitplan_ignored.push(f.base.code); render(); changed(); }}})];
    return el("div", {class: "card" + (mapped.length || hidden ? "" : " neu")}, [
      el("div", {class: "row"}, [el("strong", {text: f.members.map(m => m.code).join(" · ")}), el("span", {text: f.base.name || ""}),
        f.base.duration ? el("span", {class: "hint", text: f.base.duration + " Minuten"}) : null,
        el("span", {class: "hint", text: "angeboten von: " + offeredBy(f)})]),
      el("div", {class: "hint", text: status}), actions.length ? el("div", {class: "row"}, actions) : null]);
  });
  return section("Terminarten aus VisitPlan", "Kürzel, Name und Dauer kommen aus VisitPlan. Varianten mit vorangestelltem „s“ gehören zur selben Versorgungsart (J119). Jede Art gehört zu einer oder mehreren Terminarten unten; erst dann bietet John sie per Mail an." +
    (open.length ? " " + open.length + " noch nicht zugeordnet." : ""), rows);
}
function renderVpDoctors() {
  const s = S_();
  if (!S.vp || S.vp.error) return section("Behandler aus VisitPlan", null, [vpNote()]);
  s.visitplan_links = s.visitplan_links || {};
  const names = (s.doctors || []).map(d => d.name).filter(Boolean);
  return section("Behandler aus VisitPlan", "Name, Kalender und Terminarten kommen aus VisitPlan. Verknüpft mit einem Behandler unten gelten alte und neue Kalender als eine Person; ohne Verknüpfung ist er ein eigener Behandler.",
    S.vp.practitioners.map(p => el("div", {class: "card"}, [
      el("div", {class: "row"}, [el("strong", {text: p.name}),
        el("label", {}, ["entspricht ", el("select", {on: {change: e => { if (e.target.value) s.visitplan_links[p.id] = e.target.value; else delete s.visitplan_links[p.id]; changed(); }}},
          [el("option", {value: "", text: "(eigener Behandler)", selected: !s.visitplan_links[p.id]}), ...names.map(n => el("option", {value: n, text: n, selected: s.visitplan_links[p.id] === n}))])])]),
      el("div", {class: "hint", text: "Kalender: " + (Object.entries(p.calendars).map(([y, c]) => (y || "alle Jahre") + ": " + c).join(", ") || "noch keiner")}),
      el("div", {class: "hint", text: "Terminarten: " + (p.types.join(" · ") || "keine")}),
      ...(() => {
        if (s.visitplan_links[p.id]) return [];
        const last = w => fold(String(w).trim().split(/\s+/).pop() || "");
        const same = names.filter(n => last(n) === last(p.name));
        return same.length === 1 ? [el("div", {class: "row"}, [el("span", {class: "hint warn", text: "Vorschlag: " + same[0]}),
          el("button", {type: "button", text: "verknüpfen", on: {click: () => { s.visitplan_links[p.id] = same[0]; render(); changed(); }}})])] : [];
      })()])));
}
function renderTemplates() {
  const s = S_();
  s.mail_texts = s.mail_texts || {};
  const T = S.texts || {groups: [], fixed: []};
  S.open = S.open || new Set();
  const groups = T.groups.map(g => {
    const changedCount = g.items.filter(i => i.key in s.mail_texts).length;
    const box = el("details", {class: "vorlagen", open: S.open.has(g.title), on: {toggle: e => { if (e.target.open) S.open.add(g.title); else S.open.delete(g.title); }}}, [
      el("summary", {text: g.title + (changedCount ? " · " + changedCount + " geändert" : "")}),
      g.hint ? el("p", {class: "hint", text: g.hint}) : null,
      ...g.items.map(i => {
        const value = i.key in s.mail_texts ? s.mail_texts[i.key] : i.default;
        const out = el("div", {class: "vorschau", text: preview(value)});
        const single = /subject$|_link$/.test(i.key);
        const input = single
          ? el("input", {type: "text", maxlength: 1500, value, "aria-label": g.title + ": " + i.label, on: {input: e => { set(i, e.target.value, out); }}})
          : el("textarea", {rows: Math.min(8, Math.max(2, Math.ceil(value.length / 90) + (value.match(/\n/g) || []).length)), "aria-label": g.title + ": " + i.label, on: {input: e => { set(i, e.target.value, out); }}}, value);
        return el("div", {class: "card vorlage"}, [
          el("div", {class: "row"}, [el("strong", {text: i.label}), i.key in s.mail_texts ? el("span", {class: "src", text: "geändert"}) : el("span", {class: "src", text: "Standard"}),
            i.fields.length ? el("span", {class: "hint", text: "Platzhalter: " + i.fields.map(f => "{" + f + "}").join(" ")}) : null,
            el("button", {type: "button", class: "quiet", text: "Standard", disabled: !(i.key in s.mail_texts), on: {click: () => { delete s.mail_texts[i.key]; render(); changed(); }}})]),
          input, el("div", {class: "hint", text: "Vorschau mit erfundenen Daten:"}), out]);
      })]);
    return box;
  });
  function set(i, value, out) {
    value = value.replace(/\r\n?/g, "\n");
    if (value === i.default) delete s.mail_texts[i.key]; else s.mail_texts[i.key] = value;
    out.textContent = preview(value);
    changed();
  }
  return section("Mailvorlagen", "Die Texte, aus denen John seine Mails und die Entwürfe der MFA zusammensetzt. Platzhalter in geschweiften Klammern setzt John ein; jeder Platzhalter des Standardtexts muss bleiben. „Standard“ setzt einen Text zurück. Andere Sprachen übersetzt John aus dem deutschen Text; Englisch bleibt wie im Programm.", [
    el("div", {class: "card"}, [el("strong", {text: "Immer angehängt, nicht änderbar (KI-Hinweis und Datenschutz, J43, J56)"}),
      ...T.fixed.map(t => el("div", {class: "vorschau", text: preview(t)}))]),
    ...groups, el("div", {class: "row"}, [source("mail_texts")])]);
}
function renderDoctors() {
  const s = S_();
  s.doctors = s.doctors || [];
  const labels = (s.calendars || []).map(c => c.label);
  const list = rasters();
  return section("Behandler", "Wem ein Platz gehört, entscheidet sein Raster. Der Kalender zählt nur für Raster, die niemandem zugeordnet sind. In Kalendern aus VisitPlan entscheidet immer der Kalender (J119).", [
    ...s.doctors.map((d, i) => el("div", {class: "card"}, [
      el("div", {class: "row"}, [el("label", {}, ["Name ", el("input", {type: "text", value: d.name || "", maxlength: 60, on: {input: e => { d.name = e.target.value; changed(); }}})]),
        el("label", {}, ["Name in der Kartei (J119; wie der Arzt im Praxisverwaltungssystem heißt, z. B. „Muster, Erika“) ", el("input", {type: "text", value: d.kartei || "", maxlength: 80,
          on: {input: e => { const v = e.target.value.trim(); if (v) d.kartei = v; else delete d.kartei; changed(); }}})]),
        el("button", {type: "button", class: "quiet", text: "entfernen", on: {click: () => { if (confirm("„" + (d.name || "Behandler") + "“ entfernen?")) { s.doctors.splice(i, 1); render(); changed(); } }}})]),
      el("div", {class: "hint", text: "Raster"}), chips(list, d.rasters || [], (t, on) => { d.rasters = (d.rasters || []).filter(x => fold(x) !== fold(t)); if (on) d.rasters.push(t); }, "Raster von " + d.name),
      el("div", {class: "hint", text: "Kalender"}), chips(labels, d.calendars || [], (t, on) => { d.calendars = (d.calendars || []).filter(x => x !== t); if (on) d.calendars.push(t); }, "Kalender von " + d.name)])),
    el("div", {class: "row"}, [el("button", {type: "button", text: "Behandler hinzufügen", on: {click: () => { s.doctors.push({name: "", rasters: [], calendars: []}); render(); changed(); }}}), source("doctors")])]);
}

function renderForward() {
  const s = S_();
  s.forward_recipients = s.forward_recipients || [];
  return section("Weiterleiten", "Empfänger, die im Mailarbeitsplatz beim Weiterleiten als Knopf erscheinen. Andere Adressen können dort trotzdem eingegeben werden.", [
    ...s.forward_recipients.map((r, i) => el("div", {class: "row"}, [
      el("input", {type: "text", value: r.name || "", placeholder: "Name", maxlength: 60, "aria-label": "Name", on: {input: e => { r.name = e.target.value; changed(); }}}),
      el("input", {type: "email", value: r.address || "", placeholder: "Adresse", "aria-label": "Adresse", on: {input: e => { r.address = e.target.value.trim(); changed(); }}}),
      el("button", {type: "button", class: "quiet", text: "entfernen", on: {click: () => { s.forward_recipients.splice(i, 1); render(); changed(); }}})])),
    el("div", {class: "row"}, [el("button", {type: "button", text: "Empfänger hinzufügen", on: {click: () => { s.forward_recipients.push({name: "", address: ""}); render(); changed(); }}}), source("forward_recipients")])]);
}

function renderActions() {
  return el("div", {class: "actions sticky"}, [el("button", {type: "button", text: "Prüfen", on: {click: () => run("pruefen")}}),
    el("button", {type: "button", text: "Speichern", on: {click: () => run("speichern")}}), el("pre", {id: "report"})]);
}
function renderServer() {
  const fixed = Object.entries(S.fixed).filter(([, v]) => v).map(([k, v]) => el("li", {text: k + ": " + v}));
  const hist = S.history.slice().reverse().map(h => el("li", {text: new Date(h.at * 1000).toLocaleString("de-DE") + " · " + h.by + " · " + (h.keys.join(", ") || "keine Änderung")}));
  return [
    section("Nur auf dem Server", "Diese Werte stehen in kalender.json und werden hier nicht geändert. Kennwörter und Schlüssel erscheinen nie auf dieser Seite.", [el("ul", {}, fixed)]),
    section("Letzte Änderungen", null, [hist.length ? el("ul", {}, hist) : el("p", {class: "hint", text: "Noch nichts hier gespeichert."})])];
}

// J130 (2), (3): Regeln für den Versand über den Versanddienst.
const ZEICHENARTEN = [["ziffern", "Ziffern (2–9)"], ["klein", "Kleinbuchstaben"], ["gross", "Großbuchstaben"], ["sonder", "Sonderzeichen (# + = ? ! % & *)"]];
function renderVersand() {
  const s = S_();
  const r = Object.assign({downloads: 1, tage: 7, zeichen: ["ziffern", "klein", "gross"], laenge: 12, kopf: []}, s.versand_regeln || {});
  const setze = () => { s.versand_regeln = r; changed(); };
  const zahl = (text, key, low, high) => el("label", {}, [text + " ", el("input", {type: "number", min: low, max: high, value: r[key],
    on: {input: e => { r[key] = Number(e.target.value); setze(); }}})]);
  return section("Versand an Patientinnen (J130)", "Gilt für jedes neue Paket, das aus „Archiv“ versendet wird. Der Code hat die eingestellte Länge (8 bis 32 Zeichen, Vorgabe 12; jede gewählte Zeichenart kommt mindestens einmal vor); leicht verwechselbare Zeichen (0/O/o, 1/l/I/i) kommen nie vor.", [
    el("div", {class: "row"}, [zahl("Downloads je Paket", "downloads", 1, 10), zahl("Abholbar (Tage)", "tage", 1, 90), zahl("Länge des Codes", "laenge", 8, 32), source("versand_regeln")]),
    el("label", {class: "block"}, ["Kopf des Abholscheins (J131, höchstens 4 Zeilen, z. B. Praxisname, Anschrift, Telefon; leer = ohne Kopf)",
      el("textarea", {rows: 4, cols: 60, maxlength: 4 * 121, on: {input: e => { r.kopf = e.target.value.split("\n").map(z => z.slice(0, 120)).slice(0, 4); setze(); }}},
        (r.kopf || []).join("\n"))]),
    el("p", {text: "Zeichenarten im Code:"}),
    el("div", {class: "row"}, ZEICHENARTEN.map(([key, text]) => el("label", {}, [el("input", {type: "checkbox", checked: r.zeichen.includes(key),
      on: {change: e => { r.zeichen = ZEICHENARTEN.map(z => z[0]).filter(k => k === key ? e.target.checked : r.zeichen.includes(k)); setze(); }}}), " " + text])))]);
}
function render() {
  const y = window.scrollY;
  const views = {
    kalender: () => [renderCalendars(), renderRasters(), renderCalendarWork()],
    terminarten: () => [renderVpTypes(), renderKinds(), renderPregnancy()],
    behandler: () => [renderVpDoctors(), renderDoctors()],
    nachrueckliste: () => [renderWaitlist()],
    vorlagen: () => [renderTemplates()],
    versand: () => [renderVersand()],
    system: () => [renderSystem(), renderForward(), ...renderServer()]};
  const report = $("report") ? $("report").textContent : "";
  $("admin").replaceChildren(menu(), ...views[page()](), renderActions());
  $("report").textContent = report;
  window.scrollTo(0, y);
}
window.addEventListener("hashchange", () => { render(); window.scrollTo(0, 0); });

async function discover() {
  note("Kalender werden aus Nextcloud gelesen …");
  try { S.found = (await api("kalender")).calendars; render(); note(S.found.length + " Kalender gefunden. Raster der nächsten acht Wochen gezählt.", "ok"); }
  catch (e) { note(e.message, "error"); }
}
async function run(action) {
  note(action === "pruefen" ? "Einstellungen werden gegen Nextcloud geprüft …" : "Einstellungen werden geprüft und gespeichert …");
  $("report").textContent = "";
  try {
    const r = await api(action, {settings: S.settings, rev: S.rev});
    $("report").textContent = (r.report || []).join("\n");
    if (action === "speichern") { S.rev = r.rev; S.dirty = false; await load(true); note("Gespeichert. John arbeitet ab sofort mit diesen Einstellungen.", "ok"); }
    else note("Prüfung bestanden. Noch nicht gespeichert.", "ok");
  } catch (e) { note(e.message, "error"); }
}
async function load(keep) {
  const r = await api("stand");
  Object.assign(S, {settings: r.settings, rev: r.rev, sources: r.sources, fixed: r.fixed, history: r.history, texts: r.texts});
  render();
  if (!keep) note("Geladen. Zum Abgleich mit Nextcloud „Kalender aus Nextcloud lesen“.");
  if (!keep) api("visitplan").then(v => { S.vp = v; render(); }).catch(e => { S.vp = {error: e.message}; render(); });
}
window.addEventListener("beforeunload", e => { if (S.dirty) { e.preventDefault(); e.returnValue = ""; } });
load().catch(e => note(e.message, "error"));
