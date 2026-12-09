// SPDX-License-Identifier: AGPL-3.0-only
//
// Zeitleiste mit Schieberegler für die Archiv-Seite von johm (J138, Nachtrag 2026-12-08 20:11 und 20:12).
//
// Herkunft: übertragen und angepasst aus Nextcloud Memories, Datei src/components/ScrollerManager.vue
// (https://github.com/pulsejet/memories, Stand 6d8da89 vom 2026-12-08), Copyright Varun Patil
// <radialapps@gmail.com> und Mitwirkende, lizenziert unter der GNU Affero General Public License Version 3.
// Memories ist in Vue/TypeScript geschrieben; hier ist die Komponente in schlichtes JavaScript ohne Vue
// übertragen. Rechenweg und Namen folgen dem Original (recreate, adjustNow, computeVisibleTicks, setTicksTop,
// getCoords, moveto, moveHoverCursor, updateFromRecyclerScroll); entfallen sind der Recycler, Linsen, native
// Vibration und die Sonderfälle von Memories. Angepasst: ein Strich je Monat statt je Tag, Daten aus den
// Elementen der Seite, Tastatur (Pfeile, Bild auf/ab, Pos1, Ende), Griff auch mit der Maus sichtbar.
//
// Diese Datei steht, wie das Original, nur unter der GNU AGPL Version 3 (ohne „oder später“); das übrige
// Repository ist AGPL-3.0-or-later. Den Lizenztext enthält LICENSE im Wurzelverzeichnis des Repositorys.
"use strict";

