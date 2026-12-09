// SPDX-License-Identifier: AGPL-3.0-or-later
// J20, J140 (12): Wochenansicht freier Plätze – gemeinsam für johm Mail (app.js) und die Archiv-Seite (archiv.js).
// Wochentage in festen Spalten, vormittags über nachmittags, eine Woche offen, die übrigen eingeklappt mit Anzahl;
// Filter für Ärztin oder Arzt und Tageszeit wirken auf das Geladene, ohne neue Suche. Die Knöpfe der Plätze baut die
// Seite selbst (chip), weil Auswahl und Buchen dort verschieden sind.
"use strict";

const Wochen = {
  // optionen: Plätze mit id, start, date, day, time, weekday, pm, kw, week, doctor; chip(option, text) → Knopf;
  // wunschTage: Wochentage (1–7), die hervorgehoben werden. Liefert { leiste, wochen } zum Einhängen.
  bauen(optionen, chip, wunschTage) {
    const doctors = [...new Set(optionen.map((o) => o.doctor).filter(Boolean))];
    const short = (doctor) => doctor.trim().split(/\s+/).pop().slice(0, 2);
    const state = { doctor: "", part: "" };
    const bar = document.createElement("div"); bar.className = "filters";
    const weeksBox = document.createElement("div");
    const apply = () => {
      for (const week of weeksBox.children) {
        let weekCount = 0;
        for (const day of week.querySelectorAll(".day")) {
          let dayCount = 0;
          for (const band of day.querySelectorAll(".band")) {
            let bandCount = 0;
            for (const b of band.querySelectorAll("button")) {
              const off = (state.doctor && b.dataset.doctor !== state.doctor) || (state.part !== "" && b.dataset.pm !== state.part);
              b.hidden = off; if (!off) bandCount++;
            }
            band.hidden = !bandCount; dayCount += bandCount;
          }
          day.querySelector(".count").textContent = dayCount + " frei";
          day.classList.toggle("empty", !dayCount); weekCount += dayCount;
        }
        week.querySelector("summary").textContent = week.dataset.label + " · " + weekCount + " frei";
      }
    };
    const filter = (label, key, value) => {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = label; b.dataset.key = key; b.dataset.value = value;
      b.setAttribute("aria-pressed", String(state[key] === value));
      b.onclick = () => {
        state[key] = value;
        for (const x of bar.querySelectorAll("button")) if (x.dataset.key === key) x.setAttribute("aria-pressed", String(x.dataset.value === value));
        apply();
      };
      return b;
    };
    if (doctors.length > 1) { bar.append(filter("Alle Ärzte", "doctor", "")); doctors.forEach((d) => bar.append(filter(d, "doctor", d))); }
    bar.append(filter("Ganzer Tag", "part", ""), filter("Vormittag", "part", "0"), filter("Nachmittag", "part", "1"));
    // Eine Woche je Block, Wochentage in festen Spalten, vormittags über nachmittags.
    const weeks = new Map();
    for (const option of [...optionen].sort((x, y) => x.start - y.start)) {
      if (!weeks.has(option.week)) weeks.set(option.week, new Map());
      const days = weeks.get(option.week);
      if (!days.has(option.date)) days.set(option.date, []);
      days.get(option.date).push(option);
    }
    const columns = Math.max(5, ...optionen.map((o) => o.weekday));
    let opened = false;
    for (const days of weeks.values()) {
      const all = [...days.values()];
      const box = document.createElement("details");
      box.open = !opened; opened = true;
      box.dataset.label = "KW " + all[0][0].kw + " · " + all[0][0].day + (all.length > 1 ? " bis " + all[all.length - 1][0].day : "");
      const summary = document.createElement("summary");
      const grid = document.createElement("div"); grid.className = "week";
      grid.style.gridTemplateColumns = "repeat(" + columns + ",minmax(0,1fr))";
      for (const list of all) {
        const day = document.createElement("div");
        day.className = "day" + ((wunschTage || []).includes(list[0].weekday) ? " wished" : "");
        day.style.gridColumn = String(list[0].weekday);
        const head = document.createElement("div"); head.className = "dayhead";
        const title = document.createElement("span"); title.textContent = list[0].day;
        const count = document.createElement("span"); count.className = "count";
        head.append(title, count); day.append(head);
        for (const pm of [false, true]) {
          const band = document.createElement("div"); band.className = "slots band";
          for (const option of list.filter((o) => o.pm === pm)) {
            const b = chip(option, option.time + (doctors.length > 1 ? " " + short(option.doctor) : ""));
            b.dataset.doctor = option.doctor || ""; b.dataset.pm = pm ? "1" : "0";
            band.append(b);
          }
          day.append(band);
        }
        grid.append(day);
      }
      box.append(summary, grid); weeksBox.append(box);
    }
    apply();
    return { leiste: bar, wochen: weeksBox };
  },
};