window.Zeitleiste = (() => {
  const MONATE_KURZ = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sep.", "Okt.", "Nov.", "Dez."];
  const MOBILE_CURSOR_HH = 22;       // halbe Höhe des runden Griffs (CSS), wie Memories
  const UNTEN = 24;                  // johm: Platz unten für den Knopf „Abstand“
  const ALLE = new Set();            // alle Leisten der Seite, für das Umschalten
  let modus = "anzahl";              // johm (J138 Nachtrag 20:25): "anzahl" wie Memories oder "zeit"

  function roundHalf(num) { return Math.round(num * 2) / 2; }

  // Memories: services/utils/algo.ts binarySearch – Index des ersten Elements >= elem (aufsteigend)
  function binarySearch(arr, elem, key) {
    if (arr.length === 0) return 0;
    let min = 0, max = arr.length - 1;
    while (min <= max) {
      const i = ((min + max) / 2) | 0;
      const e = arr[i][key];
      if (e < elem) min = i + 1;
      else if (e > elem) max = i - 1;
      else return i;
    }
    return min;
  }

  function grob() { return window.matchMedia && window.matchMedia("(pointer: coarse)").matches; }

  function el(tag, cls) { const e = document.createElement(tag); if (cls) e.className = cls; return e; }

  class Leiste {
    constructor(nav) {
      this.nav = nav;
      this.quelle = null;          // Element, das scrollt, oder null für das Fenster
      this.posten = [];            // [{el, iso}] in der Reihenfolge der Anzeige (neueste zuerst)
      this.ticks = [];
      this.cursorY = 0;
      this.hoverY = -5;
      this.interacting = false;
      this.topPadding = 0;
      this.rahmen = null;
      this.takt = 0;
      this.ruhe = 0;
      nav.classList.add("zeitleiste");
      nav.tabIndex = 0;
      nav.setAttribute("role", "slider");
      nav.setAttribute("aria-orientation", "vertical");
      nav.setAttribute("aria-valuemin", "0");
      nav.setAttribute("aria-valuemax", "100");
      this.st = el("span", "cursor st");
      this.hv = el("span", "cursor hv");
      this.hvText = el("span", "text");
      const icon = el("span", "icon");
      icon.setAttribute("aria-hidden", "true");
      icon.textContent = "▴▾";
      this.hv.append(this.hvText, icon);
      this.tickBox = el("div", "ticks-container");
      this.tickBox.setAttribute("aria-hidden", "true");
      this.knopf = el("button", "zl-modus");
      this.knopf.type = "button";
      this.knopf.addEventListener("mousedown", (e) => e.stopPropagation());
      this.knopf.addEventListener("touchstart", (e) => e.stopPropagation(), { passive: true });
      this.knopf.addEventListener("keydown", (e) => e.stopPropagation());
      this.knopf.addEventListener("click", (e) => { e.stopPropagation(); umschalten(); });
      this.knopfText();
      nav.replaceChildren(this.st, this.hv, this.tickBox, this.knopf);
      ALLE.add(this);

      nav.addEventListener("mousemove", (e) => { if (e.buttons) this.mousedown(e); this.moveHoverCursor(this.yIn(e.clientY)); }, { passive: true });
      nav.addEventListener("mouseleave", () => { this.interactend(); this.moveHoverCursor(this.cursorY); }, { passive: true });
      nav.addEventListener("mousedown", (e) => this.mousedown(e));
      window.addEventListener("mouseup", () => { if (this.interacting) this.interactend(); }, { passive: true });
      nav.addEventListener("touchstart", () => { this.rahmen = nav.getBoundingClientRect(); this.interacting = true; this.zeigen(); }, { passive: true });
      nav.addEventListener("touchmove", (e) => this.touchmove(e), { passive: false });
      for (const t of ["touchend", "touchcancel"]) nav.addEventListener(t, () => this.interactend(), { passive: true });
      nav.addEventListener("keydown", (e) => this.taste(e));
      this.beiScroll = () => this.recyclerScrolled();
      window.addEventListener("resize", () => this.reflow(), { passive: true });
    }

    // ---------------------------------------------------------------- Daten und Lage
    setzen(quelle, posten, wort) {
      if (this.st.parentNode !== this.nav) this.nav.replaceChildren(this.st, this.hv, this.tickBox, this.knopf);   // geleert von außen
      if (this.quelle !== quelle) {
        (this.quelle || window).removeEventListener("scroll", this.beiScroll);
        (quelle || window).addEventListener("scroll", this.beiScroll, { passive: true });
        if (quelle && this.quelle !== quelle) this.nav.style.height = "";
        this.quelle = quelle;
      }
      this.posten = posten;
      this.wort = wort || "Einträge";
      this.nav.setAttribute("aria-label", "Zeitleiste der " + this.wort + " – ziehen oder Pfeiltasten");
      this.reflow();
    }

    hoehe() { return this.nav.clientHeight - UNTEN; }

    knopfText() {
      const zeit = modus === "zeit";
      this.knopf.textContent = zeit ? "◷" : "≡";
      this.knopf.title = zeit ? "Abstand nach Zeit – jüngere Jahre breiter. Klick: nach Anzahl der Einträge"
        : "Abstand nach Anzahl der Einträge. Klick: nach Zeit, jüngere Jahre breiter";
      this.knopf.setAttribute("aria-label", this.knopf.title);
      this.knopf.setAttribute("aria-pressed", String(zeit));
    }
    scrollTop() { return this.quelle ? this.quelle.scrollTop : window.scrollY; }
    scrollMax() { return this.quelle ? this.quelle.scrollHeight : document.documentElement.scrollHeight; }
    scrollTo(y) {
      if (this.quelle) this.quelle.scrollTop = y;
      else window.scrollTo(0, y);
    }
    lage(e) {
      // y der Oberkante im Scrollbereich (Memories: Summe der Zeilenhöhen)
      if (this.quelle) return e.getBoundingClientRect().top - this.quelle.getBoundingClientRect().top + this.quelle.scrollTop;
      return e.getBoundingClientRect().top + window.scrollY - 12;
    }

    reflow() {
      if (this.takt) return;
      this.takt = requestAnimationFrame(() => { this.takt = 0; this.reflowNow(); });
    }

    reflowNow() {
      if (!this.nav.isConnected || this.nav.hidden) return;
      this.passen();
      this.topPadding = this.hv.offsetHeight || 0;
      this.recreate();
      this.adjustNow();
      this.updateFromRecyclerScroll();
    }

    recreate() {
      // Memories: ein Tick je Tag, sichtbar beim Wechsel von Monat oder Jahr, die Jahreszahl an der unteren Grenze
      // des vorigen Jahres (absteigend sortiert). Hier: ein Tick je Monat, und die Jahreszahl steht am Anfang ihres
      // Jahres (johm: in der Praxis las sich die Memories-Lage als „2026“ doppelt und jedes Jahr eine Stufe zu tief).
      this.ticks = [];
      let prevYear = Number.MAX_SAFE_INTEGER, prevMonth = Number.MAX_SAFE_INTEGER;
      let count = 0;
      for (const p of this.posten) {
        const m = /^(\d{4})-(\d{2})/.exec(p.iso || "");
        if (!m) { count++; continue; }
        const dtYear = +m[1], dtMonth = +m[2] - 1;
        if (dtMonth !== prevMonth || dtYear !== prevYear) {
          const tick = { el: p.el, iso: p.iso, isMonth: true, text: undefined, y: 0, count, topF: 0, top: 0, s: false };
          if (dtYear !== prevYear) tick.text = String(dtYear);
          this.ticks.push(tick);
        }
        prevYear = dtYear; prevMonth = dtMonth;
        count++;
      }
      this.gesamt = count;
    }

    adjustNow() {
      for (const t of this.ticks) t.y = this.lage(t.el);
      this.setTicksTop(this.gesamt || 1);
      this.computeVisibleTicks();
      this.updateVisibleTicks();
    }

    setTicksTop(total) {
      const displayPadding = grob() ? -MOBILE_CURSOR_HH : 0;
      const height = this.hoehe() - this.topPadding;
      // johm (J138 Nachtrag 20:25): wahlweise nach Zeit, logarithmisch – die jüngsten Jahre breit, frühe eng
      const tag = (iso) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +(iso.slice(8, 10) || 1)) / 864e5;
      const neu = this.ticks.length ? tag(this.ticks[0].iso) : 0;
      const alt = this.ticks.length ? neu - tag(this.ticks[this.ticks.length - 1].iso) : 0;
      const anteil = (tick) => modus === "zeit"
        ? (alt > 0 ? Math.log1p(Math.max(0, neu - tag(tick.iso)) / 365) / Math.log1p(alt / 365) * (this.ticks.length > 1 ? 1 - 1 / (this.ticks.length + 1) : 0) : 0)
        : tick.count / total;
      for (const tick of this.ticks) {
        tick.topF = this.topPadding + height * anteil(tick);
        tick.top = roundHalf(tick.topF) + displayPadding;
      }
    }

    computeVisibleTicks() {
      const fontSizePx = parseFloat(getComputedStyle(this.tickBox).fontSize) || 12;
      const minGap = fontSizePx + (grob() ? 5 : 2);
      const height = this.hoehe();
      let prevShow = -9999;
      for (const [idx, tick] of this.ticks.entries()) {
        tick.s = false;
        if (!tick.isMonth) continue;
        if (tick.top < this.topPadding + minGap - (idx === 0 ? minGap : 0) || tick.top > height - minGap) continue;
        if (tick.top - prevShow < minGap) continue;
        if (tick.text) { prevShow = tick.top; tick.s = true; continue; }
        let i = idx + 1;
        while (i < this.ticks.length && !this.ticks[i].text) i++;
        if (i < this.ticks.length) {
          const next = this.ticks[i];
          if (tick.top + minGap > next.top && next.top < height - minGap) continue;
        }
        tick.s = true;
        prevShow = tick.top;
      }
    }

    updateVisibleTicks() {
      const teile = [];
      for (const tick of this.ticks) {
        if (!tick.s) continue;
        const t = el("div", "tick");
        t.style.transform = "translateY(calc(" + tick.top + "px - 50%))";
        const text = tick.text;
        if (text) { const s = el("span"); s.textContent = text; t.append(s); }
        teile.push(t);
      }
      this.tickBox.replaceChildren(...teile);
    }

    // ---------------------------------------------------------------- Lage des Zeigers
    getCoords(y, field) {
      const ticks = this.ticks;
      if (!ticks.length) return { top1: this.topPadding, top2: this.hoehe(), y1: 0, y2: this.scrollMax() };
      const idx = binarySearch(ticks, y, field);
      if (idx <= 0) return { top1: this.topPadding, top2: ticks[0].topF, y1: 0, y2: ticks[0].y };
      if (idx >= ticks.length) {
        const t = ticks[ticks.length - 1];
        return { top1: t.topF, top2: this.hoehe(), y1: t.y, y2: this.scrollMax() };
      }
      return { top1: ticks[idx - 1].topF, top2: ticks[idx].topF, y1: ticks[idx - 1].y, y2: ticks[idx].y };
    }

    passen() {
      // johm (J138 Nachtrag 20:32): am Fensterrand nie aus dem Bild – so hoch wie unter dem oberen Rand sichtbar
      if (this.quelle || !this.nav.isConnected || this.nav.hidden) return false;
      const oben = Math.max(this.nav.getBoundingClientRect().top, 12);
      const h = Math.max(160, Math.round(window.innerHeight - oben - 12));
      if (Math.abs(h - this.nav.clientHeight) < 2) return false;
      this.nav.style.height = h + "px";
      return true;
    }

    recyclerScrolled() {
      if (this.passen()) { this.adjustNow(); }
      this.zeigen();
      if (this.ruheTakt) return;
      this.ruheTakt = requestAnimationFrame(() => { this.ruheTakt = 0; this.updateFromRecyclerScroll(); });
    }

    updateFromRecyclerScroll() {
      if (this.interacting) return;
      const scroll = this.scrollTop();
      const { top1, top2, y1, y2 } = this.getCoords(scroll, "y");
      const topfrac = y2 === y1 ? 0 : (scroll - y1) / (y2 - y1);
      const rtop = top1 + (top2 - top1) * (topfrac || 0);
      this.cursorY = rtop;
      this.st.style.transform = "translateY(" + rtop + "px)";
      if (!grob() && this.nav.matches(":hover")) this.moveHoverCursor(this.hoverY);
      else this.moveHoverCursor(rtop);
    }

    moveHoverCursor(y) {
      this.hoverY = y;
      const mob = grob();
      const min = this.topPadding + (mob ? 2 : 0), max = this.hoehe() - (mob ? 6 : 0);
      const clamp = Math.max(min, Math.min(max, y));
      this.hv.style.transform = "translateY(calc(" + clamp + "px - 100%))";
      let idx = binarySearch(this.ticks, y, "topF");
      if (idx >= 1 && idx <= this.ticks.length) idx -= 1;
      const tick = this.ticks[Math.max(0, Math.min(idx, this.ticks.length - 1))];
      const text = tick ? MONATE_KURZ[+tick.iso.slice(5, 7) - 1] + " " + tick.iso.slice(0, 4) : "";
      this.hvText.textContent = text;
      this.nav.setAttribute("aria-valuetext", text);
      this.nav.setAttribute("aria-valuenow", String(Math.round(100 * Math.max(0, clamp - min) / Math.max(1, max - min))));
    }

    yIn(clientY) { return clientY - this.nav.getBoundingClientRect().top; }

    moveto(y) {
      this.cursorY = y;
      this.st.style.transform = "translateY(" + y + "px)";
      this.moveHoverCursor(y);
      const { top1, top2, y1, y2 } = this.getCoords(y, "topF");
      const yfrac = top2 === top1 ? 0 : (y - top1) / (top2 - top1);
      this.scrollTo(y1 + (y2 - y1) * (yfrac || 0));
      this.zeigen();
    }

    mousedown(e) {
      if (e.button !== undefined && e.button !== 0) return;
      this.interacting = true;
      this.nav.classList.add("interacting");
      this.moveto(this.yIn(e.clientY));
      if (e.cancelable) e.preventDefault();      // keine Textauswahl beim Ziehen
    }

    touchmove(e) {
      if (!this.rahmen) return;
      e.preventDefault();
      let y = e.targetTouches[0].clientY - this.rahmen.top;
      y = Math.max(this.topPadding, y + MOBILE_CURSOR_HH);
      this.moveto(y);
    }

    interactend() {
      this.interacting = false;
      this.nav.classList.remove("interacting");
      this.updateFromRecyclerScroll();
    }

    taste(e) {
      // johm: Tastatur – Pfeile einen Monat, Bild auf/ab ein Jahr, Pos1/Ende an Anfang und Ende
      const t = this.ticks;
      if (!t.length) return;
      let i = Math.max(0, binarySearch(t, this.cursorY + 0.5, "topF") - 1);
      if (e.key === "ArrowDown") i = Math.min(t.length - 1, i + 1);
      else if (e.key === "ArrowUp") i = Math.max(0, i - 1);
      else if (e.key === "PageDown") { const j = t.findIndex((x, k) => k > i && x.iso.slice(0, 4) !== t[i].iso.slice(0, 4)); i = j < 0 ? t.length - 1 : j; }
      else if (e.key === "PageUp") { const y = t[i].iso.slice(0, 4); let j = i; while (j > 0 && t[j - 1].iso.slice(0, 4) === y) j--; i = j === i ? Math.max(0, t.findIndex((x) => x.iso.slice(0, 4) === t[Math.max(0, i - 1)].iso.slice(0, 4))) : j; }
      else if (e.key === "Home") i = 0;
      else if (e.key === "End") i = t.length - 1;
      else return;
      e.preventDefault();
      this.scrollTo(t[i].y);
      this.cursorY = t[i].topF;
      this.st.style.transform = "translateY(" + t[i].topF + "px)";
      this.moveHoverCursor(t[i].topF);
      this.zeigen();
    }

    zeigen() {
      // Memories: sichtbar beim Überfahren und beim Scrollen (1,5 s); johm: sonst schwach sichtbar
      this.nav.classList.add("scrolling");
      clearTimeout(this.ruhe);
      this.ruhe = setTimeout(() => this.nav.classList.remove("scrolling"), 1500);
    }
  }

  function umschalten() {
    modus = modus === "zeit" ? "anzahl" : "zeit";
    for (const l of ALLE) { if (!l.nav.isConnected) { ALLE.delete(l); continue; } l.knopfText(); l.reflowNow(); }
  }

  function setzen(nav, quelle, posten, wort) {
    if (!nav) return null;
    if (!nav.zeitleiste) nav.zeitleiste = new Leiste(nav);
    nav.zeitleiste.setzen(quelle, posten, wort);
    return nav.zeitleiste;
  }

  return { setzen, umschalten, binarySearch, roundHalf, modus: () => modus };
})();
