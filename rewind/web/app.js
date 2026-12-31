"use strict";
// Rewind : aucune requête externe. Aucun montant n'arrive ici (pourcentages, durées et comptes), sauf dans la vue
// Abonnements quand le réglage abonnements.afficher_montants est actif.
const SRC = {
  bankin:  {label: trText("Dépenses"), color: "var(--bankin)"},
  uber:    {label: "Uber", color: "var(--uber)"},
  netflix: {label: "Netflix", color: "var(--netflix)"},
  prime:   {label: "Prime Video", color: "var(--prime)"},
  amazon:  {label: "Amazon", color: "var(--amazon)"},
  youtube: {label: "YouTube", color: "var(--youtube)"},
  tiktok:  {label: "TikTok", color: "var(--tiktok)"},
  spotify: {label: "Spotify", color: "var(--spotify)"},
};
const HEX = {bankin: "#0f766e", uber: "#374151", netflix: "#c8102e", prime: "#0e7fb8", amazon: "#9a6a12", youtube: "#e26a00", tiktok: "#c2185b", spotify: "#1a9a4a"};
const MOIS = LANGUAGE === "en" ? ["January","February","March","April","May","June","July","August","September","October","November","December"] : ["janvier","février","mars","avril","mai","juin","juillet","août","septembre","octobre","novembre","décembre"];
const ABR = LANGUAGE === "en" ? ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"] : ["janv.","févr.","mars","avr.","mai","juin","juil.","août","sept.","oct.","nov.","déc."];
const JOURS = LANGUAGE === "en" ? ["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"] : ["dimanche","lundi","mardi","mercredi","jeudi","vendredi","samedi"];
const S = {open: {}, meta: null, frise: null, home: null, day: null, year: null, on: new Set(Object.keys(SRC)), back: "#/"};
const $ = (id) => document.getElementById(id);
const pct = (x) => (x == null ? "–" : Math.round(x * 100) + " %");
const pct1 = (x) => (x == null ? "–" : (x * 100 < 10 ? (x * 100).toLocaleString(LOCALE, {minimumFractionDigits: 1, maximumFractionDigits: 1}) : Math.round(x * 100)) + " %");
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const nf = (n) => n.toLocaleString(LOCALE);

function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v;
    else if (k === "style") e.setAttribute("style", v);
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k.nodeType ? k : document.createTextNode(k));
  return e;
}
const NS = "http://www.w3.org/2000/svg";
const sv = (t, a, txt) => { const e = document.createElementNS(NS, t); for (const k in a) if (a[k] != null) e.setAttribute(k, a[k]); if (txt != null) e.textContent = txt; return e; };
// « Vue de » : Moi (défaut), une autre personne, ou tout le foyer. Toutes les lectures de l'API portent la vue choisie.
const VUE = () => localStorage.getItem("rewind.vue") || "moi";
const withVue = (p) => VUE() === "moi" ? p : p + (p.includes("?") ? "&" : "?") + "vue=" + encodeURIComponent(VUE());
const api = (p) => fetch(withVue(p) + (withVue(p).includes("?") ? "&" : "?") + "lang=" + LANGUAGE).then((r) => { if (!r.ok) throw new Error(trText("réponse ") + r.status); return r.json(); });
const fmtDate = (d, y = true) => { const [yy, m, j] = d.split("-").map(Number); return `${j === 1 && LANGUAGE === "fr" ? "1er" : j} ${MOIS[m - 1]}${y ? " " + yy : ""}`; };
const weekday = (d) => JOURS[new Date(d + "T12:00:00").getDay()];
const notice = (t) => { $("notice").textContent = t || ""; };
const dot = (s) => h("span", {class: "dot", style: `--c:${SRC[s].color}`, title: SRC[s].label});
const dayHref = (d) => "#/jour/" + d;

function covered(date, only) {
  for (const [k, s] of Object.entries(S.meta.sources)) { if (only && !only.has(k)) continue; for (const c of s.coverage) if (c.start <= date && date <= c.end) return true; }
  return false;
}
const dim = (y, m) => new Date(y, m, 0).getDate();
const iso = (y, m, d) => `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;

// ------------------------------------------------------------------ carte d'insight
const fmtMin = (m) => (m < 60 ? `${m} min` : `${nf(Math.floor(m / 60))} h${m % 60 ? " " + String(m % 60).padStart(2, "0") : ""}`);

// Répartition du temps : barre empilée, du plus chronophage au moins chronophage.
// Les sources qui ne mesurent pas le temps (dépenses, Eats, YouTube, Netflix sans durée) n'y figurent pas.
function timeBar(parts, big = false) {
  const t = parts.filter((p) => p.minutes);
  if (!t.length) return null;
  const tot = t.reduce((a, p) => a + p.minutes, 0);
  const tip = t.map((p) => `${SRC[p.source].label} ${p.estimated ? "~" : ""}${fmtMin(p.minutes)}`).join(" · ");
  return h("span", {class: "tbar" + (big ? " big" : ""), title: tip, "aria-label": trText("Temps passé : ") + tip},
    h("span", {class: "tbar-track"}, t.map((p) => h("i", {style: `--c:${SRC[p.source].color};flex:${p.minutes}`}))),
    h("span", {class: "tbar-t"}, (t.some((p) => p.estimated) ? "~" : "") + fmtMin(tot)));
}

function insightCard(c) {
  return h("a", {class: "ic", href: dayHref(c.date)},
    h("div", {class: "k"}, h("span", null, c.kicker), timeBar(c.parts)),
    c.figure ? h("div", {class: "fig"}, c.figure, h("small", null, c.figure_label || "")) : null,
    h("div", {class: "ti"}, c.title),
    c.text ? h("div", {class: "tx"}, c.text) : null,
    c.figure || c.text ? h("div", {class: "when"}, cap(c.when)) : null,
    h("ul", null, c.parts.map((p) => h("li", null, srcIcon(p.source, 16), h("span", null, p.text)))),
    h("div", {class: "go"}, trText("Ouvrir la journée →")));
}

// ------------------------------------------------------------------ accueil : à découvrir
function viewHome() {
  const t = S.home.totals, v = [];
  v.push(h("h1", null, trText("{0} journées en mémoire", nf(t.days))));
  v.push(h("p", {class: "lead"}, trText("Du {0} au {1}. {2} d'entre elles sont racontées par au moins trois sources à la fois : ce sont les plus intéressantes à rouvrir. Voici par où commencer.", fmtDate(t.first), fmtDate(t.last), nf(t.rich_days))));
  v.push(h("div", {class: "panel"}, h("h3", null, trText("Ce que tes exports couvrent — clique une année pour la parcourir")), h("div", {class: "covchart"}, coverageChart())));
  for (const sec of S.home.sections) {
    v.push(h("section", {class: "sec"}, h("h2", null, sec.title), h("p", {class: "blurb"}, sec.blurb), h("div", {class: "cards"}, sec.cards.map(insightCard))));
  }
  return v;
}

function coverageChart() {
  const keys = Object.keys(SRC), days = Object.keys(S.frise);
  const y0 = Number(days[0].slice(0, 4)), y1 = Number(days[days.length - 1].slice(0, 4)), ny = y1 - y0 + 1;
  const L = 78, T = 20, RH = 22, W = 1000, H = T + keys.length * RH + 6, mw = (W - L) / (ny * 12);
  const svg = sv("svg", {viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": trText("Couverture de chaque source, mois par mois")});
  const act = {};
  for (const d of days) for (const k in S.frise[d]) { const id = k + d.slice(0, 7); act[id] = (act[id] || 0) + 1; }
  keys.forEach((k, r) => {
    const y = T + r * RH;
    svg.append(sv("text", {x: L - 8, y: y + 14, "text-anchor": "end"}, SRC[k].label));
    for (const c of S.meta.sources[k].coverage) {
      const a = (Number(c.start.slice(0, 4)) - y0) * 12 + Number(c.start.slice(5, 7)) - 1, b = (Number(c.end.slice(0, 4)) - y0) * 12 + Number(c.end.slice(5, 7));
      svg.append(sv("rect", {x: L + a * mw, y: y + 3, width: Math.max(1, (b - a) * mw), height: RH - 8, fill: HEX[k], opacity: 0.1, rx: 3}));
    }
    for (let i = 0; i < ny * 12; i++) {
      const yy = y0 + Math.floor(i / 12), mm = (i % 12) + 1, n = act[k + `${yy}-${String(mm).padStart(2, "0")}`];
      if (n) svg.append(sv("rect", {x: L + i * mw, y: y + 3, width: mw + 0.3, height: RH - 8, fill: HEX[k], opacity: 0.25 + 0.75 * Math.min(1, n / dim(yy, mm))}));
    }
  });
  for (let i = 0; i < ny; i++) {
    const g = sv("g", {class: "yr", role: "link", tabindex: 0, "aria-label": trText("Parcourir {0}", y0 + i)});
    g.append(sv("rect", {x: L + i * 12 * mw, y: 0, width: 12 * mw, height: H, fill: "transparent"}), sv("text", {x: L + (i * 12 + 6) * mw, y: 12, "text-anchor": "middle"}, String(y0 + i)),
      sv("line", {x1: L + i * 12 * mw, x2: L + i * 12 * mw, y1: 16, y2: H, stroke: "#e3e0d8"}));
    const open = () => { location.hash = "#/parcourir/" + (y0 + i); };
    g.addEventListener("click", open); g.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
    svg.append(g);
  }
  return svg;
}

// ------------------------------------------------------------------ parcourir une année
// Vue sans rien à montrer (premier lancement, ou aucun export du bon type) : une phrase et le chemin vers l'ajout.
const emptyView = (title, text) => [h("h1", null, title), h("p", {class: "lead"}, text),
  h("p", null, h("a", {class: "btn-a", href: "#/ajouter"}, trText("Ajouter un export →")))];
// Tant qu'aucun export n'est importé, la barre secondaire ne garde que ce qui sert (le reste n'aurait rien à montrer).
const markEmpty = () => document.body.classList.toggle("vide", !(S.home && S.home.totals.days));

function yearStats() {
  const ys = {};
  for (const [d, c] of Object.entries(S.frise)) { const y = d.slice(0, 4); ys[y] = ys[y] || {n: 0, rich: 0}; ys[y].n++; if (Object.keys(c).length >= 3) ys[y].rich++; }
  return ys;
}

async function viewBrowse(year) {
  const ys = yearStats(), years = Object.keys(ys).sort().reverse();
  if (!years.length) return emptyView(trText("Rien à parcourir pour l'instant"), trText("Le calendrier se remplit dès le premier export ajouté : chaque journée y montre ce que tu as écouté, regardé ou fait ce jour-là."));
  if (!ys[year]) year = years.find((y) => ys[y].rich) || years[0];
  S.year = year; S.mode = S.mode || "cal";
  const [top, recap] = await Promise.all([api("/api/top?year=" + year), api("/api/recap?year=" + year), T10() ? top10Data() : null]);
  const host = h("div"), peek = h("div", {class: "peek", "aria-live": "polite"}, trText("Survole ou clique un jour pour voir ce qu'il contient."));
  const filters = h("div", {class: "filters", role: "group", "aria-label": trText("Filtrer par source")});
  const legend = h("div", {class: "legend"});
  const modes = h("div", {class: "seg", role: "group", "aria-label": trText("Affichage")});
  const renders = h("div", {class: "seg small", role: "group", "aria-label": trText("Rendu")});
  S.render = S.render || "inhab";
  const draw = () => {
    hidePop();
    filters.replaceChildren(...filterChips(null, draw));
    modes.replaceChildren(...[["cal", trText("Calendrier")], ["frise", trText("Frise")]].map(([k, l]) => h("button", {class: S.mode === k ? "on" : "", "aria-pressed": String(S.mode === k), onclick: () => { S.mode = k; draw(); }}, l)));
    renders.replaceChildren(h("span", {class: "seg-l"}, trText("Rendu")), ...RENDERS.map(([k, l, t]) => h("button", {class: S.render === k ? "on" : "", title: t, "aria-pressed": String(S.render === k), onclick: () => { S.render = k; draw(); }}, l)));
    host.replaceChildren(S.mode === "cal" ? calendarYear(Number(year), recap) : h("div", {class: "frise"}, friseTable(Number(year), recap)));
    legend.replaceChildren(h("span", null, RENDERS.find((x) => x[0] === S.render)[2]), h("span", null, h("i", {class: "sw nocov"}), trText("non couvert")));
    peek.hidden = true;
  };
  draw();
  return [
    h("h1", null, trText("Parcourir {0}", year)),
    h("p", {class: "lead"}, trText("{0} journées avec des données, dont {1} racontées par au moins trois sources.", nf(ys[year].n), nf(ys[year].rich))),
    h("div", {class: "years"}, years.map((y) => h("button", {class: y === year ? "on" : "", onclick: () => { location.hash = "#/parcourir/" + y; }}, y, h("small", null, ys[y].rich ? trText("{0} riches", ys[y].rich) : trText("{0} j.", ys[y].n))))),
    h("div", {class: "panel"},
      h("div", {class: "row-head"}, h("div", {class: "seg-row"}, modes, renders), filters), h("div", {class: "row-head"}, legend),
      host, peek),
    h("section", {class: "sec"}, h("h2", null, trText("Les journées les plus riches de {0}", year)), h("p", {class: "blurb"}, trText("Classées par nombre de sources, puis par intensité.")), h("div", {class: "cards"}, top.cards.map(insightCard))),
  ];
}

const RENDERS = [
  ["inhab", trText("Inhabituel"), trText("Seuls les jours qui sortent de tes habitudes ressortent ; le petit trait dit quelle source en est la cause.")],
  ["relief", trText("Relief"), trText("Gris seulement : plus c'est foncé, plus la journée est riche et inhabituelle. Les couleurs n'apparaissent qu'au survol.")],
  ["doux", trText("Points atténués"), trText("Un point par source, classés par nombre d'éléments ; les sources routinières sont grisées.")],
  ["points", trText("Points"), trText("Un point par source, classés du plus d'éléments au moins d'éléments.")],
];

// ------------------------------------------------------------------ calendrier : points ordonnés + récap au survol
const ICON = {
  bankin: () => [sv("rect", {x: 3, y: 6, width: 18, height: 12, rx: 2.5, fill: "none", stroke: "#fff", "stroke-width": 2}), sv("line", {x1: 3, x2: 21, y1: 10.5, y2: 10.5, stroke: "#fff", "stroke-width": 2})],
  uber: () => [sv("rect", {x: 6, y: 6, width: 12, height: 12, rx: 2, fill: "#fff"})],
  netflix: () => [sv("path", {d: "M7 4h3l4 9V4h3v16h-3l-4-9v9H7z", fill: "#fff"})],
  prime: () => [sv("path", {d: "M9.5 6.5l7 4-7 4z", fill: "#fff"}), sv("path", {d: "M5 16.5q7 4 14 0", fill: "none", stroke: "#fff", "stroke-width": 2, "stroke-linecap": "round"})],
  amazon: () => [sv("path", {d: "M12 4l7 3.5v9L12 20l-7-3.5v-9z", fill: "none", stroke: "#fff", "stroke-width": 2, "stroke-linejoin": "round"}), sv("path", {d: "M5 7.5l7 3.5 7-3.5M12 11v9", fill: "none", stroke: "#fff", "stroke-width": 2, "stroke-linejoin": "round"})],
  youtube: () => [sv("path", {d: "M9 7l8 5-8 5z", fill: "#fff"})],
  tiktok: () => [sv("path", {d: "M13 4h3c.3 2 1.6 3.3 3.5 3.5v3c-1.3 0-2.5-.4-3.5-1v5.5a5 5 0 1 1-5-5v3a2 2 0 1 0 2 2z", fill: "#fff"})],
  spotify: () => [6, 10, 14].map((y, i) => sv("path", {d: `M${6 + i} ${y + 0.5}q6-${2.5 - i * 0.5} ${12 - i * 2} 1`, fill: "none", stroke: "#fff", "stroke-width": 2.2 - i * 0.3, "stroke-linecap": "round"})),
};
// Logos officiels (tracés monochromes de Simple Icons 16.41.0, CC0, non modifiés ; couleur de la charte de chaque marque).
// Ils désignent la source d'une donnée, rien d'autre. Retirer une ligne suffit pour revenir au pictogramme maison (ICON).
// Amazon, Prime Video et Bankin' n'ont pas de logo ici : pictogramme maison.
const LOGO = {
  netflix: {c: "#E50914", d: "m5.398 0 8.348 23.602c2.346.059 4.856.398 4.856.398L10.113 0H5.398zm8.489 0v9.172l4.715 13.33V0h-4.715zM5.398 1.5V24c1.873-.225 2.81-.312 4.715-.398V14.83L5.398 1.5z"},
  spotify: {c: "#1ED760", d: "M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"},
  youtube: {c: "#FF0000", d: "M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"},
  tiktok: {c: "#000000", d: "M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z"},
  uber: {c: "#000000", d: "M0 7.97v4.958c0 1.867 1.302 3.101 3 3.101.826 0 1.562-.316 2.094-.87v.736H6.27V7.97H5.082v4.888c0 1.257-.85 2.106-1.947 2.106-1.11 0-1.946-.827-1.946-2.106V7.971H0zm7.44 0v7.925h1.13v-.725c.521.532 1.257.86 2.06.86a3.006 3.006 0 0 0 3.034-3.01 3.01 3.01 0 0 0-3.033-3.024 2.86 2.86 0 0 0-2.049.861V7.971H7.439zm9.869 2.038c-1.687 0-2.965 1.37-2.965 3 0 1.72 1.334 3.01 3.066 3.01 1.053 0 1.913-.463 2.49-1.233l-.826-.611c-.43.577-.996.847-1.664.847-.973 0-1.753-.7-1.912-1.64h4.697v-.373c0-1.72-1.222-3-2.886-3zm6.295.068c-.634 0-1.098.294-1.381.758v-.713h-1.131v5.774h1.142V12.61c0-.894.544-1.47 1.291-1.47H24v-1.065h-.396zm-6.319.928c.85 0 1.564.588 1.756 1.47H15.52c.203-.882.916-1.47 1.765-1.47zm-6.732.012c1.086 0 1.98.883 1.98 2.004a1.993 1.993 0 0 1-1.98 2.001A1.989 1.989 0 0 1 8.56 13.02a1.99 1.99 0 0 1 1.992-2.004z", tile: true},
};
function srcIcon(k, size = 20) {
  const lg = LOGO[k];
  if (lg) {
    const s = sv("svg", {viewBox: "0 0 24 24", width: size, height: size, "aria-hidden": "true", class: "sicon slogo"});
    // Uber : mot-symbole trop fin pour être lu seul à 16 px, posé en blanc sur un carré noir
    if (lg.tile) { const g = sv("g", {transform: "translate(3 3) scale(.75)"}); g.append(sv("path", {d: lg.d, fill: "#fff"})); s.append(sv("rect", {width: 24, height: 24, rx: 5.5, fill: lg.c}), g); }
    else s.append(sv("path", {d: lg.d, fill: lg.c}));
    return s;
  }
  const s = sv("svg", {viewBox: "0 0 24 24", width: size, height: size, "aria-hidden": "true", class: "sicon"});
  s.append(sv("rect", {width: 24, height: 24, rx: k === "spotify" ? 12 : 6, fill: HEX[k]}), ...ICON[k]());
  return s;
}

function calendarYear(y, recap) {
  const wrap = h("div", {class: "cal r-" + S.render});
  for (let m = 1; m <= 12; m++) {
    const grid = h("div", {class: "cal-grid"}, ...(LANGUAGE === "en" ? ["M","T","W","T","F","S","S"] : ["L", "M", "M", "J", "V", "S", "D"]).map((x) => h("div", {class: "cal-wd"}, x)));
    const lead = (new Date(y, m - 1, 1).getDay() + 6) % 7;
    for (let i = 0; i < lead; i++) grid.append(h("div"));
    for (let d = 1; d <= dim(y, m); d++) grid.append(dayCell(iso(y, m, d), recap, "cal-day", String(d)));
    wrap.append(h("div", {class: "cal-month"}, h("div", {class: "cal-title"}, cap(MOIS[m - 1])), t10MonthLine(S.t10 && S.t10.months[iso(y, m, 1).slice(0, 7)]), grid));
  }
  return wrap;
}

// ------------------------------------------------------------------ rendus d'une journée
// Habitudes : pour chaque source, ce qui est « normal » sur les 60 jours couverts précédents.
// surprise ∈ [0,1] : 1 = la source est active alors qu'elle l'est rarement, ou bien plus que d'habitude.
const HAB = {};
const ODD = 0.8;   // seuil « inhabituel » : environ une journée sur huit sur un an d'historique
function surprise(k, date, n) {
  const key = k + date; if (key in HAB) return HAB[key];
  if (!n) return (HAB[key] = 0);
  const t = new Date(date + "T12:00:00"); let cov = 0, act = 0; const vals = [];
  for (let i = 1; i <= 60; i++) {
    const d = new Date(t); d.setDate(t.getDate() - i); const ds = d.toISOString().slice(0, 10);
    if (!covered(ds, new Set([k]))) continue;
    cov++; const v = (S.frise[ds] || {})[k]; if (v) { act++; vals.push(v); }
  }
  if (cov < 10) return (HAB[key] = 0.3);                 // pas assez d'historique : neutre
  const rare = 1 - act / cov;                             // active un jour où elle l'est rarement
  const below = vals.filter((v) => v < n).length / Math.max(1, vals.length);
  const big = vals.length >= 5 && below >= 0.9 ? (below - 0.9) * 10 : 0;   // dans les 10 % les plus intenses
  return (HAB[key] = Math.max(rare, big));
}

function dayCell(date, recap, base, label) {
  const c = S.frise[date] || {};
  const act = Object.entries(c).filter(([k]) => S.on.has(k)).sort((a, b) => b[1] - a[1]);
  const nocov = !act.length && !covered(date, S.on);
  const sur = act.map(([k, n]) => [k, surprise(k, date, n)]);
  const odd = sur.filter(([, v]) => v >= ODD).sort((a, b) => b[1] - a[1]);
  const umax = sur.reduce((a, [, v]) => Math.max(a, v), 0);
  const lab = `${cap(weekday(date))} ${fmtDate(date)} : ` + (act.length ? act.map(([k, n]) => `${SRC[k].label} ${n}`).join(", ") : nocov ? trText("non couvert") : trText("rien ce jour-là"));
  const kids = label ? [h("span", {class: "cal-n"}, label)] : [];
  let cls = base + (act.length ? " has" : "") + (nocov ? " nocov" : ""), style = "";
  const r = S.render;
  if (r === "points" || r === "doux") {
    kids.push(h("span", {class: "cal-dots"}, act.map(([k]) => {
      const keep = r === "points" || (sur.find((x) => x[0] === k)[1] >= 0.6);
      return h("i", {style: `--c:${keep ? SRC[k].color : "#cfcabe"}`});
    })));
    if (act.length >= 3) cls += " rich";
  } else if (r === "relief") {
    // niveau de gris : nombre de sources + ce qui sort de l'ordinaire, sans couleur de marque
    const lvl = act.length ? Math.min(5, Math.round(act.length * 0.8 + sur.reduce((a, [, v]) => a + v, 0) * 1.2)) : 0;
    cls += " g" + lvl;
  } else if (r === "inhab") {
    if (act.length) style = `--u:${umax >= ODD ? (0.25 + 0.55 * (umax - ODD) / (1 - ODD)).toFixed(2) : 0}`;
    if (odd.length) kids.push(h("span", {class: "ticks"}, odd.slice(0, 3).map(([k]) => h("i", {style: `--c:${SRC[k].color}`}))));
    if (odd.length) cls += " odd";
  }
  const cell = h("button", {class: cls, style, "aria-label": lab + (odd.length ? trText(" · inhabituel : {0}", odd.map(([k]) => SRC[k].label).join(", ")) : ""), disabled: nocov,
    onclick: () => { hidePop(); location.hash = dayHref(date); }}, ...kids);
  if (act.length) {
    const show = () => showPop(cell, date, (recap[date] || []).filter((p) => S.on.has(p.source)), act, new Set(odd.map(([k]) => k)));
    cell.addEventListener("mouseenter", show); cell.addEventListener("focus", show);
    cell.addEventListener("mouseleave", hidePop); cell.addEventListener("blur", hidePop);
  }
  return cell;
}

let POP = null;
function hidePop() { if (POP) { POP.remove(); POP = null; } }
function showPop(cell, date, parts, act, odd = new Set()) {
  hidePop();
  const byK = Object.fromEntries(parts.map((p) => [p.source, p.text]));
  POP = h("div", {class: "pop", role: "tooltip"},
    h("div", {class: "pop-h"}, `${cap(weekday(date))} ${fmtDate(date)}`),
    h("ul", null, act.map(([k, n]) => h("li", null, srcIcon(k), h("div", null, h("b", null, SRC[k].label, odd.has(k) ? h("em", {class: "unus"}, trText(" · inhabituel")) : null), h("span", null, byK[k] || trText("{0} élément{1}", n, n > 1 ? "s" : "")))))),
    h("div", {class: "pop-f"}, trText("Clique pour ouvrir la journée")));
  document.body.append(POP);
  const r = cell.getBoundingClientRect(), pw = POP.offsetWidth, ph = POP.offsetHeight;
  let x = r.left + r.width / 2 - pw / 2, yy = r.bottom + 8;
  x = Math.max(8, Math.min(x, innerWidth - pw - 8));
  if (yy + ph > innerHeight - 8) yy = r.top - ph - 8;
  POP.style.left = x + scrollX + "px"; POP.style.top = yy + scrollY + "px";
}

function friseTable(y, recap) {
  const tbl = h("table", {class: "r-" + S.render}), head = h("tr", null, h("th"));
  for (let d = 1; d <= 31; d++) head.append(h("th", null, String(d)));
  tbl.append(head);
  for (let m = 1; m <= 12; m++) {
    const tr = h("tr", null, h("th", {class: "m"}, ABR[m - 1]));
    for (let d = 1; d <= 31; d++) {
      if (d > dim(y, m)) { tr.append(h("td")); continue; }
      tr.append(h("td", null, dayCell(iso(y, m, d), recap, "cell")));
    }
    tbl.append(tr);
  }
  return tbl;
}

function filterChips(day, redraw) {
  return Object.entries(SRC).map(([k, v]) => {
    const n = day ? day.timed.concat(day.any_day).filter((e) => e.source === k).length : 0;
    const cb = h("input", {type: "checkbox", ...(S.on.has(k) ? {checked: true} : {}), onchange: (e) => { e.target.checked ? S.on.add(k) : S.on.delete(k); redraw(); }});
    return h("label", {class: "chip" + (S.on.has(k) ? "" : " off"), style: `--c:${v.color}`}, cb, h("i"), v.label, n ? h("em", null, String(n)) : null);
  });
}

// ------------------------------------------------------------------ une journée
async function viewDay(date) {
  S.open = {};
  const d = S.day = await api("/api/day?date=" + date), nb = d.neighbors, y = date.slice(0, 4);
  $("date").value = date;
  const link = (label, to, title) => h("button", {disabled: !to, title: title || "", onclick: () => { location.hash = dayHref(to); }}, label);
  const active = new Set(d.timed.concat(d.any_day).map((e) => e.source));
  const moments = h("div"), filters = h("div", {class: "filters", role: "group", "aria-label": trText("Filtrer par source")}), strip = h("div");
  const draw = () => { filters.replaceChildren(...filterChips(d, draw)); moments.replaceChildren(...momentNodes(d)); strip.replaceChildren(stripChart(d)); };
  draw();
  const v = [
    h("div", {class: "crumbs"}, h("a", {href: "#/parcourir/" + y}, trText("← Toute l'année {0}", y)),
      h("div", {class: "pager"}, link(trText("◀ Journée précédente"), nb.prev, nb.prev ? fmtDate(nb.prev) : trText("Aucune journée avant")), link(trText("Journée suivante ▶"), nb.next, nb.next ? fmtDate(nb.next) : trText("Aucune journée après")))),
    h("h1", null, `${cap(weekday(date))} ${fmtDate(date)}`),
    h("p", {class: "lead", style: "margin-bottom:0"}, active.size ? trText("{0} source{1} racontent cette journée.", active.size, active.size > 1 ? "s" : "") : trText("Aucune donnée pour cette journée.")),
    d.tags.length ? h("div", {class: "tags"}, d.tags.map((t) => h("span", {class: "tag"}, "★ " + t))) : null,
    d.summary.some((p) => p.minutes) ? h("div", {class: "sum-bar"}, h("small", null, trText("Temps passé, du plus au moins chronophage")), timeBar(d.summary, true)) : null,
    d.summary.length ? h("div", {class: "sum"}, d.summary.map((s) => h("div", {style: `--c:${SRC[s.source].color}`}, h("small", null, srcIcon(s.source, 16), SRC[s.source].label), h("b", null, s.text)))) : null,
  ];
  const left = h("div", {class: "panel"}, h("div", {class: "row-head"}, h("h3", {style: "margin:0"}, trText("Le fil de la journée")), filters), strip, moments);
  left.addEventListener("redraw", draw);
  const right = h("div", null, positionPanel(d),
    h("div", {class: "panel"}, h("h3", null, trText("Autour de cette date")), h("div", {class: "more", style: "margin-top:0"},
      link(trText("Même jour le mois précédent"), d.prev_month_date, d.prev_month_date ? "" : trText("Ce jour n'existe pas le mois précédent")),
      link(trText("Il y a un an"), nb.year_ago, nb.year_ago ? "" : trText("Aucune donnée un an plus tôt")))));
  v.push(h("div", {class: "grid"}, left, right));
  if (d.similar.length) v.push(h("section", {class: "sec"}, h("h2", null, trText("D'autres journées du même genre")), h("p", {class: "blurb"}, trText("Mêmes sources présentes, dans d'autres mois.")), h("div", {class: "cards"}, d.similar.map(insightCard))));
  return v;
}

function stripChart(d) {
  const seg = d.strip.filter((s) => S.on.has(s.source)), rows = Object.keys(SRC).filter((k) => seg.some((s) => s.source === k));
  if (!rows.length) return h("span");
  const L = 74, W = 640, RH = 16, T = 4, H = T + rows.length * RH + 18, X = (m) => L + (Math.min(m, 1440) / 1440) * (W - L - 6);
  const svg = sv("svg", {viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": trText("Répartition des moments sur 24 heures"), style: "margin-bottom:10px"});
  for (let hh = 0; hh <= 24; hh += 3) svg.append(sv("line", {x1: X(hh * 60), x2: X(hh * 60), y1: T, y2: H - 16, stroke: "#eceae4"}), sv("text", {x: X(hh * 60), y: H - 3, "text-anchor": "middle"}, hh + " h"));
  rows.forEach((k, r) => {
    const y = T + r * RH;
    svg.append(sv("text", {x: L - 6, y: y + 11, "text-anchor": "end"}, SRC[k].label));
    for (const s of seg.filter((x) => x.source === k)) { const rc = sv("rect", {x: X(s.from), y: y + 2, width: Math.max(3, X(s.to) - X(s.from)), height: RH - 5, rx: 2, fill: HEX[k], opacity: 0.85}); rc.append(sv("title", null, s.label)); svg.append(rc); }
  });
  return svg;
}

const STATE_TXT = {aucune: trText("pas d'activité ce jour-là"), aucune_incertaine: trText("pas d'activité enregistrée (couverture incertaine)"), non_couvert: trText("données non couvertes à cette date")};

function momentNodes(d) {
  const out = [], vis = (e) => S.on.has(e.source);
  const any = d.any_day.filter(vis), timed = d.timed.filter(vis);
  if (timed.length) { out.push(h("div", {class: "secl"}, trText("Heure par heure · {0}", timed.length))); out.push(...preview(timed, "timed")); }
  if (any.length) { out.push(h("div", {class: "secl"}, trText("Dans la journée · heure non fournie · {0}", any.length))); out.push(...preview(any.sort((a, b) => a.source.localeCompare(b.source)), "any")); }
  if (!any.length && !timed.length) out.push(h("div", {class: "empty"}, trText("Rien à afficher pour les sources sélectionnées.")));
  const active = new Set(any.concat(timed).map((e) => e.source));
  const lines = Object.keys(SRC).filter((k) => S.on.has(k) && !active.has(k));
  if (lines.length) { out.push(h("div", {class: "secl"}, trText("Sans événement"))); lines.forEach((k) => out.push(h("div", {class: "cov"}, h("b", null, SRC[k].label), " — ", STATE_TXT[d.coverage[k]] || d.coverage[k]))); }
  return out;
}

// Liste longue : aperçu chronologique (début, et ce qui suit replié), puis « tout afficher ».
const PREVIEW = 6;
function preview(list, key) {
  if (list.length <= PREVIEW + 2 || S.open[key]) {
    const out = list.map(eventCard);
    if (list.length > PREVIEW + 2) out.push(h("button", {class: "more-btn", onclick: (e) => { S.open[key] = false; e.target.closest(".panel").dispatchEvent(new Event("redraw")); }}, trText("Réduire")));
    return out;
  }
  const rest = list.slice(PREVIEW);
  const srcs = [...new Set(rest.map((e) => e.source))];
  const span = rest[0].time ? trText(" · de {0} à {1}", rest[0].time, rest[rest.length - 1].end || rest[rest.length - 1].time) : "";
  return [...list.slice(0, PREVIEW).map(eventCard),
    h("button", {class: "more-btn", onclick: (e) => { S.open[key] = true; e.target.closest(".panel").dispatchEvent(new Event("redraw")); }},
      h("span", {class: "more-ic"}, srcs.map((k) => srcIcon(k, 16))), trText("Afficher les {0} autres{1}", rest.length, span),
      ...(() => { const n = rest.filter((e) => e.top10 && e.top10.state === "top").length; return n ? [h("span", {class: "badge t10"}, trText("dont {0} visionnage{1} du Top 10", n, n > 1 ? "s" : ""))] : []; })())];
}

function eventCard(e) {
  const t = e.time ? (e.end && e.end !== e.time ? `${e.time}–${e.end}` : e.time) : "";
  const bd = h("div", {class: "bd"});
  if (e.source === "bankin") bd.append(e.bank_kind === "variable" ? h("span", {class: "badge"}, e.share != null ? trText("{0} de la marge", pct1(e.share)) : trText("marge inconnue")) : h("span", {class: "badge g"}, e.bank_kind_label));
  if (e.minutes && e.source !== "bankin") bd.append(h("span", {class: "badge g"}, e.minutes + " min"));
  if (e.km) bd.append(h("span", {class: "badge g"}, e.km.toLocaleString(LOCALE) + " km"));
  for (const b of e.badges || []) bd.append(h("span", {class: "badge o"}, b));
  if (e.top10 && e.top10.state === "top") bd.append(h("a", {class: "badge t10", href: "#/top10", title: trText("Classement public hebdomadaire Netflix du pays où tu regardais (semaine du lundi au dimanche)")}, e.top10.label));
  if (e.qui && (VUE() !== "moi" || e.qui !== "moi")) bd.append(h("span", {class: "badge who"}, e.qui_nom));
  if (e.uids) bd.append(h("button", {class: "who-btn", type: "button", title: trText("Dire qui a regardé ou écouté"),
    onclick: (x) => { x.stopPropagation(); const o = el.querySelector(".who"); if (o) o.remove(); else el.append(whoPanel(e)); }}, e.qui === "moi" ? trText("Ce n'est pas moi") : trText("Qui ?")));
  const detail = detailOf(e);
  const el = h("div", {class: "ev", style: `--c:${SRC[e.source].color}`, ...(detail ? {tabindex: 0, role: "button", "aria-expanded": "false"} : {})},
    h("div", {class: "ei"}, srcIcon(e.source, 18)), h("div", {class: "t"}, t), h("div", null, h("div", {class: "ti"}, e.fiche ? h("a", {class: "ti-l", href: "#/fiche/" + e.fiche, title: trText("Tout ce que tu as vu de ce titre"), onclick: (x) => x.stopPropagation()}, e.title) : e.title), e.subtitle ? h("div", {class: "su"}, e.subtitle) : null), bd);
  if (detail) {
    const toggle = () => { const open = el.querySelector(".detail"); if (open) { open.remove(); el.setAttribute("aria-expanded", "false"); } else { el.append(detail()); el.setAttribute("aria-expanded", "true"); } };
    el.addEventListener("click", toggle); el.addEventListener("keydown", (k) => { if (k.key === "Enter" || k.key === " ") { k.preventDefault(); toggle(); } });
  }
  return el;
}
// ------------------------------------------------------------------ « Qui regarde ? » : profils, appareils, règles
const SRCN = (k) => (SRC[k] || {}).label || k;
const period = (r) => r.du === r.au ? fmtDate(r.du) : `${fmtDate(r.du)} → ${fmtDate(r.au)}`;
function ruleText(r) {
  const c = [r.profil != null ? trText("profil « {0} »", r.profil) : null, r.appareil ? trText("appareil « {0} »", r.appareil) : null, r.serie ? trText("« {0} »", r.serie) : null, r.titre ? trText("titre « {0} »", r.titre) : null,
    r.du || r.au ? (r.du && r.au ? trText("du {0} au {1}", fmtDate(r.du), fmtDate(r.au)) : r.du ? trText("à partir du {0}", fmtDate(r.du)) : trText("jusqu'au {0}", fmtDate(r.au))) : null,
    r.heures ? trText("de {0} h à {1} h", r.heures[0], r.heures[1]) : null].filter(Boolean);
  return `${SRCN(r.source)} · ${c.join(" · ")}`;
}
async function viewPersonnes() {
  const o = await api("/api/personnes"), ps = o.personnes.filter((p) => !p.implicite), names = Object.fromEntries(o.personnes.map((p) => [p.id, p.nom]));
  const act = async (a, body, msg) => { try { await postJSON("/api/personnes/" + a, body); await reloadAll(); if (msg) noticeUndo(msg); } catch (x) { notice(trText("Impossible : ") + x.message); } };
  const counts = (n) => Object.entries(n || {}).map(([k, v]) => `${SRCN(k)} ${nf(v)}`).join(" · ") || trText("rien pour l'instant");
  const pSel = (cur, onPick, extra = []) => h("select", {onchange: (x) => x.target.value && onPick(x.target.value)},
    ...(cur ? [] : [h("option", {value: ""}, trText("Attribuer à…"))]), ...ps.map((p) => h("option", {value: p.id, selected: p.id === cur}, p.nom)), ...extra.map(([v, l]) => h("option", {value: v, selected: v === cur}, l)));
  const nom = h("input", {type: "text", maxlength: 40, placeholder: trText("Prénom, « Enfants », « Invités »…"), "aria-label": trText("Nom")});
  const people = h("section", {class: "panel"}, h("h3", null, trText("Les personnes")),
    h("div", {class: "qr-list"}, ...o.personnes.map((p) => h("div", {class: "qr-row"},
      h("b", null, p.nom), h("span", {class: "m"}, counts(p.n) + (p.exceptions ? ` · ${plural(p.exceptions, trText("exception"), trText("exceptions"))}` : "")),
      p.id === "moi" || p.implicite ? h("span", {class: "m"}, p.implicite ? trText("profils hors de netflix_profiles") : trText("toi")) : h("span", {class: "pager"},
        h("button", {class: "ghost", onclick: () => { const v = prompt(trText("Nouveau nom"), p.nom); if (v && v.trim()) act("personne", {id: p.id, nom: v.trim()}, trText("Renommé.")); }}, trText("Renommer")),
        h("button", {class: "ghost", onclick: () => { if (confirm(trText("Supprimer « {0} » ? Ses visionnages reviennent à « Moi » et ses règles sont retirées.", p.nom))) act("supprimer_personne", {id: p.id}, trText("Personne supprimée.")); }}, trText("Supprimer")))))),
    h("div", {class: "qr-add"}, nom, h("button", {onclick: () => { if (nom.value.trim()) act("personne", {nom: nom.value.trim()}, trText("« {0} » ajouté.", nom.value.trim())); }}, trText("Ajouter une personne"))));
  const profils = Object.entries(o.profils).map(([src, rows]) => h("section", {class: "panel"}, h("h3", null, trText("Profils {0} ", SRCN(src)), info(trText("Profils"), [trText("Un profil entier revient à une personne."), trText("Une règle plus précise ou une exception l'emporte."), o.netflix_profiles ? trText("netflix_profiles (config.json) : les profils qui n'y sont pas, et qui ne sont attribués à personne ici, sont rangés dans « Autres profils », masqués par défaut.") : trText("Sans attribution, un profil revient à « Moi ».")])),
    h("div", {class: "qr-list"}, ...rows.map((r) => h("div", {class: "qr-row"}, h("b", null, r.nom || trText("(sans nom)")), h("span", {class: "m"}, trText("{0} visionnages · {1}", nf(r.n), period(r))),
      pSel(r.personne || (r.repartition[0] || {}).id, (v) => act("profil", {source: src, profil: r.nom, personne: v}, trText("Profil « {0} » attribué à {1}.", r.nom, names[v] || trText("Autres profils"))), [["autres-profils", trText("Autres profils (masqués)")]]))))));
  const devs = Object.entries(o.appareils).map(([src, rows]) => {
    const more = rows.length > 10, box = h("div", {class: "qr-list"});
    const draw = (all) => box.replaceChildren(...rows.slice(0, all ? rows.length : 10).map((r) => h("div", {class: "qr-row"}, h("b", null, r.nom), h("span", {class: "m"}, `${nf(r.n)} · ${period(r)} · ${r.repartition.map((q) => `${q.nom} ${nf(q.n)}`).join(", ")}`),
      pSel("", async (v) => { try { const a = await postJSON("/api/personnes/apercu", {regle: {source: src, appareil: r.nom, personne: v}}); if (confirm(trText("Attribuer à {0} tout ce qui passe par « {1} » ? {2}, dont {3} qui changent de personne.", names[v], r.nom, plural(a.n, trText("élément"), trText("éléments")), nf(a.changent)))) act("regle", {regle: {source: src, appareil: r.nom, personne: v}}, trText("Appareil « {0} » attribué à {1}.", r.nom, names[v])); else draw(all); } catch (x) { notice(x.message); } }))),
      ...(more && !all ? [h("button", {class: "more-btn", onclick: () => draw(true)}, trText("Afficher les {0} autres", rows.length - 10))] : []));
    draw(false);
    return h("section", {class: "panel"}, h("h3", null, trText("Appareils {0} ", SRCN(src)), info(trText("Appareils"), [trText("Tel qu'écrit dans l'export, sans numéro de version."), trText("Attribuer un appareil crée une règle : tout ce qui passe par lui revient à cette personne, sauf exception."), trText("Pratique pour une enceinte, une télé ou une console partagées.")])), box);
  });
  const rf = {source: "spotify", personne: ps.find((p) => p.id !== "moi") ? ps.find((p) => p.id !== "moi").id : "moi", appareil: "", serie: "", du: "", au: "", h1: "", h2: ""};
  const rprev = h("p", {class: "who-prev", "aria-live": "polite"});
  const rbody = () => ({source: rf.source, personne: rf.personne, ...(rf.appareil ? {appareil: rf.appareil} : {}), ...(rf.serie.trim() ? {serie: rf.serie.trim()} : {}), ...(rf.du ? {du: rf.du} : {}), ...(rf.au ? {au: rf.au} : {}), ...(rf.h1 !== "" && rf.h2 !== "" ? {heures: [+rf.h1, +rf.h2]} : {})});
  let tm = null;
  const rp = () => { clearTimeout(tm); tm = setTimeout(async () => { try { const a = await postJSON("/api/personnes/apercu", {regle: rbody()}); rprev.textContent = trText("{0}, dont {1} qui changent de personne{2}.", plural(a.n, trText("élément concerné"), trText("éléments concernés")), nf(a.changent), a.exemples.length ? trText(" (par exemple {0})", a.exemples.join(", ")) : ""); } catch (x) { rprev.textContent = x.message; } }, 250); };
  const devSel = h("select", {onchange: (x) => { rf.appareil = x.target.value; rp(); }});
  const fillDev = () => devSel.replaceChildren(h("option", {value: ""}, trText("tous les appareils")), ...(o.appareils[rf.source] || []).map((r) => h("option", {value: r.nom}, r.nom)));
  fillDev();
  const inp = (k, type, attrs = {}) => h("input", {type, ...attrs, oninput: (x) => { rf[k] = x.target.value; rp(); }});
  const rules = h("section", {class: "panel"}, h("h3", null, trText("Règles "), info(trText("Règles"), [trText("Une règle attribue tout ce qui correspond à tous ses critères."), trText("La plus précise l'emporte ; à égalité, la plus récente."), trText("Elle s'applique aussi aux prochains imports.")])),
    o.regles.length ? h("div", {class: "qr-list"}, ...o.regles.map((r) => h("div", {class: "qr-row"}, h("b", null, r.personne_nom), h("span", {class: "m"}, `${ruleText(r)} · ${plural(r.n, trText("élément"), trText("éléments"))}`),
      h("button", {class: "ghost", onclick: () => act("supprimer_regle", {id: r.id}, trText("Règle retirée."))}, trText("Retirer"))))) : h("p", {class: "m"}, trText("Aucune règle pour l'instant.")),
    h("details", {class: "abo-more"}, h("summary", null, trText("Nouvelle règle "), h("span", {class: "m"}, trText("une période, un créneau, un appareil, une série ou un artiste"))),
      h("div", {class: "abo-grid"},
        h("label", {class: "abo-f"}, h("span", null, "Service"), h("select", {onchange: (x) => { rf.source = x.target.value; rf.appareil = ""; fillDev(); rp(); }}, ...Object.entries(o.sources).map(([k, l]) => h("option", {value: k, selected: k === rf.source}, l)))),
        h("label", {class: "abo-f"}, h("span", null, trText("Appareil")), devSel),
        h("label", {class: "abo-f"}, h("span", null, trText("Série, film, artiste ou émission")), inp("serie", "text", {maxlength: 200, placeholder: trText("facultatif, nom exact")})),
        h("label", {class: "abo-f"}, h("span", null, trText("Du")), inp("du", "date")), h("label", {class: "abo-f"}, h("span", null, trText("Au")), inp("au", "date")),
        h("label", {class: "abo-f"}, h("span", null, trText("Créneau (heures)")), h("span", {class: "qr-h"}, inp("h1", "number", {min: 0, max: 24, placeholder: "de"}), inp("h2", "number", {min: 0, max: 24, placeholder: trText("à")}))),
        h("label", {class: "abo-f"}, h("span", null, trText("C'était")), h("select", {onchange: (x) => { rf.personne = x.target.value; rp(); }}, ...ps.map((p) => h("option", {value: p.id, selected: p.id === rf.personne}, p.nom))))),
      rprev, h("div", {class: "pager"}, h("button", {class: "primary", onclick: () => act("regle", {regle: rbody()}, trText("Règle ajoutée."))}, trText("Ajouter la règle")))));
  return [h("div", {class: "us-head"}, h("div", null, h("h2", null, trText("Qui regarde ?")),
      h("p", {class: "blurb"}, trText("Un compte partagé mélange plusieurs personnes. Dis à qui correspond chaque profil ou appareil ; le menu « Vue de » montre ensuite les données de chacun, ou de tout le foyer.")))),
    h("div", {class: "tags"}, h("span", {class: "pill"}, h("span", {"aria-hidden": "true"}, "⌂ "), trText("Gardé dans personnes.json, sur cette machine")),
      h("span", {class: "pill"}, trText("Rien n'est attribué automatiquement")),
      info(trText("Ordre de priorité"), [trText("1. Une exception (« Ce n'est pas moi » sur un visionnage)."), trText("2. Une règle, la plus précise d'abord."), trText("3. Le profil."), trText("4. Sinon : « Moi ».")]),
      h("button", {class: "ghost", onclick: () => act("annuler", {}, null).then(() => notice(trText("Dernière modification annulée.")))}, trText("Annuler la dernière modification"))),
    people, ...profils, ...devs, rules];
}

// ------------------------------------------------------------------ « Ce n'est pas moi »
const PERS = () => (S.meta.personnes || []).filter((p) => p.id !== "autres-profils");
function noticeUndo(text) {
  const n = $("notice");
  n.replaceChildren(text + " ", h("button", {class: "ghost", onclick: async () => { await postJSON("/api/personnes/annuler", {}); notice(trText("Modification annulée.")); await reloadAll(); }}, trText("Annuler")));
}
function whoPanel(e) {
  const ps = PERS(), one = e.source === "spotify" ? (e.uids.length > 1 ? trText("cette session ({0} écoutes)", nf(e.uids.length)) : trText("cette écoute")) : trText("ce visionnage");
  const st = {qui: (ps.find((p) => p.id !== e.qui) || {id: "__new"}).id, scope: "un", nom: ""};
  const scopes = [["un", trText("{0} seulement", cap(one))],
    e.serie ? ["serie", e.source === "spotify" ? trText("Tout « {0} » (artiste ou émission)", e.serie) : trText("Toute la série ou le film « {0} »", e.serie)] : null,
    e.appareil ? ["appareil", trText("Tout ce qui passe par l'appareil « {0} »", e.appareil)] : null,
    e.profil != null ? ["profil", trText("Tout le profil « {0} »", e.profil)] : null].filter(Boolean);
  const prev = h("p", {class: "who-prev", "aria-live": "polite"});
  const regle = (pid) => ({source: e.source, personne: pid, ...(st.scope === "serie" ? {serie: e.serie} : st.scope === "appareil" ? {appareil: e.appareil} : {})});
  const refresh = async () => {
    if (st.scope === "un") { prev.textContent = trText("Une exception pour {0} : le reste ne bouge pas.", one); return; }
    if (st.scope === "profil") { prev.textContent = trText("Tous les visionnages de ce profil, passés et à venir. Une règle plus précise ou une exception l'emporte."); return; }
    try {
      const r = await postJSON("/api/personnes/apercu", {regle: regle(st.qui === "__new" ? "moi" : st.qui)});
      prev.textContent = trText("{0}{1}. Les prochains imports suivront la même règle.", plural(r.n, trText("élément concerné"), trText("éléments concernés")), r.du ? trText(", du {0} au {1}", fmtDate(r.du), fmtDate(r.au)) : "");
    } catch (x) { prev.textContent = x.message; }
  };
  const nom = h("input", {type: "text", maxlength: 40, placeholder: trText("Prénom, ou « Enfants », « Invités »…"), hidden: st.qui !== "__new", "aria-label": trText("Nom de la personne"), oninput: (x) => { st.nom = x.target.value; }});
  const save = async () => {
    try {
      let pid = st.qui;
      if (pid === "__new") { if (!st.nom.trim()) return notice(trText("Donne un nom à cette personne.")); pid = (await postJSON("/api/personnes/personne", {nom: st.nom.trim()})).id; }
      if (st.scope === "un") await postJSON("/api/personnes/exception", {uids: e.uids, personne: pid});
      else if (st.scope === "profil") await postJSON("/api/personnes/profil", {source: e.source, profil: e.profil, personne: pid});
      else await postJSON("/api/personnes/regle", {regle: regle(pid)});
      await reloadAll();
      noticeUndo(trText("Attribué à {0}.", pid === st.qui ? (ps.find((p) => p.id === pid) || {}).nom : st.nom.trim()));
    } catch (x) { notice(trText("Impossible d'enregistrer : ") + x.message); }
  };
  const box = h("div", {class: "who", onclick: (x) => x.stopPropagation(), onkeydown: (x) => x.stopPropagation()},
    h("label", null, trText("C'était "), h("select", {onchange: (x) => { st.qui = x.target.value; nom.hidden = st.qui !== "__new"; refresh(); }},
      ...ps.filter((p) => p.id !== e.qui).map((p) => h("option", {value: p.id, selected: p.id === st.qui}, p.nom)),
      h("option", {value: "__new", selected: st.qui === "__new"}, trText("quelqu'un d'autre…"))), " ", nom),
    h("fieldset", null, h("legend", null, trText("Pour")), ...scopes.map(([k, l]) => h("label", {class: "who-r"},
      h("input", {type: "radio", name: "who-" + e.id, value: k, checked: k === st.scope, onchange: () => { st.scope = k; refresh(); }}), l))),
    prev,
    h("div", {class: "pager"}, h("button", {class: "primary", onclick: save}, trText("Enregistrer")),
      h("span", {class: "abo-local"}, h("span", {"aria-hidden": "true"}, "⌂"), trText(" Gardé dans personnes.json, sur cette machine"))));
  refresh();
  return box;
}

function detailOf(e) {
  if (e.source === "bankin") return () => {
    if (e.bank_kind !== "variable") return h("div", {class: "detail"}, trText("Classé « {0} » : non compté dans les dépenses variables. Catégorie Bankin' d'origine : {1} › {2}.", e.bank_kind_label, e.raw_category, e.raw_subcategory));
    const med = e.median_share != null ? trText("La médiane par opération de « {0} » est de {1} de la marge ({2} opérations).", e.subtitle, pct1(e.median_share), e.n_median) : trText("Médiane de « {0} » non calculable ({1} opération{2}, il en faut au moins 3).", e.subtitle, e.n_median, e.n_median > 1 ? "s" : "");
    return h("div", {class: "detail"}, e.share != null ? trText("Cette dépense a pris {0} de la marge du mois. {1}", pct1(e.share), med) : trText("Marge du mois inconnue ou non positive : part non calculable."), h("br"), trText("Catégorie Bankin' d'origine : {0} › {1}.", e.raw_category, e.raw_subcategory));
  };
  if (e.items) return () => h("div", {class: "detail"}, ...e.items.map((i) => h("div", null, `${i.time} · ${i.title}`, i.subtitle ? " — " : null,
    i.subtitle ? (i.fiche ? h("a", {href: "#/fiche/" + i.fiche, onclick: (x) => x.stopPropagation()}, i.subtitle) : i.subtitle) : null)), e.count > e.items.length ? trText("… et {0} autres", e.count - e.items.length) : null);
  return null;
}

// ------------------------------------------------------------------ position dans le mois
function positionPanel(d) {
  const p = d.position, day = Number(d.date.slice(8));
  const box = h("div", {class: "panel"}, h("h3", null, trText("Où tu en étais dans ton mois")));
  if (p.status === "sans_donnees") { box.append(h("div", {class: "empty"}, trText("Pas de données bancaires pour ce mois : la position dans le mois n'est pas calculable."))); return box; }
  const mois = `${MOIS[Number(p.ym.slice(5)) - 1]} ${p.ym.slice(0, 4)}`, foot = h("p", {class: "foot"});
  if (p.status === "ok") {
    let t = trText("Au soir du {0}, tu avais utilisé {1} de ta marge de {2}", day, pct(p.mine_day), mois);
    t += p.median_day != null ? trText(", contre {0} au même stade en médiane des autres mois ({1} mois).", pct(p.median_day), p.n_day) : trText(". Aucun mois comparable pour ce jour.");
    box.append(h("p", {class: "sentence"}, t));
    const remaining = remainingMargin(p.status, p.mine_day);
    if (remaining !== null) {
      box.append(h("p", {class: "sentence margin-remaining"}, remaining < 0 ? trText("Tu avais dépassé ta marge nette après charges fixes de {0}.", pct(-remaining)) : trText("Il te restait {0} de ta marge nette après charges fixes.", pct(remaining))));
    }
    const dayShare = d.any_day.filter((e) => e.source === "bankin" && e.share != null).reduce((a, e) => a + e.share, 0);
    if (dayShare > 0) foot.append(trText("Les dépenses variables de ce jour pèsent {0} de la marge du mois. ", pct1(dayShare)));
  } else {
    box.append(h("div", {class: "warn"}, p.status === "nulle" ? trText("Aucune marge disponible ce mois-là (revenus − charges fixes ≤ 0) : pas de pourcentage.") : trText("Marge inconnue — {0}. Seule la médiane des mois comparables est affichée.", p.text)));
  }
  box.append(posChart(p, day), h("div", {class: "lg"}, h("span", null, h("i"), trText("Ce mois-ci")), h("span", null, h("i", {class: "d"}), trText("Médiane des mois comparables"))));
  const refs = p.refs.map((r) => `${MOIS[Number(r.slice(5)) - 1]} ${r.slice(0, 4)}`);
  foot.append(refs.length ? trText("Comparaison : {0} mois ({1}). {2}", refs.length, refs.join(", "), refs.length < 3 ? trText("Échantillon très petit : à lire comme un repère, pas comme une norme. ") : "") : trText("Aucun mois de référence valable pour ce jour. "));
  if (p.excluded.length) foot.append(h("br"), trText("Exclus : ") + p.excluded.map((e) => `${MOIS[Number(e.ym.slice(5)) - 1]} ${e.ym.slice(0, 4)} (${e.reason})`).join(" ; ") + ".");
  box.append(foot);
  return box;
}

function posChart(p, day) {
  const W = 520, H = 220, L = 42, R = 12, T = 12, B = 26, N = p.days;
  const vals = [...(p.mine || []), ...p.median.filter((v) => v != null)];
  const ymax = Math.max(1.05, ...vals) * 1.08;
  const X = (d) => L + ((d - 1) / (N - 1)) * (W - L - R), Y = (v) => T + (1 - v / ymax) * (H - T - B);
  const svg = sv("svg", {viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": trText("Cumul des dépenses variables en pourcentage de la marge")});
  const step = ymax > 3 ? 1 : ymax > 1.6 ? 0.5 : 0.25;
  for (let v = 0; v <= ymax; v += step) svg.append(sv("line", {x1: L, x2: W - R, y1: Y(v), y2: Y(v), stroke: v === 1 ? "#d97706" : "#eceae4", "stroke-dasharray": v === 1 ? "4 3" : ""}), sv("text", {x: L - 6, y: Y(v) + 4, "text-anchor": "end"}, Math.round(v * 100) + " %"));
  for (let d = 1; d <= N; d += d === 1 ? 4 : 5) svg.append(sv("text", {x: X(d), y: H - 8, "text-anchor": "middle"}, String(d)));
  const path = (arr, from, to) => { let s = "", pen = false; for (let d = from; d <= to; d++) { const v = arr[d - 1]; if (v == null) { pen = false; continue; } s += `${pen ? "L" : "M"}${X(d).toFixed(1)},${Y(v).toFixed(1)}`; pen = true; } return s; };
  svg.append(sv("path", {d: path(p.median, 1, N), fill: "none", stroke: "#667085", "stroke-width": 2, "stroke-dasharray": "5 4"}));
  if (p.mine) {
    svg.append(sv("path", {d: path(p.mine, 1, N), fill: "none", stroke: "#2f5bea", "stroke-width": 1.5, opacity: 0.25}));
    svg.append(sv("path", {d: path(p.mine, 1, day), fill: "none", stroke: "#2f5bea", "stroke-width": 3}));
    svg.append(sv("circle", {cx: X(day), cy: Y(p.mine[day - 1]), r: 5, fill: "#2f5bea"}));
  }
  if (p.median[day - 1] != null) svg.append(sv("circle", {cx: X(day), cy: Y(p.median[day - 1]), r: 4.5, fill: "#fff", stroke: "#667085", "stroke-width": 2}));
  svg.append(sv("line", {x1: X(day), x2: X(day), y1: T, y2: H - B, stroke: "#111", "stroke-width": 1, "stroke-dasharray": "2 3"}));
  return svg;
}

// ------------------------------------------------------------------ hypothèses & couverture
function renderHyp() {
  const m = S.meta, a = m.assumptions, b = $("hyp-body"); b.replaceChildren();
  const tbl = (head, rows) => h("table", {class: "t"}, h("tr", null, ...head.map((x) => h("th", null, x))), ...rows.map((r) => h("tr", null, ...r.map((x) => h("td", null, x)))));
  b.append(h("h2", null, trText("Hypothèses du calcul de marge")), h("p", null, trText("Ces règles sont des valeurs par défaut, modifiables dans config.json. Rien n'est deviné en silence : tout ce qui est ambigu est listé ici.")));
  for (const v of Object.values(a.kinds)) {
    const cats = v.categories.map(([c, s]) => `${c} › ${s || trText("toutes")}`);
    b.append(h("h3", null, trText("{0} — {1} opération{2}", cap(v.label), v.n_ops, v.n_ops > 1 ? "s" : "")), cats.length ? h("ul", null, ...cats.map((c) => h("li", null, c))) : h("div", {class: "empty"}, trText("aucune catégorie")));
  }
  b.append(h("p", null, cap(a.variable_note) + "."), h("p", null, trText("Entrées « à confirmer » comptées comme revenus : {0} · virements sortants comptés comme dépenses : {1} · virements internes non appariés : {2} · réserve d'épargne : {3}.", a.include_maybe_income ? trText("oui") : trText("non"), a.include_external_transfers ? trText("oui") : trText("non"), a.transfers_unpaired, a.reserve_active ? trText("active") : trText("aucune"))));
  b.append(h("h3", null, trText("Mois bancaires")), tbl([trText("Mois"), trText("Complet"), trText("Marge"), trText("Comptes de dépenses"), trText("Opérations"), trText("Revenus détectés"), trText("Charges fixes")], m.months.map((x) => [x.ym, x.complete ? trText("oui") : trText("non"), x.text, x.n_accounts, x.n_ops, x.n_income_ops, x.n_fixed_ops])));
  const rec = (r) => { if (!r) return ""; const p = [];
    if (r.auth_rows) p.push(trText("fait foi sur sa période ({0} opérations)", nf(r.auth_rows)));
    if (r.same) p.push(trText("{0} identiques dans un export plus récent", nf(r.same)));
    if (r.renamed) p.push(trText("{0} retrouvées sous un compte renommé ({1} compte{2})", r.renamed, r.renamed_accounts, r.renamed_accounts > 1 ? "s" : ""));
    if (r.relabeled) p.push(trText("{0} au libellé modifié", r.relabeled));
    if (r.probable) p.push(trText("{0} rapprochées par date et montant", r.probable));
    if (r.dropped) p.push(trText("{0} absentes de la mise à jour : écartées", r.dropped));
    if (r.kept_missing_account) p.push(trText("{0} conservées (compte absent de la mise à jour)", r.kept_missing_account));
    return p.join(" · "); };
  b.append(h("h3", null, trText("Couverture des exports")), h("p", null, trText("Quand plusieurs exports d'une même source se chevauchent, le plus récent fait foi sur sa période ; les anciens complètent ce qu'il ne couvre pas.")),
    tbl([trText("Source"), trText("Fichier"), trText("Exporté le"), trText("Du"), trText("Au"), trText("Croisement avec les autres exports"), trText("Note")], m.imports.map((i) => [i.source, i.file, i.export_date || "", i.start, i.end, rec(i.reconciliation), i.note || ""])));
  const nfp = (m.profiles || {}).netflix;
  if (nfp && nfp.n > 1) b.append(h("p", null, nfp.filtered
    ? trText("Netflix : {0} profils dans l'export, tous gardés sur cette machine ; {1} visionnages d'autres profils masqués (réglage netflix_profiles).", nf(nfp.n), nf(nfp.hidden_events))
    : trText("Netflix : {0} profils dans l'export, tous affichés. Pour dire lesquels sont les tiens : écran « Qui regarde ? ».", nf(nfp.n))));
  if (m.superseded_events && Object.keys(m.superseded_events).length) b.append(h("p", null, trText("Événements remplacés par un export plus récent : ") + Object.entries(m.superseded_events).map(([k, v]) => `${k} ${nf(v)}`).join(", ") + "."));
  b.append(h("h3", null, trText("Notes")), h("ul", null, ...a.notes.map((n) => h("li", null, n))));
}

// ------------------------------------------------------------------ usages : courbes par divertissement
const fmtU = (v, unit) => v == null ? "–" : unit === "h" ? fmtMin(Math.round(v * 60)) : (v >= 10 || v === Math.round(v) ? String(Math.round(v)) : v.toLocaleString(LOCALE, {minimumFractionDigits: 1, maximumFractionDigits: 1}));
const qtyU = (v, r) => `${fmtU(v, r.unit)} ${r.unit === "h" ? trText("d'écoute") : r.unit_label}`;
const EVK = {arret: {sym: "■", label: trText("Arrêt")}, pause: {sym: "‖", label: trText("Pause")}, hausse: {sym: "▲", label: trText("Hausse")}, baisse: {sym: "▼", label: trText("Baisse")}, pic: {sym: "★", label: trText("Pic")}, debut: {sym: "●", label: trText("Début")}, fin: {sym: "┤", label: trText("Fin des données")}};
const STATUS_CLS = {hausse: "up", baisse: "down", arret: "stop", stable: "flat", court: "flat", incertain: "flat"};
const t0 = (d) => new Date(d + "T00:00:00").getTime();

async function viewUsages() {
  const o = S.usage = S.usage || await api("/api/usage"), src = o.sources;
  if (!src.length) return emptyView(trText("Tes usages, semaine après semaine"), trText("Ajoute un export Spotify, Netflix, YouTube, TikTok, Prime Video ou Uber : une courbe par service montrera quand chaque usage démarre, grimpe, retombe ou s'arrête."));
  const a = Math.min(...src.map((r) => t0(r.first_cov))), b = Math.max(...src.map((r) => t0(r.last_cov)));
  const MH = 74, charts = [];
  const rows = src.map((r) => {
    const weeks = r.spark.map(([w, s, v]) => ({w, s, v}));
    const chart = h("div", {class: "us-chart"}, usageChart(r, weeks, {a, b, H: MH, mini: true}), h("i", {class: "us-dot", style: `--c:${HEX[r.src]}`, hidden: true}));
    charts.push({r, chart, byW: new Map(weeks.map((x) => [x.w, x])), ymax: Math.max(1e-9, ...weeks.filter((x) => t0(x.w) >= a - 7 * 864e5).map((x) => x.s ?? 0)) * 1.02});
    return h("a", {class: "us-row", href: "#/usages/" + r.src},
      h("div", {class: "us-id"}, srcIcon(r.src, 28), h("div", null, h("b", null, r.label), h("small", null, r.what)),
        h("span", {class: "pill " + (STATUS_CLS[r.status.kind] || "flat")}, r.status.text)),
      chart);
  });
  const list = h("div", {class: "panel us-list"}, timeAxis(a, b), rows, h("div", {class: "us-leg"}, Object.entries(EVK).filter(([k]) => !["debut", "pic", "fin"].includes(k)).map(([k, v]) => h("span", null, h("em", {class: "ev-" + k}, v.sym), v.label)), h("span", {class: "us-hint"}, trText("Survole les courbes pour comparer une même semaine"))));
  usageCursor(list, charts, a, b, MH);
  return [
    h("h1", null, trText("Tes usages, semaine après semaine")),
    h("p", {class: "lead"}, trText("Une courbe par type de divertissement, sur la même ligne du temps : on voit quand chaque usage démarre, grimpe, retombe ou s'arrête. Chaque courbe a sa propre échelle (son plus haut touche le haut de la ligne). Les zones hachurées ne sont couvertes par aucun export : l'absence de courbe n'y veut rien dire.")),
    list,
  ];
}

// Survol synchronisé : une même barre traverse toutes les courbes, avec la valeur de chaque usage cette semaine-là.
const isoD = (x) => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`;
const mondayOf = (d) => { const x = new Date(d + "T12:00:00"); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return isoD(x); };
function usageCursor(list, charts, a, b, MH) {
  const line = h("div", {class: "us-vline", hidden: true}), tip = h("div", {class: "us-tip us-tip-all", hidden: true});
  list.append(line, tip);
  const evByWeek = charts.map(({r}) => { const m = new Map(); for (const e of r.events || []) if (EVK[e.kind]) { const w = mondayOf(e.week || e.date); (m.get(w) || m.set(w, []).get(w)).push(e); } return m; });
  const hide = () => { line.hidden = tip.hidden = true; for (const c of charts) c.chart.querySelector(".us-dot").hidden = true; };
  list.addEventListener("mouseleave", hide);
  list.addEventListener("mousemove", (ev) => {
    const cb = charts[0].chart.getBoundingClientRect(), lb = list.getBoundingClientRect();
    const f = (ev.clientX - cb.left) / cb.width;
    if (f < 0 || f > 1 || ev.clientY < lb.top) return hide();
    const w = mondayOf(isoD(new Date(a + f * (b - a)))), cx = ((t0(w) + 3.5 * 864e5 - a) / (b - a));
    if (cx < 0 || cx > 1) return hide();
    const px = cb.left - lb.left + cx * cb.width;
    line.hidden = false; line.style.left = px + "px";
    const lines = charts.map(({r, chart, byW, ymax}, i) => {
      const x = byW.get(w), dot = chart.querySelector(".us-dot");
      if (x && x.s != null) { dot.hidden = false; dot.style.left = cx * 100 + "%"; dot.style.top = (6 + (1 - x.s / ymax) * (MH - 10)) + "px"; }
      else dot.hidden = true;
      const evs = evByWeek[i].get(w) || [];
      const val = !x || x.v == null ? h("span", {class: "m"}, trText("non couvert")) : x.v ? h("b", null, qtyU(x.v, r)) : h("span", {class: "m"}, trText("rien"));
      return h("div", {class: "ut-row"}, srcIcon(r.src, 16), h("span", {class: "ut-l"}, r.label), val,
        ...evs.map((e) => h("div", {class: "ut-ev ev-" + e.kind}, `${EVK[e.kind].sym} ${e.title}`)));
    });
    tip.replaceChildren(h("b", {class: "ut-t"}, trText("Semaine du {0}", fmtDate(w))), ...lines);
    tip.hidden = false;
    const tw = tip.offsetWidth || 260;
    tip.style.left = (px + 16 + tw > lb.width - 8 ? px - 16 - tw : px + 16) + "px";
    tip.style.top = Math.max(8, Math.min(ev.clientY - lb.top - 40, lb.height - tip.offsetHeight - 8)) + "px";
  });
}

function timeAxis(a, b) {
  const W = 1000, svg = sv("svg", {viewBox: `0 0 ${W} 18`, width: "100%", class: "us-axis", preserveAspectRatio: "none"});
  const y0 = new Date(a).getFullYear(), y1 = new Date(b).getFullYear();
  if (t0(`${y0 + 1}-01-01`) - a > 120 * 864e5 || y0 === y1) svg.append(sv("text", {x: 2, y: 13, "text-anchor": "start"}, String(y0)));   // l'année de départ, si on y passe un moment
  for (let y = y0 + 1; y <= y1; y++) { const x = ((t0(`${y}-01-01`) - a) / (b - a)) * W; svg.append(sv("text", {x, y: 13, "text-anchor": "middle"}, String(y))); }
  return h("div", {class: "us-row us-axisrow"}, h("div"), h("div", {class: "us-chart"}, svg));
}

// Courbe d'usage : barres hebdo (détail), aire lissée, trous de couverture hachurés, phases marquées.
function usageChart(r, weeks, {a, b, H = 260, mini = false, onPick} = {}) {
  const W = 1000, T = mini ? 6 : 14, B = mini ? 4 : 24, L = mini ? 0 : 44, R = mini ? 0 : 8;
  a = a ?? t0(weeks[0].w); b = b ?? t0(weeks[weeks.length - 1].w) + 7 * 864e5;
  const X = (t) => L + ((t - a) / (b - a)) * (W - L - R);
  const vis = weeks.filter((x) => t0(x.w) >= a - 7 * 864e5 && t0(x.w) <= b);
  const ymax = Math.max(1e-9, ...vis.map((x) => (mini ? x.s : Math.max(x.v ?? 0, x.s ?? 0)) ?? 0)) * (mini ? 1.02 : 1.1);
  const Y = (v) => T + (1 - v / ymax) * (H - T - B);
  const svg = sv("svg", {viewBox: `0 0 ${W} ${H}`, width: "100%", height: mini ? H : null, preserveAspectRatio: mini ? "none" : "xMidYMid meet", class: "us-svg", role: "img", "aria-label": trText("Usage de {0} par semaine", r.label)});
  const defs = sv("defs");
  const pat = sv("pattern", {id: "hatch-" + r.src + (mini ? "m" : ""), width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)"});
  pat.append(sv("rect", {width: 3, height: 6, fill: "#ebe8e1"})); defs.append(pat); svg.append(defs);
  // trous de couverture
  const cov = r.coverage.map((c) => [t0(c.start), t0(c.end)]).sort((p, q) => p[0] - q[0]);
  const gaps = []; let cur = a;
  for (const [s, e] of cov) { if (s > cur) gaps.push([cur, Math.min(s, b)]); cur = Math.max(cur, e); }
  if (cur < b) gaps.push([cur, b]);
  for (const [s, e] of gaps) if (e > s) svg.append(sv("rect", {x: X(s), y: T, width: Math.max(0, X(e) - X(s)), height: H - T - B, fill: `url(#hatch-${r.src}${mini ? "m" : ""})`}));
  if (!mini) {
    const step = ymax > 40 ? Math.pow(10, Math.floor(Math.log10(ymax / 2))) * (ymax / Math.pow(10, Math.floor(Math.log10(ymax))) > 4 ? 5 : 2) : ymax > 8 ? 5 : ymax > 3 ? 1 : 0.5;
    for (let v = 0; v <= ymax; v += step) svg.append(sv("line", {x1: L, x2: W - R, y1: Y(v), y2: Y(v), stroke: "#eceae4"}), sv("text", {x: L - 6, y: Y(v) + 4, "text-anchor": "end"}, fmtU(v, r.unit)));
    const ys = new Date(a).getFullYear(), ye = new Date(b).getFullYear(), span = (b - a) / 864e5;
    if (span > 500) { for (let y = ys + 1; y <= ye; y++) svg.append(sv("text", {x: X(t0(`${y}-01-01`)), y: H - 6, "text-anchor": "middle"}, String(y)), sv("line", {x1: X(t0(`${y}-01-01`)), x2: X(t0(`${y}-01-01`)), y1: T, y2: H - B, stroke: "#e3e0d8"})); }
    else { for (let t = new Date(a); t.getTime() <= b; t.setMonth(t.getMonth() + 1)) { if (t.getDate() !== 1) { t.setDate(1); continue; } svg.append(sv("text", {x: X(t.getTime()), y: H - 6, "text-anchor": "middle"}, ABR[t.getMonth()])); } }
    const bw = Math.max(1, (X(a + 7 * 864e5) - X(a)) - 1);
    for (const x of vis) if (x.v) svg.append(sv("rect", {x: X(t0(x.w)), y: Y(x.v), width: bw, height: H - B - Y(x.v), fill: HEX[r.src], opacity: 0.16}));
  }
  // aire + ligne lissées, segmentées aux trous
  let path = "", area = "", seg = [];
  const flush = () => { if (seg.length > 1) { const p = seg.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(""); path += p; area += p + `L${seg[seg.length - 1][0].toFixed(1)},${H - B}L${seg[0][0].toFixed(1)},${H - B}Z`; } seg = []; };
  for (const x of vis) { if (x.s == null) { flush(); continue; } seg.push([X(t0(x.w) + 3.5 * 864e5), Y(x.s)]); }
  flush();
  svg.append(sv("path", {d: area, fill: HEX[r.src], opacity: mini ? 0.22 : 0.12}), sv("path", {d: path, fill: "none", stroke: HEX[r.src], "stroke-width": mini ? 1.6 : 2.4, "vector-effect": "non-scaling-stroke"}));
  // phases
  for (const e of r.events || []) {
    if (mini && !["arret", "pause", "hausse", "baisse"].includes(e.kind)) continue;
    const t = t0(e.week || e.date); if (t < a || t > b) continue;
    const x = X(t);
    if (!mini) svg.append(sv("line", {x1: x, x2: x, y1: T, y2: H - B, stroke: "#1b2130", "stroke-dasharray": "2 3", opacity: 0.35}));
    const g = sv("text", {x, y: mini ? 12 : T + 2, "text-anchor": "middle", class: "evm ev-" + e.kind}, EVK[e.kind].sym);
    g.append(sv("title", null, `${e.title} — ${e.text}`)); svg.append(g);
  }
  // survol (détail uniquement)
  if (!mini) {
    const tip = h("div", {class: "us-tip", hidden: true}), wrap = h("div", {class: "us-wrap"}, svg, tip);
    const cursor = sv("line", {y1: T, y2: H - B, stroke: "#1b2130", opacity: 0, "stroke-width": 1}); svg.append(cursor);
    const hit = sv("rect", {x: L, y: T, width: W - L - R, height: H - T - B, fill: "transparent", style: "cursor:pointer"}); svg.append(hit);
    const pick = (ev) => {
      const bb = svg.getBoundingClientRect(), xx = ((ev.clientX - bb.left) / bb.width) * W, t = a + ((xx - L) / (W - L - R)) * (b - a);
      let best = null; for (const x of vis) if (!best || Math.abs(t0(x.w) + 3.5 * 864e5 - t) < Math.abs(t0(best.w) + 3.5 * 864e5 - t)) best = x;
      return best;
    };
    hit.addEventListener("mousemove", (ev) => {
      const x = pick(ev); if (!x) return;
      const cx = X(t0(x.w) + 3.5 * 864e5); cursor.setAttribute("x1", cx); cursor.setAttribute("x2", cx); cursor.setAttribute("opacity", 0.5);
      tip.hidden = false;
      tip.replaceChildren(h("b", null, trText("Semaine du {0}", fmtDate(x.w))),
        h("div", null, x.v == null ? trText("Non couvert par l'export") : `${qtyU(x.v, r)}`),
        x.s != null ? h("div", {class: "m"}, trText("Tendance (4 sem.) : {0}", fmtU(x.s, r.unit))) : null,
        x.best ? h("div", {class: "m"}, trText("Clique pour ouvrir sa plus grosse journée")) : null);
      const bb = wrap.getBoundingClientRect(), px = ev.clientX - bb.left;
      tip.style.left = Math.min(Math.max(8, px + 14), bb.width - 230) + "px";
    });
    hit.addEventListener("mouseleave", () => { tip.hidden = true; cursor.setAttribute("opacity", 0); });
    hit.addEventListener("click", (ev) => { const x = pick(ev); if (x && x.best) location.hash = dayHref(x.best); });
    return wrap;
  }
  return svg;
}

async function viewUsage(src) {
  const r = await api("/api/usage?src=" + src);
  S.usage = S.usage || await api("/api/usage");
  const years = r.years.map((y) => y.year);
  const zoom = S.usageZoom && S.usageZoom.src === src ? S.usageZoom.y : "all";
  const chartHost = h("div");
  const zoomBar = h("div", {class: "seg small"});
  const draw = (z) => {
    S.usageZoom = {src, y: z};
    const a = z === "all" ? null : t0(`${z}-01-01`), b = z === "all" ? null : t0(`${Number(z) + 1}-01-01`);
    chartHost.replaceChildren(usageChart(r, r.weeks, {a, b}));
    zoomBar.replaceChildren(h("span", {class: "seg-l"}, trText("Période")), h("button", {class: z === "all" ? "on" : "", onclick: () => draw("all")}, trText("Tout")), ...years.map((y) => h("button", {class: z === y ? "on" : "", onclick: () => draw(y)}, y)));
  };
  draw(zoom);
  const st = r.status, maxY = Math.max(...r.years.map((y) => y.per_week));
  const others = S.usage.sources.filter((x) => x.src !== src);
  return [
    h("div", {class: "crumbs"}, h("a", {href: "#/usages"}, trText("← Tous les usages")), h("div", {class: "pager"}, ["netflix", "spotify", "youtube", "uber", "prime"].includes(src) ? h("a", {class: "mini-src", href: "#/abonnements"}, trText("Ce que ça te coûte →")) : null, others.map((x) => h("a", {class: "mini-src", href: "#/usages/" + x.src}, srcIcon(x.src, 18), x.label)))),
    h("div", {class: "us-head"}, srcIcon(src, 44), h("div", null, h("h1", {style: "margin:0"}, r.label), h("p", {class: "lead", style: "margin:2px 0 0"}, trText("{0} · du {1} au {2} · {3} jours actifs", r.what, fmtDate(r.first), fmtDate(r.last), nf(r.active_days)))),
      h("span", {class: "pill big " + (STATUS_CLS[st.kind] || "flat")}, st.text)),
    r.uncertain ? h("div", {class: "warn", style: "margin:12px 0"}, trText("L'historique de cette source est clairsemé (export partiel) : un creux peut venir de l'export plutôt que de ton usage. Les hausses, baisses, pauses et arrêts ne sont donc pas calculés.")) : null,
    h("div", {class: "panel"}, h("div", {class: "row-head"}, h("h3", {style: "margin:0"}, trText("{0} par semaine", cap(r.unit === "h" ? trText("heures d'écoute") : r.unit_label))), zoomBar),
      chartHost, h("p", {class: "foot"}, trText("Barres claires : chaque semaine. Courbe : tendance sur 4 semaines. Hachures : période sans données. Survole pour le détail, clique pour ouvrir la journée la plus intense de la semaine."))),
    h("div", {class: "grid"},
      h("div", {class: "panel"}, h("h3", null, trText("Les grandes phases")),
        h("ol", {class: "phases"}, r.events.map((e) => h("li", {class: "ph-" + e.kind},
          h("span", {class: "evm ev-" + e.kind}, EVK[e.kind].sym),
          h("div", null, h("b", null, e.title), h("small", null, fmtDate(e.date)), h("p", null, e.text),
            e.kind !== "fin" ? h("a", {href: dayHref(e.date)}, trText("Ouvrir ce jour →")) : null))))),
      h("div", null,
        h("div", {class: "panel"}, h("h3", null, trText("Année par année")), h("table", {class: "t yr"},
          h("tr", null, h("th", null, trText("Année")), h("th", null, "Moyenne / semaine"), h("th", null, cap(r.years[0]?.count_label || "")), h("th", null, trText("Le plus présent"))),
          r.years.map((y) => h("tr", null, h("td", null, h("a", {href: "#/parcourir/" + y.year}, y.year)),
            h("td", null, h("span", {class: "ybar"}, h("i", {style: `width:${(y.per_week / maxY) * 100}%;background:${HEX[src]}`})), fmtU(y.per_week, r.unit) + (y.cov_weeks < 40 ? trText(" ({0} sem.)", y.cov_weeks) : "")),
            h("td", null, nf(y.count)), h("td", {class: "top"}, y.top.join(", ") || "–"))))),
        h("div", {class: "panel"}, h("h3", null, trText("Quand ?")), profileBars(r.hours, Array.from({length: 24}, (_, i) => (i % 3 ? "" : i + " h")), src, trText("Heure de la journée (part des éléments)")),
          profileBars(r.weekdays, (LANGUAGE === "en" ? ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] : ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]), src, trText("Jour de la semaine (moyenne par jour couvert, en {0})", r.unit === "h" ? trText("heures") : r.unit_label))))),
  ];
}

function profileBars(vals, labels, src, title) {
  if (!vals) return null;
  const W = 480, H = 96, n = vals.length, mx = Math.max(...vals.filter((v) => v != null)) || 1, bw = (W - 10) / n;
  const svg = sv("svg", {viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": title});
  vals.forEach((v, i) => {
    const hh = ((v || 0) / mx) * (H - 26);
    svg.append(sv("rect", {x: 5 + i * bw + 1, y: H - 18 - hh, width: bw - 2, height: hh, rx: 2, fill: HEX[src], opacity: 0.25 + 0.75 * ((v || 0) / mx)}));
    if (labels[i]) svg.append(sv("text", {x: 5 + i * bw + bw / 2, y: H - 4, "text-anchor": "middle"}, labels[i]));
  });
  return h("div", {class: "prof"}, h("small", null, title), svg);
}

// ------------------------------------------------------------------ recherche par titre ou artiste, et fiche
const UNIT_T = {serie: [trText("visionnage"), trText("visionnages")], titre: [trText("visionnage"), trText("visionnages")], video: [trText("visionnage"), trText("visionnages")],
  artiste: [trText("écoute"), trText("écoutes")], morceau: [trText("écoute"), trText("écoutes")], podcast: [trText("écoute"), trText("écoutes")], commande: [trText("commande"), trText("commandes")]};
const unitT = (t, n) => plural(n, ...UNIT_T[t]);
const span2 = (a, b) => a === b ? fmtDate(a) : a.slice(0, 7) === b.slice(0, 7) ? `${cap(MOIS[+a.slice(5, 7) - 1])} ${a.slice(0, 4)}` : `${ymShort(a)} → ${ymShort(b)}`;
const fold = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

// Surligne la recherche dans un libellé, sans tenir compte des accents ni de la casse.
function mark(label, q) {
  const words = fold(q).split(/[^\p{L}\p{N}]+/u).filter((w) => w.length > 1);
  if (!words.length) return label;
  const chars = [...label], f = chars.map((c) => fold(c)), flat = f.join(""), at = [];
  let pos = 0; for (const x of f) { at.push(pos); pos += x.length; }
  const on = new Array(chars.length).fill(false);
  for (const w of words) for (let i = flat.indexOf(w); i >= 0; i = flat.indexOf(w, i + 1))
    chars.forEach((_, k) => { if (at[k] >= i && at[k] < i + w.length) on[k] = true; });
  const out = []; let buf = "", cur = false;
  chars.forEach((c, k) => { if (on[k] !== cur) { if (buf) out.push(cur ? h("mark", null, buf) : buf); buf = ""; cur = on[k]; } buf += c; });
  if (buf) out.push(cur ? h("mark", null, buf) : buf);
  return out;
}

function initSearch() {
  const q = $("q");
  let timer = null;
  const go = () => {
    const v = q.value.trim(), target = v ? "#/recherche/" + encodeURIComponent(v) : "#/recherche";
    if (location.hash === target) return;
    if (/^#\/recherche/.test(location.hash)) location.replace(target); else location.hash = target;   // une seule entrée d'historique par recherche
  };
  q.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(go, 220); });
  $("find").addEventListener("submit", (e) => { e.preventDefault(); clearTimeout(timer); go(); const a = $("view").querySelector(".hit"); if (a && q.value.trim()) a.focus(); });
  q.addEventListener("keydown", (e) => { if (e.key === "Escape") { q.value = ""; q.blur(); } if (e.key === "ArrowDown") { const a = $("view").querySelector(".hit"); if (a) { e.preventDefault(); a.focus(); } } });
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !e.ctrlKey && !e.metaKey && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) { e.preventDefault(); q.focus(); q.select(); }
  });
}

function hitRow(it, q) {
  const what = [it.sub, it.type_label, SRC[it.source].label].filter(Boolean).join(" · ");
  return h("a", {class: "hit", href: "#/fiche/" + it.id, style: `--c:${SRC[it.source].color}`},
    srcIcon(it.source, 30),
    h("div", {class: "hit-t"}, h("b", null, q ? mark(it.label, q) : it.label), h("small", null, what)),
    h("div", {class: "hit-n"}, h("b", null, plural(it.days, trText("jour"), trText("jours"))),
      h("small", null, unitT(it.type, it.count), it.minutes ? " · " + fmtMin(it.minutes) : "")),
    h("div", {class: "hit-d"}, span2(it.first, it.last)));
}

async function viewSearch(q) {
  const r = await api("/api/recherche?q=" + encodeURIComponent(q));
  S.lastSearch = location.hash;
  if (document.activeElement !== $("q")) $("q").value = q;
  const short = q && r.highlights;
  const lead = !q ? trText("Tape le nom d'une série, d'un film, d'un artiste, d'un morceau, d'une vidéo YouTube ou d'un article commandé. En attendant, voici ce qui revient le plus souvent.")
    : short ? trText("Encore une lettre : la recherche commence à deux caractères.")
    : r.total ? trText("{0}, du plus présent au moins présent. Les accents et les majuscules ne comptent pas.", plural(r.total, trText("résultat"), trText("résultats")))
    : trText("Rien de tel dans tes exports. Essaie une partie du titre seulement, ou vérifie dans « Hypothèses & couverture » que le service est bien importé.");
  const head = [h("h1", null, q && !short ? h("span", null, "« ", q, " »") : trText("Rechercher dans tes données")), h("p", {class: "lead"}, lead)];
  if (q && !short && !r.total) return head;
  return [...head, ...r.groups.map((g) => h("section", {class: "sec hits"},
    h("h2", null, g.label, g.total > g.items.length ? h("small", null, trText(" · {0} premiers sur {1}", g.items.length, nf(g.total))) : null),
    h("div", {class: "panel hit-list"}, g.items.map((it) => hitRow(it, short ? "" : q)))))];
}

function monthBars(months, src, minutes) {
  const W = 1000, H = 150, L = 8, R = 8, T = 10, B = 24, n = months.length, bw = (W - L - R) / Math.max(n, 1);
  const val = (m) => (minutes ? m.minutes : m.count) || 0, mx = Math.max(1, ...months.map(val));
  const svg = sv("svg", {viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": trText("Mois par mois"), class: "fiche-m"});
  svg.append(sv("line", {x1: L, x2: W - R, y1: H - B, y2: H - B, stroke: "#e3e0d8"}));
  months.forEach((m, i) => {
    const v = val(m), hh = (v / mx) * (H - T - B), x = L + i * bw, mo = +m.ym.slice(5, 7);
    const g = sv("a", {href: "#/parcourir/" + m.ym.slice(0, 4)});
    g.append(sv("rect", {x: x + bw * 0.12, y: H - B - hh, width: Math.max(1, bw * 0.76), height: Math.max(v ? 2 : 0, hh), rx: 2, fill: HEX[src], opacity: v ? 0.85 : 0}),
      sv("title", null, trText("{0} : {1}{2} fois", ymLabel(m.ym), minutes ? fmtMin(m.minutes) + " · " : "", m.count)));
    svg.append(g);
    // court : chaque mois (l'année à la place de janvier) ; long : les années seulement
    const lab = n <= 18 ? (mo === 1 ? m.ym.slice(0, 4) : ABR[mo - 1]) : (mo === 1 || (i === 0 && mo <= 9) ? m.ym.slice(0, 4) : null);
    if (lab) svg.append(sv("text", {x: n <= 18 ? x + bw / 2 : x + 2, y: H - 6, "text-anchor": n <= 18 ? "middle" : "start", "font-weight": mo === 1 ? 600 : null}, lab));
  });
  return svg;
}

// Numéros d'épisodes en plages : [1, 3, 4, 5] → « 1, 3 à 5 »
const epRange = (ns) => {
  const u = [...new Set(ns)].sort((a, b) => a - b), out = [];
  for (let i = 0; i < u.length;) {
    let j = i;
    while (j + 1 < u.length && u[j + 1] === u[j] + 1) j++;
    out.push(j === i ? `${u[i]}` : j === i + 1 ? `${u[i]}, ${u[j]}` : trText("{0} à {1}", u[i], u[j]));
    i = j + 1;
  }
  return out.join(", ");
};
// Les épisodes d'une saison sur une ligne : numéros regroupés, titres quand l'export en donne
const epText = (eps, max = 4) => {
  const nums = eps.filter((p) => p.n != null && !p.title).map((p) => p.n), named = eps.filter((p) => p.title), out = [];
  if (nums.length) out.push(trText("ép. ") + epRange(nums));
  named.slice(0, max).forEach((p) => out.push(p.title));
  if (named.length > max) out.push(`+ ${plural(named.length - max, trText("autre"), trText("autres"))}`);
  return out.join(" · ");
};
const seasonLine = (seasons, single) => h("span", {class: "fd-i"}, seasons.map((g) => h("span", {class: "fd-s"},
  single ? null : h("b", null, g.label), epText(g.episodes))));

async function viewFiche(id) {
  const f = await api("/api/fiche?id=" + encodeURIComponent(id)).catch(() => null);
  if (!f) return [h("div", {class: "warn"}, trText("Cette fiche n'existe pas ou plus (export retiré, ou autre « Vue de »)."))];
  const c = `--c:${SRC[f.source].color}`, hasMin = f.minutes != null, showItems = ["serie", "artiste", "podcast"].includes(f.type);
  const S0 = 30, list = h("div", {class: "fd-list"});
  // Barre de chaque jour : le temps passé (ou le nombre de fois sans durée). L'échelle s'arrête au 9e décile pour
  // qu'une seule journée de marathon n'écrase pas les autres ; les jours au-delà remplissent la barre et le signalent.
  const dayVal = (d) => (hasMin ? d.minutes || 0 : d.count), vals = f.by_day.map(dayVal).sort((a, b) => a - b);
  const dayMax = Math.max(1, vals[Math.floor(0.9 * (vals.length - 1))] || 0);
  const drawDays = (all) => list.replaceChildren(...[...(all ? f.by_day : f.by_day.slice(0, S0)).map((d) => h("a", {class: "fd", href: dayHref(d.date)},
    h("span", {class: "fd-d"}, cap(weekday(d.date)), " ", fmtDate(d.date)),
    h("span", {class: "fd-n"},
      h("span", {class: "fd-bar" + (dayVal(d) > dayMax ? " over" : ""), "aria-hidden": "true"}, h("i", {style: `width:${Math.min(100, Math.max(3, Math.round(100 * dayVal(d) / dayMax)))}%`})),
      hasMin && d.minutes ? h("b", null, fmtMin(d.minutes)) : null,
      h("span", {class: "fd-c"}, hasMin && d.minutes ? unitT(f.type, d.count) : h("b", null, unitT(f.type, d.count)))),
    d.seasons ? seasonLine(d.seasons, f.single_season)
      : showItems ? h("span", {class: "fd-i"}, d.items.map((i) => i.title).join(" · ") + (d.count > d.items.length ? " …" : "")) : null)),
    !all && f.by_day.length > S0 ? h("button", {class: "ghost", onclick: () => drawDays(true)}, trText("Afficher les {0} jours", f.by_day.length)) : null,
    f.days_truncated ? h("p", {class: "foot"}, trText("Et {0} jours plus anciens.", nf(f.days_truncated))) : null].filter(Boolean));
  drawDays(false);
  const lead = [f.type_label + (f.sub ? trText(" de {0}", f.sub) : ""), SRC[f.source].label, f.first === f.last ? trText("le {0}", fmtDate(f.first)) : trText("du {0} au {1}", fmtDate(f.first), fmtDate(f.last))].join(" · ");
  return [
    h("div", {class: "crumbs"}, h("a", {href: S.lastSearch || "#/recherche"}, trText("← Recherche")),
      h("div", {class: "pager"}, h("a", {class: "mini-src", href: "#/usages/" + f.source}, srcIcon(f.source, 18), trText("Tout {0}", SRC[f.source].label)))),
    h("div", {class: "us-head"}, srcIcon(f.source, 44), h("div", null, h("h1", {style: "margin:0"}, f.label), h("p", {class: "lead", style: "margin:2px 0 0"}, lead))),
    h("div", {class: "sum"},
      h("div", {style: c}, h("small", null, cap(UNIT_T[f.type][1])), h("b", null, nf(f.count))),
      h("div", {style: c}, h("small", null, trText("Jours")), h("b", null, nf(f.days))),
      hasMin ? h("div", {style: c}, h("small", null, trText("Temps au total")), h("b", null, fmtMin(f.minutes))) : null,
      h("div", {style: c}, h("small", null, trText("Le plus intense")), h("b", null, h("a", {href: dayHref(f.record.date)}, fmtDate(f.record.date)), ` · ${unitT(f.type, f.record.count)}`)),
      h("div", {style: c}, h("small", null, trText("Première trace dans les exports")), h("b", null, h("a", {href: dayHref(f.first_item.date)}, fmtDate(f.first_item.date)), f.type === "serie" || f.type === "artiste" ? h("span", {class: "m"}, " · " + f.first_item.title) : null))),
    f.months.length > 1 ? h("div", {class: "panel"}, h("h3", null, hasMin ? trText("Temps par mois") : trText("Mois par mois")), monthBars(f.months, f.source, hasMin),
      h("p", {class: "foot"}, trText("Chaque barre est un mois. Survole pour le détail, clique pour ouvrir l'année."))) : null,
    h("div", {class: "grid"},
      h("div", {class: "panel", style: c}, h("h3", null, trText("Au fil des jours"), h("small", {class: "m"}, trText(" · du plus récent au plus ancien"))), list),
      h("div", null,
        f.parts && f.parts.items.length ? h("div", {class: "panel"}, h("h3", null, f.parts.label),
          f.type === "serie" ? h("div", {class: "fseasons"}, f.parts.items.map((p) => h("details", {open: f.parts.items.length === 1 || null},
            h("summary", null, h("span", null, p.title), h("small", null, `${plural(p.episodes, trText("épisode"), trText("épisodes"))} · ${unitT(f.type, p.count)}`)),
            h("ol", {class: "feps"}, p.list.map((e, _, all) => h("li", null,
              all.some((x) => x.n != null) ? h("span", {class: "feps-n"}, e.n != null ? String(e.n) : "") : null,
              h("span", null, e.title || (e.n != null ? trText("Épisode {0}", e.n) : p.title)),
              e.count > 1 ? h("small", null, trText("vu {0} fois", e.count)) : null))))))
          : h("ol", {class: "fparts"}, f.parts.items.map((p) => h("li", null, h("span", null, p.title), h("small", null, unitT(f.type, p.count)))))) : null,
        f.related.length ? h("div", {class: "panel"}, h("h3", null, trText("Voir aussi")), h("div", {class: "hit-list"}, f.related.map((it) => hitRow(it, "")))) : null,
        h("div", {class: "panel"}, h("h3", null, trText("Quand ?")),
          f.hours ? profileBars(f.hours, Array.from({length: 24}, (_, i) => (i % 3 ? "" : i + " h")), f.source, trText("Heure de la journée (nombre de fois)")) : null,
          profileBars(f.weekdays, (LANGUAGE === "en" ? ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] : ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]), f.source, trText("Jour de la semaine (nombre de jours)"))))),
  ];
}

// ------------------------------------------------------------------ routeur
// ------------------------------------------------------------------ ajouter un export (dépôt local)
const A = {sel: null, rows: [], busy: false, cat: null};
const newLot = () => Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, "0")).join("");
const sizeTxt = (n) => (n >= 1 << 30 ? (n / (1 << 30)).toLocaleString(LOCALE, {minimumFractionDigits: 1, maximumFractionDigits: 1}) + (LANGUAGE === "en" ? " GiB" : " Go") : n >= 1 << 20 ? Math.round(n / (1 << 20)) + (LANGUAGE === "en" ? " MiB" : " Mo") : Math.max(1, Math.round(n / 1024)) + (LANGUAGE === "en" ? " KiB" : " Ko"));
const post = (url, body, onProgress) => new Promise((ok, ko) => {
  const x = new XMLHttpRequest();
  x.open("POST", url + (url.includes("?") ? "&" : "?") + "lang=" + LANGUAGE); x.setRequestHeader("X-Rewind", "1");
  if (onProgress) x.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
  x.onload = () => { try { ok(JSON.parse(x.responseText)); } catch (e) { ko(new Error(trText("réponse illisible"))); } };
  x.onerror = () => ko(new Error(trText("serveur local injoignable")));
  x.send(body);
});

const phoneIcon = () => { const s = sv("svg", {viewBox: "0 0 24 24", width: 13, height: 13, "aria-hidden": "true"}); s.append(sv("rect", {x: 7, y: 3, width: 10, height: 18, rx: 2.5, fill: "none", stroke: "currentColor", "stroke-width": 2}), sv("line", {x1: 11, x2: 13, y1: 17.5, y2: 17.5, stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round"})); return s; };
// Bouton « Essayer avec des données fictives » (écran d'accueil vide) : le serveur prépare la démo, la lance à part,
// avec sa propre base, puis la page s'y rend. La démo affiche un lien pour revenir ici.
const RETOUR = (() => { const p = new URLSearchParams(location.search).get("retour") || ""; return /^\d{2,5}$/.test(p) ? `${location.protocol}//${location.hostname}:${p}/` : null; })();
function demoTry() {
  const btn = h("button", {class: "primary"}, trText("Essayer avec des données fictives")), msg = h("p", {class: "blurb", role: "status"});
  btn.onclick = async () => {
    btn.disabled = true; msg.textContent = trText("Préparation de la démo : quelques secondes…");
    try {
      const r = await postJSON("/api/demo", {});
      location.href = localizedUrl(`${r.url}/${location.port ? "?retour=" + location.port : ""}#/`);
    } catch (e) { msg.textContent = trText("Impossible de lancer la démo : ") + e.message; btn.disabled = false; }
  };
  return h("div", {class: "panel demo-try"},
    h("div", null, h("h3", null, trText("Tes exports ne sont pas encore arrivés ?")),
      h("p", {class: "blurb"}, trText("Découvre Rewind avec une personne inventée : deux ans d'écoutes, de séries, de vidéos et de trajets, tous fictifs. La démo s'ouvre à part : tes données n'y sont jamais mélangées."))),
    h("div", {class: "demo-act"}, btn, msg));
}
function demoBanner() {
  if (!S.meta.demo || document.querySelector(".demo-b")) return;
  document.querySelector(".subbar").after(h("div", {class: "demo-b", role: "note"},
    h("b", null, trText("Démo")), h("span", null, trText("Tout ce que tu vois ici est inventé. Tes vraies données ne sont pas touchées.")),
    RETOUR ? h("a", {href: localizedUrl(RETOUR)}, trText("← Revenir à mon Rewind")) : null));
}
async function viewAdd() {
  A.cat = await api("/api/providers");
  const root = h("div", {class: "add"});
  const draw = () => {
    const empty = !S.home.totals.days;
    const P = A.cat.providers.map(englishProvider), sel = P.find((p) => p.key === A.sel), apps = P.filter((p) => p.where === "app");
    const tiles = h("div", {class: "prov-grid", role: "group", "aria-label": "Service"}, P.map((p) => {
      const hv = p.have, on = A.sel === p.key;
      return h("button", {class: "prov" + (on ? " on" : ""), style: `--c:${HEX[p.key]}`, "aria-pressed": String(on), onclick: () => { A.sel = on ? null : p.key; draw(); }},
        p.where === "app" ? h("span", {class: "pwhere", title: trText("Cet export se demande dans l'application mobile, pas sur le site")}, phoneIcon(), trText("Appli mobile")) : null,
        srcIcon(p.key, 44), h("b", null, p.label), h("span", {class: "pw"}, p.what),
        hv.n_files ? h("span", {class: "pst ok"}, "✓ ", hv.end ? trText("jusqu'au {0}", fmtDate(hv.end)) : trText("ajouté")) : h("span", {class: "pst"}, trText("Pas encore ajouté")));
    }));
    const input = h("input", {type: "file", multiple: true, accept: A.cat.exts.join(","), class: "sr", "aria-label": trText("Choisir des fichiers"), onchange: (e) => { send([...e.target.files]); e.target.value = ""; }});
    const zone = h("div", {class: "drop" + (A.busy ? " busy" : ""), style: sel ? `--c:${HEX[sel.key]}` : "",
      ondragover: (e) => { e.preventDefault(); zone.classList.add("over"); }, ondragleave: () => zone.classList.remove("over"),
      ondrop: (e) => { e.preventDefault(); zone.classList.remove("over"); send([...e.dataTransfer.files]); }},
      h("div", {class: "drop-ic"}, sel ? srcIcon(sel.key, 56) : P.map((p) => srcIcon(p.key, 30))),
      h("p", {class: "drop-t"}, sel ? trText("Dépose ici {0}", sel.drop) : trText("Dépose ici n'importe quel export, zip compris")),
      h("p", {class: "drop-s"}, sel ? trText("Tel que tu l'as reçu : inutile de le renommer ou de l'extraire.") : trText("Rewind reconnaît le service d'après le contenu. Choisis un service ci-dessus pour savoir quel fichier demander.")),
      h("button", {class: "primary", disabled: A.busy, onclick: () => input.click()}, A.busy ? trText("Import en cours…") : trText("Choisir un fichier")), input,
      sel ? h("p", {class: "drop-f"}, trText("Fichiers attendus : "), sel.expects.flatMap((x, i) => [i ? " · " : "", h("code", null, x)])) : h("p", {class: "drop-f"}, trText("Formats acceptés : "), h("code", null, ".zip"), " ", h("code", null, ".csv"), " ", h("code", null, ".json")));
    const zoneOrDemo = S.meta.demo ? h("div", {class: "drop demo-off"},
      h("p", {class: "drop-t"}, trText("Ici, c'est la démo : rien ne peut y être ajouté.")),
      h("p", {class: "drop-s"}, trText("Pour ajouter tes exports, reviens à ton Rewind. Les explications ci-dessus restent valables.")),
      RETOUR ? h("a", {class: "btn-a", href: localizedUrl(RETOUR)}, trText("← Revenir à mon Rewind")) : null) : zone;
    const how = sel ? h("div", {class: "panel how"},
      h("h3", null, trText("Comment obtenir l'export {0}", sel.label)),
      h("ol", null, sel.how.map((x) => h("li", null, x))),
      h("p", {class: "how-d"}, h("b", null, trText("Délai : ")), sel.delay),
      sel.where === "app" ? h("p", {class: "how-app"}, phoneIcon(), h("span", null, h("b", null, trText("À faire sur ton téléphone. ")), trText("La demande se fait dans l'application {0}, pas sur le site.", sel.label))) : null,
      sel.url ? h("a", {class: "ext", href: sel.url, target: "_blank", rel: "noopener noreferrer"}, trText("Ouvrir la page {0} ↗", sel.label)) : null,
      h("p", {class: "how-n"}, sel.note),
      sel.have.n_files ? h("p", {class: "how-n"}, trText("Déjà dans Rewind : du {0} au {1}", fmtDate(sel.have.start), fmtDate(sel.have.end)), sel.have.last_export ? trText(" (dernier export du {0}).", fmtDate(sel.have.last_export)) : ".", trText(" Un export plus récent complète l'ancien, sans doublon.")) : null,
      sel.key === "netflix" && sel.have.n_files && !T10() ? h("p", {class: "how-n"}, trText("En bonus : "), h("a", {href: "#/top10"}, trText("compare tes visionnages au Top 10 Netflix public →"))) : null) : null;
    const rows = A.rows.length ? h("div", {class: "panel up-list", "aria-live": "polite"}, h("h3", null, trText("Fichiers déposés")), A.rows.map(rowNode),
      !A.busy && A.rows.some((r) => r.status === "importé") ? h("p", {class: "up-done"}, h("a", {href: "#/"}, trText("Voir ce que ça change →"))) : null) : null;
    root.replaceChildren(
      h("h1", null, empty ? trText("Bienvenue dans Rewind") : trText("Ajouter un export")),
      h("p", {class: "lead"}, empty ? trText("Rewind croise les exports de tes services pour te raconter tes journées. Commence par en déposer un : choisis un service pour voir comment demander tes données, puis dépose le fichier reçu.")
        : trText("Choisis un service pour voir quel fichier demander, puis dépose-le tel que tu l'as reçu. Un export plus récent complète les précédents.")),
      h("p", {class: "local"}, h("span", {class: "lock", "aria-hidden": "true"}, "⌂"), trText(" Les fichiers vont de ton navigateur à ce programme, sur cette machine. Rien n'est envoyé ailleurs.")),
      ...(empty && S.meta.demo_dispo ? [demoTry()] : []),
      tiles, apps.length ? h("p", {class: "where-note"}, trText("Presque tous les exports se demandent sur le site du service. "), h("span", {class: "pwhere"}, phoneIcon(), trText("Appli mobile")),
        LANGUAGE === "en" ? `: request ${apps.map((p) => p.label).join(" and ")} in the mobile app on your phone.` : ` : ${apps.map((p) => p.label).join(" et ")} se ${apps.length > 1 ? "demandent" : "demande"} depuis l'application, sur ton téléphone.`) : null,
      h("div", {class: "add-cols" + (sel ? "" : " solo")}, zoneOrDemo, how), ...(rows ? [rows] : []));
  };
  const rowNode = (r) => h("div", {class: "up st-" + r.cls},
    r.provider ? srcIcon(r.provider, 28) : h("span", {class: "up-q", "aria-hidden": "true"}, "?"),
    h("div", {class: "up-m"}, h("b", null, r.file), h("span", null, r.text)),
    r.cls === "send" ? h("span", {class: "bar", role: "progressbar", "aria-valuenow": Math.round(r.p * 100), "aria-valuemin": 0, "aria-valuemax": 100}, h("i", {style: `width:${Math.round(r.p * 100)}%`})) : h("span", {class: "pill"}, trText(r.status)));
  async function send(files) {
    if (A.busy || !files.length) return;
    A.busy = true; $("language").disabled = true;
    const lot = newLot(), mine = files.map((f) => ({file: f.name, f, status: "en attente", cls: "wait", text: sizeTxt(f.size), p: 0}));
    A.rows = [...mine, ...A.rows.filter((r) => r.cls !== "wait" && r.cls !== "send")];
    draw();
    let ready = 0;
    for (const r of mine) {
      if (r.f.size > A.cat.max_bytes) { Object.assign(r, {status: "refusé", cls: "bad", text: trText("Fichier trop volumineux (4 Gio au plus).")}); draw(); continue; }
      Object.assign(r, {status: "envoi", cls: "send"}); draw();
      let last = 0;
      try {
        const res = await post(`/api/upload?lot=${lot}&name=${encodeURIComponent(r.f.name)}${A.sel ? "&provider=" + A.sel : ""}`, r.f, (p) => { r.p = p; if (p - last > 0.04 || p === 1) { last = p; draw(); } });
        if (res.error) throw new Error(res.error);
        Object.assign(r, {status: res.status, provider: res.provider, text: trText(res.message), safe: res.file, cls: res.status === "prêt" ? "ready" : res.status === "déjà importé" ? "dup" : "bad"});
        if (res.status === "prêt") { ready++; r.status = "reconnu"; }
      } catch (e) { Object.assign(r, {status: "erreur", cls: "bad", text: trText("Envoi impossible : ") + e.message}); }
      draw();
    }
    if (ready) {
      mine.filter((r) => r.cls === "ready").forEach((r) => { r.text = trText("Rangement et import…"); });
      draw();
      try {
        const res = await post(`/api/import?lot=${lot}`, "");
        if (res.error) throw new Error(res.error);
        for (const x of res.files) {
          const r = mine.find((m) => m.cls === "ready" && (m.safe || m.file) === x.file);
          if (!r) continue;
          const cov = x.coverage && x.coverage[0] ? trText(" · du {0} au {1}", fmtDate(x.coverage[0]), fmtDate(x.coverage[1])) : "";
          Object.assign(r, x.status === "importé" ? {status: "importé", cls: "ok", provider: x.provider, text: trText("{0} lignes lues{1}{2}", nf(x.rows), x.new != null ? trText(", dont {0} nouvelles", nf(x.new)) : "", cov)}
            : x.status === "rangé" ? {status: "déjà importé", cls: "dup", provider: x.provider, text: trText("Rangé, mais son contenu était déjà dans Rewind.")}
            : {status: "non reconnu", cls: "bad", text: trText(x.message)});
        }
        [S.meta, S.frise, S.home, A.cat] = await Promise.all([api("/api/meta"), api("/api/frise"), api("/api/home"), api("/api/providers")]);
        S.day = null; S.t10 = null; S.usage = null; renderHyp(); fillVue(); markEmpty(); $("tab-top10").hidden = !T10();
      } catch (e) { mine.filter((r) => r.cls === "ready").forEach((r) => Object.assign(r, {status: "erreur", cls: "bad", text: trText("Import impossible : ") + e.message})); }
    }
    A.busy = false; $("language").disabled = false; draw();
  }
  draw();
  return [root];
}

async function route() {
  notice(""); hidePop();
  const hsh = location.hash || "#/", view = $("view"), seq = S.seq = (S.seq || 0) + 1;
  let nodes, tab = "home";
  try {
    const mDay = hsh.match(/^#\/jour\/(\d{4}-\d{2}-\d{2})$/) || hsh.match(/^#(\d{4}-\d{2}-\d{2})$/), mBr = hsh.match(/^#\/parcourir(?:\/(\d{4}))?$/);
    const mQ = hsh.match(/^#\/recherche(?:\/(.*))?$/), mF = hsh.match(/^#\/fiche\/(\w+)$/);
    if (mQ) { nodes = await viewSearch(decodeURIComponent(mQ[1] || "")); tab = "search"; }
    else if (mF) { nodes = await viewFiche(mF[1]); tab = "search"; }
    else if (mDay) { nodes = await viewDay(mDay[1]); tab = "browse"; }
    else if (mBr) { nodes = await viewBrowse(mBr[1] || S.year); tab = "browse"; }
    else if (/^#\/usages\/?$/.test(hsh)) { nodes = await viewUsages(); tab = "usage"; }
    else if (hsh.match(/^#\/usages\/(\w+)$/)) { nodes = await viewUsage(hsh.match(/^#\/usages\/(\w+)$/)[1]); tab = "usage"; }
    else if (/^#\/ajouter\/?$/.test(hsh)) { nodes = await viewAdd(); tab = "add"; }
    else if (/^#\/top10\/?$/.test(hsh)) { nodes = await viewTop10(); tab = "top10"; }
    else if (/^#\/abonnements\/?$/.test(hsh)) { nodes = await viewAbonnements(); tab = "abo"; }
    else if (/^#\/personnes\/?$/.test(hsh)) { nodes = await viewPersonnes(); tab = "qui"; }
    else if (!S.home.totals.days) { location.hash = "#/ajouter"; return; }
    else nodes = viewHome();
  } catch (e) { nodes = [h("div", {class: "warn"}, trText("Impossible d'afficher cette page : ") + e.message)]; }
  if (seq !== S.seq) return;                // une navigation plus récente (frappe dans la recherche) a déjà la main
  view.replaceChildren(...nodes.filter(Boolean));
  if (tab !== "search" && document.activeElement !== $("q")) $("q").value = "";
  const h1 = view.querySelector("h1"); document.title = h1 ? `${h1.textContent} · Rewind` : "Rewind";
  $("tab-home").classList.toggle("on", tab === "home"); $("tab-browse").classList.toggle("on", tab === "browse"); $("tab-usage").classList.toggle("on", tab === "usage"); $("tab-add").classList.toggle("on", tab === "add"); $("tab-top10").classList.toggle("on", tab === "top10"); $("tab-abo").classList.toggle("on", tab === "abo"); $("btn-qui").classList.toggle("on", tab === "qui");
  if (!(tab === "search" && document.activeElement === $("q"))) window.scrollTo(0, 0);
}

// ------------------------------------------------------------------ Top 10 Netflix : tes visionnages face au classement de leur semaine
const T10 = () => !!(S.meta && S.meta.top10 && S.meta.top10.available);
async function top10Data() { return S.t10 = S.t10 || await api("/api/top10"); }
const plural = (n, one, many) => `${nf(n)} ${n > 1 ? many : one}`;
const ymLabel = (ym) => { const [y, m] = ym.split("-").map(Number); return `${cap(MOIS[m - 1])} ${y}`; };
const addDays = (d, n) => { const x = new Date(d + "T12:00:00"); x.setDate(x.getDate() + n); return isoD(x); };
const weekRange = (sun) => { const mon = addDays(sun, -6); return trText("du {0} au {1}", fmtDate(mon, mon.slice(0, 4) !== sun.slice(0, 4)), fmtDate(sun)); };
const t10Why = (c) => trText("{0} visionnage{1} sur {2} vérifiable{3} étai{4} dans le Top 10 Netflix de leur semaine. Écartés : {5} faute de données (semaine non couverte), {6} faute de correspondance (titre ou saison à vérifier). Chaque visionnage compte, pas chaque titre.", c.top, c.top > 1 ? "s" : "", c.verifiables, c.verifiables > 1 ? "s" : "", c.top > 1 ? "ent" : "t", c.non_couverte, c.a_verifier);

function t10MonthLine(c) {
  if (!c || !c.n) return null;
  const ec = c.ecartes ? ` · ${plural(c.ecartes, trText("écarté"), trText("écartés"))}` : "";
  return h("a", {class: "t10m" + (c.top ? " hit" : ""), href: "#/top10", title: t10Why(c)},
    c.pct == null ? trText("Top 10 : rien de vérifiable") : `Top 10 : ${c.pct} %`,
    h("small", null, c.pct == null ? ec : trText(" · {0}/{1} visionnages{2}", c.top, c.verifiables, ec)));
}

// Téléchargement du classement public depuis l'interface (même travail que `rewind top10 --telecharger`).
function top10Download() {
  const pays = h("input", {type: "text", value: "FR", size: 8, "aria-label": trText("Pays"), spellcheck: "false", autocomplete: "off"});
  const btn = h("button", {class: "primary"}, trText("Télécharger le classement")), msg = h("p", {class: "blurb", role: "status"});
  btn.onclick = async () => {
    btn.disabled = true; msg.textContent = trText("Téléchargement en cours (quelques Mo, jusqu'à une minute)…");
    try {
      const r = await postJSON("/api/top10/telecharger", {pays: pays.value});
      if (r.error) throw new Error(r.error);
      notice(trText("Classement importé ({0}).", r.pays.join(", ")));
      S.meta = await api("/api/meta"); S.t10 = null; $("tab-top10").hidden = !T10(); await route();
    } catch (e) { msg.textContent = trText("Impossible : ") + e.message; btn.disabled = false; }
  };
  return h("div", {class: "panel t10-dl"},
    h("p", {class: "lead"}, trText("Netflix publie chaque semaine son Top 10 par pays. Rewind le télécharge une fois, puis compare en local tes visionnages à ce classement.")),
    h("p", {class: "blurb"}, trText("C'est la seule action de Rewind qui va sur Internet : un fichier public est téléchargé, rien n'est envoyé. Tu as vécu dans plusieurs pays ? Écris-les séparés par une virgule (FR,ES).")),
    h("div", {class: "pager"}, h("label", null, trText("Pays "), pays), btn), msg);
}

async function viewTop10() {
  const o = await top10Data();
  const head = h("h1", null, trText("Top 10 Netflix : tu regardais ce que tout le monde regardait ?"));
  if (!o.available) return ((S.meta.sources.netflix || {}).coverage || []).length ? [head, top10Download()]
    : emptyView(trText("Top 10 Netflix : tu regardais ce que tout le monde regardait ?"), trText("Ajoute d'abord ton export Netflix : Rewind pourra ensuite comparer chaque visionnage au Top 10 public de sa semaine."));
  const t = o.totals, b = o.before_entry;
  const cov = o.countries.map((c) => `${c.name} (${fmtDate(addDays(c.first_week, -6))} → ${fmtDate(c.last_week)})`).join(", ");
  const kpi = h("div", {class: "panel t10-kpi"},
    h("div", {class: "t10-big"}, t.pct == null ? "–" : t.pct + " %"),
    h("div", null,
      h("p", {class: "t10-lead"}, t.pct == null ? trText("Aucun visionnage vérifiable pour l'instant.") : trText("de tes visionnages vérifiables étaient dans le Top 10 Netflix de leur semaine ({0} sur {1}).", nf(t.top), nf(t.verifiables))),
      h("div", {class: "t10-states"},
        h("span", {class: "st st-top"}, trText("{0} dans le Top 10", nf(t.top))), h("span", {class: "st st-hors"}, trText("{0} hors Top 10", nf(t.hors))),
        h("span", {class: "st st-verif", title: trText("Titre introuvable, ambigu, ou saison impossible à identifier")}, trText("{0} à vérifier (titre ou saison)", nf(t.a_verifier))),
        h("span", {class: "st st-nc", title: trText("Semaine absente de l'archive, pas encore publiée, ou pays non importé")}, trText("{0} en semaine non couverte", nf(t.non_couverte)))),
      h("p", {class: "m"}, trText("Chaque visionnage compte (un épisode = un visionnage), pas chaque titre. Les {0} visionnages à vérifier ou sans données sont écartés du pourcentage, jamais comptés « hors Top 10 ».", nf(t.ecartes)))));
  const months = Object.entries(o.months).filter(([, c]) => c.n).reverse();
  const monthTbl = h("table", {class: "t t10-months"},
    h("thead", null, h("tr", null, ...[trText("Mois"), trText("Part dans le Top 10"), "", trText("Inclus"), trText("Écartés (sans données · sans correspondance)")].map((x) => h("th", null, x)))),
    h("tbody", null, ...months.map(([ym, c]) => h("tr", {title: t10Why(c)},
      h("td", null, h("a", {href: "#/parcourir/" + ym.slice(0, 4)}, ymLabel(ym))),
      h("td", {class: "t10-barcell"}, c.pct == null ? h("span", {class: "m"}, trText("aucun vérifiable")) : h("span", {class: "bar10"}, h("i", {style: `width:${c.pct}%`}))),
      h("td", {class: "num"}, c.pct == null ? "–" : c.pct + " %"),
      h("td", {class: "num"}, `${c.top} / ${c.verifiables}`),
      h("td", {class: "num m"}, c.ecartes ? `${c.ecartes} (${c.non_couverte} · ${c.a_verifier})` : "—")))));
  const beforeList = b.before.length ? h("ul", {class: "t10-before"}, ...b.before.map((x) => h("li", null,
      h("b", null, x.title), x.season ? h("span", {class: "m"}, ` · ${x.season}`) : null, h("span", {class: "m"}, ` · ${x.country}`),
      h("div", null, trText("Vu dès le {0}, {1} semaine{2} avant son entrée dans le Top 10 (semaine {3}), où il est monté jusqu'à la {4} place.", fmtDate(x.first_view), x.weeks_before, x.weeks_before > 1 ? "s" : "", weekRange(x.entry_week), LANGUAGE === "en" ? x.best_rank : x.best_rank === 1 ? "1re" : x.best_rank + "e")),
      h("div", {class: "m"}, trText("{0} visionnage{1} avant l'entrée.", x.n_views_before, x.n_views_before > 1 ? "s" : "")))))
    : h("p", {class: "m"}, trText("Aucun titre vu avant son entrée dans le classement, d'après l'archive."));
  const undecided = b.undecided.length ? h("details", {class: "t10-und"}, h("summary", null, trText("Impossible à trancher pour {0} titre{1}", b.undecided.length, b.undecided.length > 1 ? "s" : "")),
      h("ul", null, ...b.undecided.slice(0, 40).map((u) => h("li", null, h("b", null, u.title), u.season ? ` · ${u.season}` : "", trText(" · {0} — {1} ({2} visionnage{3})", u.country, u.reason, u.n_views, u.n_views > 1 ? "s" : ""))))) : null;
  const check = o.to_check.length ? h("div", {class: "panel"}, h("h3", null, trText("Titres à vérifier ({0})", o.to_check_total)),
      h("p", {class: "m"}, trText("Rewind ne valide jamais seul une correspondance douteuse. Pour un titre traduit, ajoute une ligne dans top10_alias.json (à la racine de Rewind) : « \"Titre vu\": \"Titre du classement\" », ou null s'il n'a jamais été classé ; la page se met à jour toute seule.")),
      h("table", {class: "t"}, h("thead", null, h("tr", null, h("th", null, trText("Titre vu")), h("th", null, trText("Visionnages")), h("th", null, trText("Pourquoi")))),
        h("tbody", null, ...o.to_check.map((x) => h("tr", null, h("td", null, x.viewed), h("td", {class: "num"}, nf(x.n_views)), h("td", {class: "m"}, x.reason)))))) : null;
  return [head,
    h("p", {class: "lead"}, trText("Chaque visionnage Netflix est comparé au classement public de sa semaine (du lundi au dimanche), dans le pays où tu regardais. Classements importés : {0}. {1}", cov, o.rule)),
    kpi,
    h("div", {class: "panel"}, h("h3", null, trText("Mois par mois")), monthTbl),
    h("div", {class: "panel"}, h("h3", null, trText("Je l'ai vu avant son entrée dans le Top 10")),
      h("p", {class: "m"}, trText("On compare la semaine de ton premier visionnage à la première semaine où le film ou la saison apparaît dans l'archive publique, qui commence le {0}. Un titre déjà classé avant cette date, ou revenu plus tard, ne peut pas être daté avec certitude. Par ailleurs : {1} après {2} entrée, {3} dans ce Top 10.", fmtDate(addDays(o.countries[0].first_week, -6)), plural(b.after, trText("titre vu"), trText("titres vus")), b.after > 1 ? "leur" : "son", plural(b.never, trText("titre jamais entré"), trText("titres jamais entrés")))),
      beforeList, undecided),
    check];
}

// ------------------------------------------------------------------ Abonnements : périodes de facturation et coût par contenu
// Les montants n'arrivent ici que si le réglage abonnements.afficher_montants est actif (contrôlé par « rewind check »).
const AB = {o: null, form: null, prev: null, timer: null, mode: "contenu", msg: "", open: false, more: false, nCand: 6, find: null};
const nfx = (x, d) => x.toLocaleString(LOCALE, {minimumFractionDigits: d, maximumFractionDigits: d});
const cur = (dev) => (dev === "EUR" ? "€" : dev);
const money = (x, dev = "EUR") => x == null ? "–" : `${nfx(x, 2)} ${cur(dev)}`;
const approx = (x, dev = "EUR") => x == null ? "–" : `≈ ${x >= 10 ? nfx(Math.round(x), 0) : x >= 0.1 ? nfx(x, 2) : nfx(x, 3)} ${cur(dev)}`;
const postJSON = (url, obj) => post(url, JSON.stringify(obj)).then((r) => { if (r && r.error) throw new Error(r.error); return r; });
const SRCL = {grille: trText("estimé (grille)"), saisie: trText("saisi"), banque: trText("confirmé (banque)")};
const SVC_SRC = {netflix: "netflix", spotify: "spotify", youtube_premium: "youtube", uber_one: "uber", prime_video: "prime"};
// Mots de l'unité comptée, selon la source : [une, plusieurs, infinitif, « tu … »].
const UNITS = {spotify: [trText("écoute"), trText("écoutes"), trText("écouter"), trText("écoutes")], uber: [trText("utilisation"), trText("utilisations"), trText("utiliser"), trText("utilises")]};
const unitOf = (c) => UNITS[c.source] || [trText("visionnage"), trText("visionnages"), trText("regarder"), trText("regardes")];
const SVC_HEX = {deezer: "#7c3aed", disney_plus: "#1d4ed8", prime_video: "#0e7490", deliveroo_plus: "#0f9d8f"};
const svcHex = (k) => HEX[SVC_SRC[k]] || SVC_HEX[k] || "#5b6475";
const pts = (x) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${nfx(Math.abs(Math.round(x)), 0)}`;
const devTot = (o) => Object.entries(o || {});
const lower = (s) => s.charAt(0).toLowerCase() + s.slice(1);
const ymShort = (d) => `${ABR[+d.slice(5, 7) - 1]} ${d.slice(0, 4)}`;

// Icône d'un service : celle de la source Rewind quand elle existe, sinon une pastille à l'initiale.
function svcIcon(k, nom, size = 28) {
  if (SVC_SRC[k]) return srcIcon(SVC_SRC[k], size);
  const s = sv("svg", {viewBox: "0 0 24 24", width: size, height: size, "aria-hidden": "true", class: "sicon"});
  s.append(sv("rect", {width: 24, height: 24, rx: 6, fill: svcHex(k)}), sv("text", {x: 12, y: 16.5, "text-anchor": "middle", class: "sletter"}, (nom || "?").charAt(0).toUpperCase()));
  return s;
}

// Bulles d'aide : la même boîte que le récap du calendrier (.pop), au survol ou au focus.
// Une ligne est soit une phrase, soit une paire [libellé, valeur].
function showTip(el, title, lines) {
  hidePop();
  const kv = lines.filter(Array.isArray), txt = lines.filter((l) => l && !Array.isArray(l));
  POP = h("div", {class: "pop tip", role: "tooltip"}, title ? h("div", {class: "pop-h"}, title) : null,
    kv.length ? h("dl", {class: "tip-kv"}, kv.flatMap(([k, v]) => [h("dt", null, k), h("dd", null, v)])) : null,
    txt.length ? h("ul", {class: "tip-l"}, txt.map((l) => h("li", null, l))) : null);
  document.body.append(POP);
  const r = el.getBoundingClientRect(), pw = POP.offsetWidth, ph = POP.offsetHeight;
  let x = Math.max(8, Math.min(r.left + r.width / 2 - pw / 2, innerWidth - pw - 8)), y = r.bottom + 8;
  if (y + ph > innerHeight - 8 && r.top - ph - 8 > 0) y = r.top - ph - 8;
  POP.style.left = x + scrollX + "px"; POP.style.top = y + scrollY + "px";
}
function tipOn(el, title, lines) {
  const show = () => showTip(el, title, typeof lines === "function" ? lines() : lines);
  for (const ev of ["mouseenter", "focus", "click"]) el.addEventListener(ev, show);
  for (const ev of ["mouseleave", "blur"]) el.addEventListener(ev, hidePop);
  return el;
}
const info = (title, lines) => tipOn(h("button", {type: "button", class: "info", "aria-label": trText("Explication : ") + title}, "i"), title, lines);
const sentences = (s) => (s || "").split(/(?<=\.)\s+|\s;\s/).map((x) => x.trim()).filter(Boolean);

async function aboReload(keepForm = true) {
  AB.o = await api("/api/abonnements");
  if (!keepForm) { AB.form = null; AB.prev = null; AB.open = false; }
  hidePop(); $("view").replaceChildren(...aboNodes());
}
function aboOpen(f) {
  AB.form = f; AB.prev = null; AB.open = true; AB.msg = "";
  AB.more = !!(f.fin || f.jour || f.options.length || f.periodes.length || f.montant !== "" || f.pays !== AB.o.catalogue.pays_par_defaut || f.moyen !== "carte" || f.rythme || (f.qui_paie && f.qui_paie !== "moi"));
  aboReload().then(() => { const x = $("abo-form"); if (x) x.scrollIntoView({behavior: "smooth", block: "start"}); });
}

async function viewAbonnements() { AB.o = await api("/api/abonnements"); return aboNodes(); }

function aboNodes() {
  const o = AB.o, M = o.argent_visible, has = o.abonnements.length > 0;
  const errs = o.problemes.length ? h("div", {class: "warn"}, trText("Déclarations ignorées dans abonnements.json : "), o.problemes.join(" · ")) : null;
  const cont = has ? Object.values(o.contenus).map((c) => c.paye_par ? h("section", {class: "panel abo-c"}, svcHead(c, trText("Payé par {0} : rien à la charge de « {1} ».", c.paye_par, S.meta.vue.nom)))
    : M ? contentPanel(c, o) : contentPanelLite(c, o)) : [];
  const cards = o.abonnements.map((a) => aboCard(a, o)).filter(Boolean);
  const sw = (st, l) => h("span", null, h("i", {style: st}), trText(l));
  return [h("h1", null, has ? trText("Ce que te coûtent tes abonnements") : trText("Combien te coûte vraiment un film ?")),
    h("p", {class: "lead"}, aboLead(o)), aboBar(o), errs, AB.msg ? h("p", {class: "notice-ok", role: "status"}, AB.msg) : null,
    has ? null : aboWhy(), aboTiles(o), AB.open ? aboForm(o) : null,
    ...cont,
    cards.length ? h("section", {class: "sec"},
      h("div", {class: "row-head"}, h("h2", null, trText("Tes abonnements, hausse après hausse")),
        h("div", {class: "legend"}, sw("background:repeating-linear-gradient(45deg,#9aa3b5,#9aa3b5 2px,#fff 2px,#fff 4px)", "estimé"), sw("background:#5b6475", "confirmé"), sw("background:#d7d4cc", "inconnu"), info(trText("Estimé ou confirmé"), o.methode.fiabilite))),
      ...cards) : null,
    M ? spendPanel(o) : chargesLite(o),
    M && o.banque ? candPanel(o) : (o.banque && has && o.n_candidats ? h("p", {class: "blurb"}, trText("{0} à rapprocher : affiche les montants pour les confirmer.", plural(o.n_candidats, trText("opération bancaire"), trText("opérations bancaires")))) : null)].filter(Boolean);
}

function aboLead(o) {
  if (!o.abonnements.length) return trText("Dis à Rewind depuis quand tu es abonné : il retrouve les hausses de prix, calcule ce que tu as payé, et le répartit sur ce que tu as vraiment regardé ou écouté. Aucun export bancaire n'est nécessaire.");
  const c = o.contenus.netflix && o.contenus.netflix.n_views ? o.contenus.netflix : Object.values(o.contenus).find((x) => x.n_contenus);
  if (o.argent_visible && c && c.par_contenu != null)
    return trText("Depuis le {0}, chaque film ou saison regardé sur {1} t'a coûté en moyenne {2} ({3} par visionnage{4}).", fmtDate(c.premier), c.nom, approx(c.par_contenu, c.devise), approx(c.par_visionnage, c.devise), c.par_heure != null ? trText(", {0} par heure", approx(c.par_heure, c.devise)) : "");
  return trText("{0}. Les prélèvements sont reconstitués depuis les tarifs publics ; confirme-les ou corrige-les quand tu veux.", plural(o.abonnements.length, trText("abonnement déclaré"), trText("abonnements déclarés")));
}

// Bandeau discret : tout reste local, d'où viennent les prix, et le réglage d'affichage des montants.
function aboBar(o) {
  const M = o.argent_visible, set = (v) => async () => { await postJSON("/api/abonnements/reglage", {afficher_montants: v}); aboReload(); };
  return h("div", {class: "abo-bar"},
    h("span", {class: "abo-local"}, h("span", {"aria-hidden": "true"}, "⌂"), trText(" Saisi ici, gardé sur cette machine")),
    h("span", {class: "pill"}, trText("Tarifs indicatifs "), info(trText("Tarifs indicatifs"), [...sentences(o.tarifs_indicatifs), ...o.methode.hausse])),
    M ? (o.reglage_config ? null : h("button", {class: "ghost", onclick: set(false)}, trText("Masquer les montants")))
      : h("span", {class: "pill"}, trText("Montants masqués "), info(trText("Montants masqués"), [trText("Rewind n'affiche aucun montant tant que tu ne le demandes pas."), trText("Seuls des nombres et des pourcentages apparaissent ici."), trText("Une fois affichés, les montants restent dans cette vue : jamais dans les autres."), o.reglage_config ? trText("Réglage fixé dans config.json (abonnements.afficher_montants).") : null])),
    !M && !o.reglage_config ? h("button", {class: "primary", onclick: set(true)}, trText("Afficher les montants")) : null);
}

// Écran d'accueil sans abonnement : ce qu'on gagne à en déclarer un.
const aboWhy = () => h("div", {class: "cards abo-why"}, ...[
  [trText("Tes hausses de prix, datées"), trText("Une date de début suffit : Rewind reconstitue chaque prélèvement et chaque augmentation depuis les tarifs publics.")],
  [trText("Le prix de chaque film ou saison"), trText("Ce que tu paies est réparti sur ce que tu as regardé : tu vois ce qui a été rentabilisé, et ce qui t'a coûté cher.")],
  [trText("Les mois payés pour rien"), trText("Les périodes facturées sans un seul visionnage ressortent toutes seules.")],
].map(([t, x]) => h("div", {class: "ic still"}, h("div", {class: "ti"}, t), h("div", {class: "tx"}, x))));

// Une tuile par service : c'est le point d'entrée de la saisie (même geste que l'onglet Ajouter).
function aboTiles(o) {
  const has = o.abonnements.length > 0;
  const tiles = [...o.catalogue.services, {key: "autre", nom: trText("Autre service")}].map((s) => {
    const mine = s.key === "autre" ? null : o.abonnements.find((a) => a.service === s.key);
    const src = SVC_SRC[s.key], imp = src && S.meta.sources[src] && S.meta.sources[src].coverage.length > 0;
    const on = AB.open && AB.form && AB.form.service === s.key && (!mine || AB.form.id === mine.id);
    return h("button", {class: "abo-tile" + (on ? " on" : "") + (mine ? " ok" : ""), style: `--c:${svcHex(s.key)}`, "aria-pressed": String(on),
      onclick: () => { if (on) { AB.open = false; aboReload(); } else aboOpen(mine ? aboToForm(mine) : {...newForm(o), service: s.key}); }},
      svcIcon(s.key, s.key === "autre" ? "+" : s.nom, 32),
      h("span", null, h("b", null, s.nom),
        mine ? h("small", {class: "ok"}, trText("✓ depuis {0}", ymShort(mine.debut))) : imp ? h("small", {class: "hot"}, trText("＋ Export déjà importé")) : h("small", null, trText("＋ Ajouter"))));
  });
  return h("section", {class: "abo-add"},
    h("h3", null, has ? trText("Ajouter ou modifier un abonnement") : trText("Commence par un service : trois infos suffisent")),
    h("div", {class: "abo-tiles", role: "group", "aria-label": "Service"}, tiles));
}

// --- coût par contenu
const svcHead = (c, sub, ...right) => h("div", {class: "us-head abo-h"}, svcIcon(c.service, c.nom, 40),
  h("div", null, h("h2", null, c.nom), h("p", {class: "blurb"}, sub)), ...right);
const partTxt = (c) => c.part != null && c.part < 1 ? trText(" · {0} % du prix à la charge de « {1} »", Math.round(c.part * 100), S.meta.vue.nom) : "";
const kpi = (v, l, s, tip) => h("div", null, h("small", null, l, tip || null), h("b", null, v), s ? h("span", {class: "m"}, s) : null);

function contentPanel(c, o) {
  const dev = c.devise, isC = c.niveau === "contenu", col = svcHex(c.service);
  const [W1, Wn, verb, tu] = unitOf(c);
  const usage = SRC[c.source] ? h("a", {class: "mini-src", href: "#/usages/" + c.source}, trText("Voir l'usage →")) : null;
  if (!c.n_views) return h("section", {class: "panel abo-c"}, svcHead(c, trText("Abonnement déclaré, mais aucun visionnage importé sur ses périodes.")),
    h("p", null, trText("Ajoute ton export {0} pour savoir ce que chaque {1} t'a coûté. ", c.nom, isC ? trText("film ou saison") : W1), h("a", {class: "ext", href: "#/ajouter"}, trText("Ajouter l'export →"))));
  const mode = isC ? AB.mode : "visionnage", what = mode === "contenu" ? trText("contenu") : W1, t = c.tendance;
  const seg = isC ? h("div", {class: "seg small"}, ...[["contenu", trText("par contenu")], ["visionnage", trText("par visionnage")]].map(([k, l]) =>
    h("button", {class: AB.mode === k ? "on" : "", onclick: () => { AB.mode = k; aboReload(); }}, l))) : null;
  const kpis = h("div", {class: "sum big", style: `--c:${col}`},
    isC ? kpi(approx(c.par_contenu, dev), trText("par film ou saison"), trText("{0} contenus distincts", nf(c.n_contenus)), info(trText("Coût par contenu"), o.methode.contenu)) : null,
    kpi(approx(c.par_visionnage, dev), trText("par {0}", W1), `${nf(c.n_views)} ${Wn}`, info(trText("Coût par {0}", W1), o.methode.visionnage)),
    c.par_heure != null ? kpi(approx(c.par_heure, dev), trText("par heure"), `${nf(Math.round(c.hours))} h`, info(trText("Coût par heure"), o.methode.temps)) : null,
    kpi(money(c.total, dev), trText("payé en tout"), c.estime ? trText("en partie estimé") : trText("confirmé"), info(trText("Estimé ou confirmé"), o.methode.fiabilite)));
  const unit = isC ? trText("contenus") : Wn;
  const trend = t && t.kind && t.kind !== "court" ? h("div", {class: "abo-trend"},
      h("span", {class: "pill big " + (t.kind === "hausse" ? "down" : t.kind === "baisse" ? "up" : "flat")}, trText("Coût par {0} : {1}", isC ? trText("contenu") : W1, lower(t.text))),
      h("span", {class: "abo-eff"}, trText("tarifs "), h("b", null, trText("{0} pts", pts(t.effet_tarif)))),
      h("span", {class: "abo-eff"}, trText("consommation "), h("b", null, trText("{0} pts", pts(t.effet_conso)))),
      info(trText("D'où vient cette variation"), [[trText("Avant"), `${ymLabel(t.periode_avant[0])} – ${ymLabel(t.periode_avant[1])}`], [trText("Après"), `${ymLabel(t.periode_apres[0])} – ${ymLabel(t.periode_apres[1])}`],
        [trText("Payé par mois"), `${money(t._paye[0], dev)} → ${money(t._paye[1], dev)}`], [trText("{0} par mois", cap(unit)), `${nfx(t.contenus_avant, 1)} → ${nfx(t.contenus_apres, 1)}`], ...o.methode.tendance]),
      Math.abs(t.effet_conso) >= 0.5 ? h("p", null, trText("Tu {0} {1} ({2} → {3} {4} par mois) : chaque {5} te coûte {6}.", tu, t.effet_conso < 0 ? trText("davantage") : trText("moins"), nfx(t.contenus_avant, 1), nfx(t.contenus_apres, 1), unit, isC ? trText("contenu") : W1, t.effet_conso < 0 ? trText("moins") : trText("plus"))) : null)
    : h("p", {class: "m"}, t ? t.text : trText("Pas encore assez de recul pour une tendance."));
  const nInc = c.inconnu.reduce((s, x) => s + x.views, 0);
  const chips = h("div", {class: "tags"},
    c.n_vides ? tipOn(h("span", {class: "tag", tabindex: 0}, trText("{0} sans rien {1} · {2}", plural(c.n_vides, trText("mois payé"), trText("mois payés")), verb, approx(c.paye_vides, dev))), trText("Payé sans rien {0}", verb),
      [...c.vides.slice(0, 8).map((v) => [ymLabel(v.echeance.slice(0, 7)), money(v.montant, dev)]), c.vides.length > 8 ? trText("… et {0} autres", c.vides.length - 8) : null, o.methode.vides[0]]) : null,
    nInc ? tipOn(h("span", {class: "tag", tabindex: 0}, trText("{0} à coût inconnu", plural(nInc, W1, Wn))), trText("Coût inconnu"), [...c.inconnu.slice(0, 8).map((x) => [ymLabel(x.ym), plural(x.views, W1, Wn)]), o.methode.vides[2]]) : null,
    c.hors_couverture ? tipOn(h("span", {class: "pill", tabindex: 0}, trText("{0} hors export", plural(c.hors_couverture, trText("période payée"), trText("périodes payées")))), trText("Hors export"), [o.methode.vides[1], trText("Un export plus récent ou plus ancien les fera entrer dans le calcul.")]) : null,
    c.devises_ignorees.length ? tipOn(h("span", {class: "pill", tabindex: 0}, trText("Périodes en {0} à part", c.devises_ignorees.join(", "))), trText("Plusieurs devises"), [trText("Les devises ne sont jamais additionnées entre elles.")]) : null);
  const tops = isC ? h("div", {class: "abo-tops"},
    topList(trText("Les plus rentabilisés"), [trText("Coût par visionnage le plus bas."), trText("Au moins 2 visionnages.")], c.rentables, dev),
    topList(trText("Les plus chers par visionnage"), [trText("Coût par visionnage le plus haut."), trText("Souvent un film vu seul dans son mois.")], c.chers, dev)) : null;
  return h("section", {class: "panel abo-c"},
    svcHead(c, trText("{0} {1}{2} depuis le {3}{4}", nf(c.n_views), Wn, isC ? trText(" · {0} films ou saisons", nf(c.n_contenus)) : "", fmtDate(c.premier), partTxt(c)), usage, seg),
    kpis, costChart(c, mode, what), trend, chips, tops);
}
const topList = (title, tip, lst, dev) => h("div", null, h("h3", null, title, " ", info(title, tip)),
  h("ol", {class: "abo-top"}, ...lst.slice(0, 5).map((t) => h("li", null,
    h("span", null, h("b", null, t.label), h("small", null, `${t.genre === "film" ? trText("film") : trText("série")} · ${plural(t.views, trText("visionnage"), trText("visionnages"))} · ${approx(t.cout, dev)}${t.estime ? trText(" estimés") : ""}`)),
    h("span", {class: "abo-pv"}, approx(t.par_visionnage, dev), h("small", null, trText("le visionnage")))))));

function contentPanelLite(c, o) {
  const t = c.tendance, isC = c.niveau === "contenu", [W1, Wn, verb] = unitOf(c), unit = isC ? trText("contenus") : Wn;
  if (!c.n_views) return null;
  return h("section", {class: "panel abo-c"},
    svcHead(c, `${nf(c.n_views)} ${Wn}${isC ? trText(" · {0} films ou saisons", nf(c.n_contenus)) : ""}${c.premier ? trText(" depuis le {0}", fmtDate(c.premier)) : ""}${partTxt(c)}`),
    t && t.kind && t.kind !== "court" ? h("div", {class: "abo-trend"},
      h("span", {class: "pill big " + (t.kind === "hausse" ? "down" : t.kind === "baisse" ? "up" : "flat")}, trText("Coût par {0} : {1}", isC ? trText("contenu") : W1, lower(t.text))),
      h("span", {class: "abo-eff"}, trText("tarifs "), h("b", null, trText("{0} pts", pts(t.effet_tarif)))), h("span", {class: "abo-eff"}, trText("consommation "), h("b", null, trText("{0} pts", pts(t.effet_conso)))),
      info(trText("D'où vient cette variation"), [[trText("{0} par mois", cap(unit)), `${nfx(t.contenus_avant, 1)} → ${nfx(t.contenus_apres, 1)}`], ...o.methode.tendance])) : null,
    c.n_vides ? h("div", {class: "tags"}, h("span", {class: "tag"}, trText("{0} sans rien {1}", plural(c.n_vides, trText("mois payé"), trText("mois payés")), verb))) : null);
}

// Graduations rondes (1, 2 ou 5 × 10ⁿ), quel que soit l'ordre de grandeur : un coût par écoute se compte en centimes.
const niceStep = (max, n = 5) => { const raw = max / n, p = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / p; return (f > 5 ? 10 : f > 2 ? 5 : f > 1 ? 2 : 1) * p; };

// Courbe mensuelle (lissée sur 3 mois) du coût par contenu ou par visionnage, hausses de prix marquées.
function costChart(c, mode, what) {
  const ms = c.mois; if (ms.length < 2) return null;
  const W = 1000, H = 240, T = 18, B = 26, L = 58, R = 10, dev = c.devise;
  const tm = (ym) => t0(ym + "-15");
  const all = [...ms.map((m) => m.ym), ...c.vides.map((v) => v.echeance.slice(0, 7)), ...c.inconnu.map((x) => x.ym)].sort();
  const a = t0(all[0] + "-01"), b = t0(addDays(all[all.length - 1] + "-28", 5));
  const X = (t) => L + ((t - a) / (b - a)) * (W - L - R);
  const key = mode === "contenu" ? "par_contenu" : "par_visionnage", sk = mode === "contenu" ? "lisse_contenu" : "lisse_visionnage";
  const ymax = Math.max(1e-9, ...ms.map((m) => Math.max(m[key], m[sk]))) * 1.12;
  const Y = (v) => T + (1 - v / ymax) * (H - T - B);
  const svg = sv("svg", {viewBox: `0 0 ${W} ${H}`, width: "100%", class: "us-svg", role: "img", "aria-label": trText("Coût par {0}, mois par mois", what)});
  const step = niceStep(ymax), dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
  for (let i = 0; i * step <= ymax; i++) { const v = i * step; svg.append(sv("line", {x1: L, x2: W - R, y1: Y(v), y2: Y(v), stroke: "#eceae4"}), sv("text", {x: L - 6, y: Y(v) + 4, "text-anchor": "end"}, `${nfx(v, dec)} ${cur(dev)}`)); }
  for (let y = new Date(a).getFullYear(); y <= new Date(b).getFullYear(); y++) for (let m = 0; m < 12; m++) {
    const t = t0(iso(y, m + 1, 1)); if (t < a || t > b) continue;
    if (m === 0 || (b - a) < 800 * 864e5 && m % 3 === 0) svg.append(sv("text", {x: X(t), y: H - 8, "text-anchor": "middle"}, m === 0 ? String(y) : ABR[m]));
  }
  const col = svcHex(c.service), bw = Math.max(2, (X(a + 30 * 864e5) - X(a)) * 0.55);
  for (const m of ms) svg.append(sv("rect", {x: X(tm(m.ym)) - bw / 2, y: Y(m[key]), width: bw, height: H - B - Y(m[key]), fill: col, opacity: m.estime ? 0.13 : 0.24}));
  // aire et ligne lissées, interrompues là où un mois manque (payé sans visionnage, coût inconnu)
  let path = "", area = "", seg = [], prev = null;
  const flush = () => { if (seg.length) { const p = seg.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(""); path += p; if (seg.length > 1) area += p + `L${seg[seg.length - 1][0].toFixed(1)},${H - B}L${seg[0][0].toFixed(1)},${H - B}Z`; } seg = []; };
  for (const m of ms) { if (prev && (t0(m.ym + "-01") - t0(prev + "-01")) > 32 * 864e5) flush(); seg.push([X(tm(m.ym)), Y(m[sk])]); prev = m.ym; }
  flush();
  svg.append(sv("path", {d: area, fill: col, opacity: 0.1}), sv("path", {d: path, fill: "none", stroke: col, "stroke-width": 2.4, "vector-effect": "non-scaling-stroke", "stroke-linecap": "round"}));
  for (const v of c.vides) svg.append(sv("text", {x: X(tm(v.echeance.slice(0, 7))), y: H - B - 4, "text-anchor": "middle", class: "evm ev-pause"}, "○"));
  for (const x of c.inconnu) svg.append(sv("text", {x: X(tm(x.ym)), y: H - B - 4, "text-anchor": "middle", class: "evm ev-fin"}, "?"));
  const reps = c.reperes.filter((mk) => t0(mk.date) >= a && t0(mk.date) <= b);
  for (const mk of reps) { const x = X(t0(mk.date)); svg.append(sv("line", {x1: x, x2: x, y1: T, y2: H - B, stroke: "#b91c1c", "stroke-dasharray": "3 3", opacity: 0.55}), sv("text", {x, y: T - 4, "text-anchor": "middle", class: "evm ev-baisse"}, "▲")); }
  // survol : même bulle que les courbes d'usage
  const pts_ = [...ms.map((m) => ({ym: m.ym, m})), ...c.vides.map((v) => ({ym: v.echeance.slice(0, 7), v})), ...c.inconnu.map((x) => ({ym: x.ym, x}))];
  const tip = h("div", {class: "us-tip", hidden: true}), wrap = h("div", {class: "us-wrap"}, svg, tip);
  const cursor = sv("line", {y1: T, y2: H - B, stroke: "#1b2130", opacity: 0, "stroke-width": 1}); svg.append(cursor);
  const hit = sv("rect", {x: L, y: 0, width: W - L - R, height: H - B, fill: "transparent"}); svg.append(hit);
  hit.addEventListener("mousemove", (ev) => {
    const bb = svg.getBoundingClientRect(), t = a + ((((ev.clientX - bb.left) / bb.width) * W - L) / (W - L - R)) * (b - a);
    let p = null; for (const q of pts_) if (!p || Math.abs(tm(q.ym) - t) < Math.abs(tm(p.ym) - t)) p = q;
    if (!p) return;
    const cx = X(tm(p.ym)); cursor.setAttribute("x1", cx); cursor.setAttribute("x2", cx); cursor.setAttribute("opacity", 0.5);
    const hk = reps.filter((mk) => mk.date.slice(0, 7) === p.ym);
    tip.replaceChildren(h("b", null, ymLabel(p.ym)),
      ...(p.m ? [h("div", null, trText("{0} par {1}", approx(p.m[key], dev), what)),
          h("div", {class: "m"}, `${money(p.m.paye, dev)} ÷ ${mode === "contenu" ? plural(p.m.contenus, trText("contenu"), trText("contenus")) : nf(p.m.views) + " " + (p.m.views > 1 ? what + "s" : what)}`),
          h("div", {class: "m"}, trText("Moyenne sur 3 mois : {0}", approx(p.m[sk], dev))), p.m.estime ? h("div", {class: "m"}, trText("Montant estimé (grille)")) : null]
        : p.v ? [h("div", null, trText("{0} payés pour rien", money(p.v.montant, dev))), h("div", {class: "m"}, trText("Aucune lecture ce mois-là : hors courbe."))]
        : [h("div", null, `${nf(p.x.views)} ${p.x.views > 1 ? what + "s" : what}`), h("div", {class: "m"}, trText("Coût inconnu : hors des périodes d'abonnement connues."))]),
      ...hk.map((mk) => h("div", {class: "ut-ev ev-baisse"}, trText("▲ Hausse de prix le {0}", fmtDate(mk.date, false)))));
    tip.hidden = false;
    const wb = wrap.getBoundingClientRect(), px = ev.clientX - wb.left;
    tip.style.left = Math.min(Math.max(8, px + 14), wb.width - 230) + "px";
  });
  hit.addEventListener("mouseleave", () => { tip.hidden = true; cursor.setAttribute("opacity", 0); });
  return h("div", null, wrap, h("div", {class: "us-leg"},
    reps.length ? h("span", null, h("em", {class: "ev-baisse"}, "▲"), trText("hausse de prix")) : null,
    c.vides.length ? h("span", null, h("em", {class: "ev-pause"}, "○"), trText("mois payé pour rien")) : null,
    c.inconnu.length ? h("span", null, h("em", {class: "ev-fin"}, "?"), trText("coût inconnu")) : null,
    h("span", {class: "us-hint"}, trText("Coût par {0} · barres : chaque mois · courbe : moyenne sur 3 mois · survole pour le détail", what))));
}

// --- frise des périodes d'un abonnement (cartes et aperçu du formulaire)
function friseSvg(ps, service, uid, M, an = false) {
  const W = 1000, H = M ? 46 : 22, y0 = M ? 24 : 2, bh = 18;
  const s = t0(ps[0].du), e = t0(ps[ps.length - 1].au) + 864e5, X = (t) => ((t - s) / Math.max(1, e - s)) * W;
  const col = svcHex(service), id = "h" + uid.replace(/\W/g, "");
  const svg = sv("svg", {viewBox: `0 0 ${W} ${H}`, width: "100%", height: H, preserveAspectRatio: "none", class: "abo-frise"});
  const pat = sv("pattern", {id, width: 7, height: 7, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)"}); pat.append(sv("rect", {width: 3.5, height: 7, fill: col, opacity: 0.55}));
  const defs = sv("defs"); defs.append(pat); svg.append(defs);
  const labels = [];
  ps.forEach((p, i) => {
    const x = X(t0(p.du)), unk = p.statut === "inconnu" || (M && p.montant == null);
    const free = p.montant === 0;
    const r = sv("rect", {x, y: y0, width: Math.max(1.5, X(t0(p.au) + 864e5) - x - 1.5), height: bh, rx: 3, fill: unk ? "#d7d4cc" : free ? "#fff" : p.statut === "estime" ? `url(#${id})` : col, stroke: free ? col : null, "stroke-dasharray": free ? "4 3" : null, "vector-effect": "non-scaling-stroke"});
    tipOn(r, `${fmtDate(p.du)} → ${fmtDate(p.au)}`, [M ? [an ? trText("Par an") : trText("Par mois"), p.montant == null ? trText("inconnu") : free ? trText("offert") : money(p.montant, p.devise)] : null, [trText("Échéances"), nf(p.n)], [trText("Source"), unk ? trText("inconnue") : SRCL[p.source] || p.source],
      p.formule ? [trText("Formule"), p.formule_label || p.formule] : null, [trText("Pays"), p.pays], p.a_verifier ? trText("Tarif à vérifier : date ou valeur non confirmée par une source.") : null, ...(Array.isArray(p.notes) ? p.notes : [])].filter(Boolean));
    svg.append(r);
    if (M && p.montant != null && (i === 0 || ps[i - 1].montant !== p.montant)) labels.push(h("span", {style: `left:${Math.min(x / 10, 93)}%`}, free ? trText("offert") : money(p.montant, p.devise) + (an ? trText(" / an") : "")));
  });
  const yrs = []; for (let y = new Date(s).getFullYear() + 1; y <= new Date(e).getFullYear(); y++) yrs.push(y);
  const every = Math.ceil(yrs.length / 10);
  return h("div", {class: "abo-fr"}, labels.length ? h("div", {class: "abo-labs"}, ...labels) : null, svg,
    h("div", {class: "abo-axis"}, ...yrs.filter((_, i) => i % every === 0).map((y) => h("span", {style: `left:${X(t0(y + "-01-01")) / 10}%`}, String(y)))));
}

// --- une déclaration : sa frise, ses hausses, et la part déjà confirmée
function aboCard(a, o) {
  const M = o.argent_visible, ps = a.periodes; if (!ps.length) return null;
  const st = a.statuts, conf = st.confirme || 0, n = a.n_echeances, last = ps[ps.length - 1], col = svcHex(a.service);
  const nc = M && o.candidats ? o.candidats.filter((c) => c.abonnement === a.id).length : 0;
  const hk = M && a.hausses.length ? h("div", {class: "abo-hikes"}, ...a.hausses.map((x) => tipOn(h("span", {class: "pill", tabindex: 0}, x.apres < x.avant ? h("em", {class: "ev-hausse"}, "▼") : h("em", {class: "ev-baisse"}, "▲"), ` ${ymShort(x.date)}${x.apres === 0 ? trText(" offert") : x.pct ? ` ${x.pct > 0 ? "+" : "−"}${Math.abs(x.pct)} %` : ""}`),
      `${x.apres < x.avant ? trText("Baisse") : trText("Hausse")} du ${fmtDate(x.date)}`, [[trText("Avant"), money(x.avant, x.devise)], [trText("Après"), money(x.apres, x.devise)], ...o.methode.hausse])))
    : !M && a.n_hausses ? h("div", {class: "abo-hikes"}, h("span", {class: "pill"}, h("em", {class: "ev-baisse"}, "▲"), " " + plural(a.n_hausses, trText("hausse de prix"), trText("hausses de prix")))) : null;
  const tot = M ? devTot(a.totaux).map(([d, t]) => money(t.estime + t.confirme, d)).join(" + ") : "";
  const rel = h("div", {class: "abo-rel"},
    h("span", {class: "bar", role: "img", "aria-label": trText("{0} échéances confirmées sur {1}", conf, n)}, h("i", {style: `width:${n ? Math.max(conf ? 3 : 0, Math.round((conf / n) * 100)) : 0}%;background:${col}`})),
    h("span", null, trText("{0} sur {1}", nf(conf), plural(n, trText("échéance confirmée"), trText("échéances confirmées")))), info(trText("Estimé ou confirmé"), o.methode.fiabilite),
    nc ? h("button", {class: "abo-link", onclick: () => { const x = $("abo-cand"); if (x) x.scrollIntoView({behavior: "smooth", block: "start"}); }}, trText("{0} à valider avec ta banque ↓", nc))
      : !o.banque && conf < n ? h("a", {class: "abo-link", href: "#/ajouter"}, trText("Confirmer avec un export bancaire →")) : null,
    M && o.banque && conf < n ? h("button", {class: "abo-link", "aria-expanded": String(!!(AB.find && AB.find.id === a.id)), onclick: () => {
      AB.find = AB.find && AB.find.id === a.id ? null : {id: a.id, mois: (last.au < isoD(new Date()) ? last.au : isoD(new Date())).slice(0, 7), jour: a.jour || +a.debut.slice(8), jours: 7, win: null, sim: null, sel: new Set()};
      aboReload(); }}, trText("Je sais quand j'ai payé : chercher l'opération")) : null,
    tot ? h("span", {class: "abo-tot"}, h("b", null, tot), trText(" en tout")) : null);
  return h("div", {class: "panel abo-card"},
    h("div", {class: "us-head abo-h"}, svcIcon(a.service, a.nom_service, 36),
      h("div", null, h("b", {class: "abo-name"}, a.nom_service), a.fin ? h("span", {class: "pill"}, trText("résilié")) : null,
        h("p", {class: "blurb"}, trText("{0}{1} · depuis le {2}{3} ", a.formule_label || a.formule || trText("formule libre"), a.options.length ? " + " + a.options.join(", ") : "", fmtDate(a.debut), a.fin ? trText(" · jusqu'au {0}", fmtDate(a.fin)) : ""),
          info(trText("Détails"), [[trText("Pays de facturation"), a.pays], [trText("Paiement"), a.moyen_label], [trText("Qui paie"), a.qui_paie_txt], a.part_vue < 1 ? [trText("Part de « {0} »", S.meta.vue.nom), `${Math.round(a.part_vue * 100)} %`] : null, [trText("Prélèvement"), trText("le {0} du mois", a.jour || +a.debut.slice(8))], [trText("Échéances"), nf(n)],
            st.estime ? [trText("Estimées"), nf(st.estime)] : null, st.inconnu ? [trText("Montant inconnu"), nf(st.inconnu)] : null].filter(Boolean)))),
      M && last.montant != null && !a.fin ? h("div", {class: "abo-now"}, h("b", null, last.montant === 0 ? trText("Offert") : money(last.montant, last.devise)), h("small", null, last.montant === 0 ? trText("en ce moment") : a.rythme === "annuel" ? trText("par an") : trText("par mois"))) : null,
      h("div", {class: "pager"}, h("button", {onclick: () => aboOpen(aboToForm(a))}, trText("Modifier")),
        h("button", {class: "ghost", onclick: async () => { if (!confirm(trText("Supprimer {0} et ses rapprochements ?", a.nom_service))) return; await postJSON("/api/abonnements/supprimer", {id: a.id}); AB.msg = trText("Abonnement supprimé."); aboReload(false); }}, trText("Supprimer")))),
    friseSvg(ps, a.service, a.id, M, a.rythme === "annuel"), hk, rel, aboFinder(a, o),
    a.messages.length ? h("div", {class: "warn"}, a.messages.join(" · ")) : null,
    a.a_verifier ? h("p", {class: "m"}, trText("Certains tarifs sont « à vérifier » : survole la frise pour voir lesquels.")) : null);
}

// --- « Je sais quand j'ai payé » : voir ce qui est sorti du compte autour d'une date, reconnaître le prélèvement,
// puis repérer les opérations au même libellé les autres mois. Rien n'est confirmé sans un clic.
function aboFinder(a, o) {
  const F = AB.find; if (!F || F.id !== a.id) return null;
  const call = async (body) => { try { notice(""); return await postJSON("/api/abonnements/chercher", {abonnement: a.id, ...body}); } catch (e) { notice(trText("Impossible : ") + e.message); return null; } };
  const decide = (x) => postJSON("/api/abonnements/decision", {abonnement: a.id, echeance: x.echeance, operation: x.operation, decision: "confirme"});
  const search = async () => {
    if (!/^\d{4}-\d{2}$/.test(F.mois)) return notice(trText("Choisis un mois."));
    const [y, m] = F.mois.split("-").map(Number), j = Math.max(1, Math.min(+F.jour || 1, dim(y, m)));
    const r = await call({date: iso(y, m, j), jours: F.jours}); if (r) { F.win = r; F.sim = null; aboReload(); }
  };
  const pick = (x) => async () => {
    try { await decide(x); } catch (e) { return notice(trText("Impossible : ") + e.message); }
    const r = await call({operation: x.operation});
    F.win = null; F.sim = r || {operations: [], reference: x, n_sans: 0}; F.sel = new Set(); aboReload();
  };
  const row = (x, right) => h(right.tagName === "INPUT" ? "label" : "div", {class: "ev abo-cd" + (x.ambigu ? " amb" : ""), style: `--c:${svcHex(a.service)}`},
    h("div", {class: "t"}, fmtDate(x.date), x.ecart_jours ? h("div", null, `${x.ecart_jours > 0 ? "+" : ""}${x.ecart_jours} j`) : null),
    h("div", null, h("div", {class: "ti"}, money(x.montant, x.devise), x.meme_montant ? h("span", {class: "badge"}, trText("montant attendu")) : null),
      h("div", {class: "su"}, x.libelle), x.ambigu ? h("span", {class: "badge o"}, trText("plusieurs opérations proches : vérifie")) : null,
      x.confirme_pour ? h("span", {class: "badge g"}, trText("déjà confirmé pour {0}", x.confirme_pour)) : null),
    h("div", {class: "abo-act"}, right));
  const step1 = h("div", {class: "abo-find-row"},
    h("label", null, trText("Un mois où tu es sûr d'avoir payé "), h("input", {type: "month", value: F.mois, onchange: (e) => { F.mois = e.target.value; }})),
    h("label", null, trText("vers le "), h("input", {type: "number", min: 1, max: 31, value: F.jour, onchange: (e) => { F.jour = +e.target.value || 1; }})),
    h("label", null, trText("à "), h("select", {onchange: (e) => { F.jours = +e.target.value; }}, ...[3, 7, 15].map((n) => h("option", {value: n, selected: F.jours === n}, trText("± {0} jours", n))))),
    h("button", {class: "primary", onclick: search}, trText("Voir ce qui est sorti du compte")),
    info(trText("Chercher autour d'une date"), [trText("Rewind liste toutes les sorties d'argent autour de cette date, quel que soit leur libellé."), trText("Tu reconnais le prélèvement : il est confirmé pour cette échéance."), trText("Rewind repère ensuite les opérations au même libellé les autres mois ; tu choisis lesquelles confirmer."), trText("Virements internes et remboursements ne sont jamais listés.")]));
  let body = null;
  if (F.win) {
    const ops = F.win.operations;
    body = ops.length ? h("div", null, h("p", {class: "m"}, trText("{0} d'argent autour du {1}, les plus proches d'abord. Laquelle est {2} ?", plural(ops.length, trText("sortie"), trText("sorties")), fmtDate(F.win.date), a.nom_service)),
        h("div", {class: "abo-cands"}, ...ops.map((x) => row(x, x.confirme_pour ? h("span", {class: "m"}, trText("déjà pris")) : h("button", {onclick: pick(x)}, trText("C'est celle-ci"))))))
      : h("p", {class: "m"}, F.win.mois_couvert ? trText("Aucune sortie d'argent autour de cette date. Essaie une fenêtre plus large ou un autre jour.") : trText("Ton export bancaire ne couvre pas ce mois-là : choisis un mois couvert, ou ajoute un export plus ancien."));
  } else if (F.sim) {
    const ops = F.sim.operations, btn = h("button", {class: "primary", disabled: true});
    const upd = () => { btn.disabled = !F.sel.size; btn.textContent = F.sel.size ? trText("Confirmer {0}", plural(F.sel.size, trText("prélèvement"), trText("prélèvements"))) : trText("Coche ceux qui sont bons"); };
    const boxes = [];
    const confirmSel = async () => {
      const lst = ops.filter((x) => F.sel.has(x.operation)); btn.disabled = true;
      try { for (const x of lst) await decide(x); } catch (e) { notice(trText("Impossible : ") + e.message); }
      AB.find = null; AB.msg = trText("{0} pour {1} : ces échéances ne sont plus des estimations.", plural(lst.length + 1, trText("prélèvement confirmé"), trText("prélèvements confirmés")), a.nom_service); aboReload();
    };
    upd(); btn.addEventListener("click", confirmSel);
    body = h("div", null,
      h("p", {class: "notice-ok"}, trText("Confirmé : {0} le {1} ({2}).", money(F.sim.reference.montant, F.sim.reference.devise), fmtDate(F.sim.reference.date), F.sim.reference.libelle)),
      ops.length ? h("div", null,
          h("div", {class: "abo-find-row"}, h("b", null, trText("{0} au même libellé", plural(ops.length, trText("autre opération"), trText("autres opérations")))),
            h("button", {class: "abo-link", onclick: () => { const all = F.sel.size < ops.length; F.sel = new Set(all ? ops.map((x) => x.operation) : []); boxes.forEach((b) => { b.checked = all; }); upd(); }}, trText("Tout cocher / décocher")),
            F.sim.n_sans ? h("span", {class: "m"}, trText("{0} sans opération trouvée (souvent hors de ton export bancaire)", plural(F.sim.n_sans, trText("échéance"), trText("échéances")))) : null),
          h("div", {class: "abo-cands"}, ...ops.map((x) => { const b = h("input", {type: "checkbox", "aria-label": trText("Confirmer l'opération du {0}", fmtDate(x.date)), onchange: (e) => { e.target.checked ? F.sel.add(x.operation) : F.sel.delete(x.operation); upd(); }}); boxes.push(b); return row(x, b); })),
          h("div", {class: "abo-find-row"}, btn, h("button", {class: "ghost", onclick: () => { AB.find = null; aboReload(); }}, trText("Terminer sans confirmer les autres"))))
        : h("p", {class: "m"}, trText("Aucune autre opération au même libellé sur les échéances restantes. "), h("button", {class: "abo-link", onclick: () => { F.sim = null; aboReload(); }}, trText("Chercher un autre mois"))));
  }
  return h("div", {class: "abo-find"}, step1, body);
}

// --- dépenses par an et part des charges
function spendPanel(o) {
  if (!o.par_an || !o.par_an.length) return null;
  const devs = devTot(o.total), tips = info(trText("Dépenses d'abonnement"), [...o.methode.fiabilite, devs.length > 1 ? trText("Plusieurs devises : jamais additionnées entre elles.") : null]);
  const mx = {}; for (const y of o.par_an) for (const [d, x] of Object.entries(y.devises)) mx[d] = Math.max(mx[d] || 0, x.confirme + x.estime);
  const rows = o.par_an.flatMap((y) => Object.entries(y.devises).map(([d, x]) => h("tr", null, h("td", null, y.annee),
    h("td", null, h("span", {class: "ybar abo-ybar"}, h("i", {style: `width:${(x.confirme / mx[d]) * 100}%;background:var(--ink)`}), h("i", {style: `width:${(x.estime / mx[d]) * 100}%;background:#b9b6ac`})), h("b", null, money(x.confirme + x.estime, d))),
    h("td", {class: "num"}, money((x.confirme + x.estime) / x.n_mois, d)), h("td", {class: "num m"}, x.confirme ? money(x.confirme, d) : "–"))));
  const lastY = o.par_an[o.par_an.length - 1], pc = o.part_charges;
  return h("section", {class: "panel"}, h("div", {class: "row-head"}, h("h3", null, trText("Ce que tu as payé, année par année "), tips),
      h("div", {class: "legend"}, h("span", null, h("i", {style: "background:#b9b6ac"}), trText("estimé")), h("span", null, h("i", {style: "background:var(--ink)"}), trText("confirmé")))),
    h("div", {class: "sum big", style: "--c:var(--ink)"},
      ...devs.map(([d, t]) => kpi(money(t.estime + t.confirme, d), trText("depuis le début"), trText("dont {0} confirmés", money(t.confirme, d)))),
      ...Object.entries(lastY.devises).map(([d, x]) => kpi(money((x.confirme + x.estime) / x.n_mois, d), trText("par mois en {0}", lastY.annee), plural(o.abonnements.length, trText("abonnement déclaré"), trText("abonnements déclarés")))),
      pc ? kpi(`≈ ${pct1(pc.part)}`, trText("de tes charges fixes"), trText("sur {0}", plural(pc.n_mois, trText("mois bancaire complet"), trText("mois bancaires complets"))), info(trText("Part des charges fixes"), sentences(pc.note))) : null),
    h("table", {class: "t yr"}, h("thead", null, h("tr", null, h("th", null, trText("Année")), h("th", null, trText("Total")), h("th", {class: "num"}, trText("Par mois")), h("th", {class: "num"}, trText("Dont confirmé")))), h("tbody", null, ...rows)));
}
const chargesLite = (o) => o.part_charges ? h("section", {class: "panel"}, h("div", {class: "sum big", style: "--c:var(--ink)"},
  kpi(`≈ ${pct1(o.part_charges.part)}`, trText("de tes charges fixes"), trText("sur {0}", plural(o.part_charges.n_mois, trText("mois bancaire complet"), trText("mois bancaires complets"))), info(trText("Part des charges fixes"), sentences(o.part_charges.note))))) : null;

// --- candidats bancaires : à confirmer, jamais validés seuls
function candPanel(o) {
  if (!o.abonnements.length) return null;
  const byId = Object.fromEntries(o.abonnements.map((a) => [a.id, a]));
  const lst = o.candidats.slice(0, AB.nCand);
  const act = (c, decision) => async () => { try { await postJSON("/api/abonnements/decision", {abonnement: c.abonnement, echeance: c.echeance, operation: c.operation, decision}); AB.msg = decision === "confirme" ? trText("Prélèvement confirmé : cette échéance n'est plus une estimation.") : trText("Opération écartée pour cet abonnement."); aboReload(); } catch (e) { notice(trText("Impossible : ") + e.message); } };
  return h("section", {class: "panel", id: "abo-cand"},
    h("div", {class: "row-head"}, h("h3", null, trText("Retrouvés dans ta banque : {0} ", plural(o.n_candidats, trText("prélèvement à valider"), trText("prélèvements à valider"))), info(trText("Rapprochement bancaire"), o.methode.banque)),
      h("span", {class: "blurb"}, trText("Un clic par prélèvement que tu reconnais : l'estimation devient un montant sûr."))),
    lst.length ? h("div", {class: "abo-cands"}, ...lst.map((c) => { const a = byId[c.abonnement] || {};
        return h("div", {class: "ev abo-cd" + (c.ambigu ? " amb" : ""), style: `--c:${svcHex(a.service)}`},
          h("div", {class: "t"}, fmtDate(c.date), c.ecart_jours ? h("div", null, `${c.ecart_jours > 0 ? "+" : ""}${c.ecart_jours} j`) : null),
          h("div", null, h("div", {class: "ti"}, a.nom_service || c.abonnement, " · ", money(c.montant, c.devise)),
            h("div", {class: "su"}, c.libelle, " ", info(trText("Pourquoi cette opération"), [[trText("Échéance"), fmtDate(c.echeance)], [trText("Attendu"), c.attendu != null ? money(c.attendu, c.devise) : trText("inconnu")], [trText("Trouvé"), money(c.montant, c.devise)], ...c.raisons.map(cap)])),
            c.ambigu ? h("span", {class: "badge o"}, trText("ambigu : plusieurs opérations possibles")) : null),
          h("div", {class: "abo-act"}, h("button", {onclick: act(c, "confirme")}, trText("C'est bien ça")), h("button", {class: "ghost", onclick: act(c, "rejete")}, trText("Écarter")))); }))
      : h("p", {class: "m"}, trText("Rien à valider pour l'instant.")),
    o.candidats.length > lst.length ? h("button", {class: "more-btn", onclick: () => { AB.nCand += 30; aboReload(); }}, trText("Afficher plus ({0} sur {1})", lst.length, nf(o.n_candidats))) : null);
}

// --- formulaire : utilisable sans aucun export bancaire, aperçu en direct
const aboToForm = (a) => ({id: a.id, service: a.service, nom: a.nom || "", formule: a.formule || "", options: [...a.options], pays: a.pays, debut: a.debut, fin: a.fin || "", jour: a.jour || "", rythme: a.rythme_saisi || "", moyen: a.moyen, montant: a.montant_saisi ?? "", devise: a.devise_saisie || "", periodes: a.periodes_saisies.map((p) => ({...p})), qui_paie: a.qui_paie || "moi", partage: [...(a.partage || [])]});
const newForm = (o) => ({service: "netflix", nom: "", formule: "", options: [], pays: o.catalogue.pays_par_defaut, debut: "", fin: "", jour: "", rythme: "", moyen: "carte", montant: "", devise: "", periodes: [], qui_paie: "moi", partage: []});

function aboForm(o) {
  const M = o.argent_visible, cat = o.catalogue, f = AB.form || (AB.form = newForm(o));
  const svc = cat.services.find((s) => s.key === f.service), grid = svc && svc.pays[f.pays];
  const nom = svc ? svc.nom : f.nom || trText("ce service"), paysNom = (cat.pays.find((p) => p.code === f.pays) || {}).nom || f.pays;
  if (grid && f.formule === "" && !f.id && grid.formules.length) f.formule = (grid.formules.find((x) => !x.retiree) || grid.formules[0]).nom;
  const upd = (k, v) => { f[k] = v; if (k === "pays") { f.formule = ""; f.options = []; } schedule(); if (["pays", "formule", "rythme", "qui_paie"].includes(k)) aboReload(); };
  const field = (label, input, tip, hint) => h("label", {class: "abo-f"}, h("span", null, label, tip ? info(label, tip) : null), input, hint ? h("small", null, hint) : null);
  const sel = (k, opts) => h("select", {onchange: (e) => upd(k, e.target.value)}, ...opts.map(([v, l]) => h("option", {value: v, selected: f[k] === v}, l)));
  const inp = (k, type, attrs = {}) => h("input", {type, value: f[k] ?? "", ...attrs, oninput: (e) => { f[k] = e.target.value; schedule(); }});
  const paysOpts = cat.pays.filter((p) => p.grille || p.code === f.pays || ["FR", "BE", "CH", "DE", "IT", "GB", "US", "CA"].includes(p.code))
    .map((p) => [p.code, `${p.nom}${svc && !svc.pays[p.code] ? trText(" — pas de tarif indicatif") : ""}`]);
  const formules = grid ? grid.formules.map((x) => [x.nom, `${x.nom_label || x.nom}${x.retiree ? trText(" (retirée)") : ""}${M && x.prix_actuel != null ? ` — ${x.prix_actuel === 0 ? trText("offert") : money(x.prix_actuel, grid.devise) + (x.rythme === "annuel" ? trText(" / an") : "")}` : ""}`]) : [];
  const gf = grid && grid.formules.find((x) => x.nom === f.formule), annuel = f.rythme ? f.rythme === "annuel" : !!(gf && gf.rythme === "annuel");
  const noGrid = !grid, needAmount = M && noGrid;
  const amount = M ? field(annuel ? trText("Montant annuel") : trText("Montant mensuel"), inp("montant", "text", {inputmode: "decimal", placeholder: grid ? trText("comme la grille") : "ex. 9,99"}),
    grid ? [trText("Laisse vide pour suivre les tarifs publics et leurs hausses."), trText("Renseigne-le si tu paies un autre prix : il remplace la grille sur toute la durée."), trText("Mets 0 si l'abonnement t'est offert (inclus avec un autre, par exemple)."), trText("Une réduction temporaire ? Ajoute plutôt une correction ci-dessous.")] : [trText("Aucun tarif indicatif pour ce service : c'est ton montant qui compte.")]) : null;
  const per = h("div", {class: "abo-per"}, h("b", null, trText("Corrections "), info(trText("Corrections et changements"), [trText("Une période saisie prime sur la grille."), trText("Prix réduit ou différent : une promotion, un tarif négocié."), trText("Offert ou inclus ailleurs : l'abonnement court, mais tu ne paies rien (essai, inclus avec Amazon Prime…)."), trText("Changement de formule : la grille de la nouvelle formule s'applique."), trText("Pause : pas d'abonnement sur la période, donc aucune échéance.")])),
    ...f.periodes.map((p, i) => h("div", {class: "abo-prow"}, `Du ${fmtDate(p.du)}${p.au ? ` au ${fmtDate(p.au)}` : trText(" (sans fin)")} : `,
      p.pause ? trText("pause") : p.formule ? trText("formule « {0} »", p.formule_label || grid?.formules.find(x => x.nom === p.formule)?.nom_label || p.formule) : +p.montant === 0 && p.montant !== "" && p.montant != null ? trText("offert{0}", p.motif ? ` (${p.motif})` : "") : p.montant != null ? (M ? `${money(+String(p.montant).replace(",", "."), p.devise || grid?.devise || "EUR")}${p.motif ? ` (${p.motif})` : ""}` : trText("montant saisi")) : p.pays ? trText("pays {0}", p.pays) : "—",
      h("button", {class: "ghost", onclick: () => { f.periodes.splice(i, 1); schedule(); aboReload(); }}, trText("retirer")))),
    perAdder(f, grid, M));
  const more = h("details", {class: "abo-more", open: AB.more, ontoggle: (e) => { AB.more = e.target.open; }},
    h("summary", null, trText("Affiner "), h("span", {class: "m"}, trText("facultatif : résiliation, jour de prélèvement, options, pays, corrections"))),
    h("div", {class: "abo-grid"},
      field(trText("Fin (résiliation)"), inp("fin", "date"), [trText("Laisse vide si tu es toujours abonné."), trText("Aucun prélèvement n'est compté à partir de cette date.")]),
      field(trText("Jour de prélèvement"), inp("jour", "number", {min: 1, max: 31, placeholder: f.debut ? String(+f.debut.slice(8)) : trText("jour du début")}), [trText("Par défaut : le jour de la date de début."), trText("Sert aussi à retrouver le prélèvement dans ta banque (± 3 jours).")]),
      field(trText("Facturation"), sel("rythme", [["", gf ? trText("selon la formule ({0})", gf.rythme === "annuel" ? trText("une fois par an") : trText("chaque mois")) : trText("chaque mois")], ["mensuel", trText("chaque mois")], ["annuel", trText("une fois par an")]]), [trText("Annuel : une seule échéance par an, à la date anniversaire."), trText("Le montant saisi est alors le montant payé pour l'année.")]),
      PERS().length > 1 ? field(trText("Qui paie ?"), sel("qui_paie", [...PERS().map((p) => [p.id, p.nom]), ["foyer", trText("le foyer, à parts égales")]]), [trText("Une personne paie tout : l'abonnement ne coûte rien aux autres."), trText("Le foyer : le prix est partagé à parts égales."), trText("Le coût par contenu de chaque vue (« Vue de ») suit cette part, et ne compte que ses propres visionnages.")]) : null,
      PERS().length > 2 && f.qui_paie === "foyer" ? h("fieldset", {class: "abo-f"}, h("span", null, trText("Partagé entre")), ...PERS().map((p) => h("label", {class: "abo-chk"}, h("input", {type: "checkbox", checked: !f.partage.length || f.partage.includes(p.id), onchange: (x) => { const all = f.partage.length ? f.partage : PERS().map((q) => q.id); f.partage = x.target.checked ? [...new Set([...all, p.id])] : all.filter((q) => q !== p.id); if (f.partage.length === PERS().length) f.partage = []; schedule(); }}), p.nom))) : null,
      field(trText("Moyen de paiement"), sel("moyen", Object.entries(cat.moyens)), [trText("Sert à reconnaître le libellé bancaire : un abonnement payé via PayPal n'affiche pas le nom du service.")]),
      field(trText("Pays de facturation"), sel("pays", paysOpts), [trText("Les prix et les dates de hausse dépendent du pays."), trText("Rewind n'emprunte jamais les tarifs d'un autre pays.")]),
      grid && grid.options.length ? h("fieldset", {class: "abo-f"}, h("span", null, "Options"), ...grid.options.map((op) => h("label", {class: "abo-chk"}, h("input", {type: "checkbox", checked: f.options.includes(op.key), onchange: (e) => { f.options = e.target.checked ? [...f.options, op.key] : f.options.filter((x) => x !== op.key); schedule(); }}), op.nom))) : null,
      needAmount ? null : amount,
      M && (noGrid || f.montant) ? field(trText("Devise"), inp("devise", "text", {maxlength: 3, placeholder: (cat.pays.find((p) => p.code === f.pays) || {}).devise || "EUR"})) : null),
    per);
  const save = async () => {
    try {
      const p = AB.prev && !AB.prev.error ? AB.prev : null, nh = p ? (M ? p.hausses.length : p.n_hausses) : 0;
      await postJSON("/api/abonnements/enregistrer", formBody(f, M));
      AB.msg = `${cap(nom)} ${f.id ? trText("mis à jour") : trText("ajouté")}${p ? ` : ${plural(p.n_echeances, trText("prélèvement reconstitué"), trText("prélèvements reconstitués"))}${nh ? `, ${plural(nh, trText("changement de prix"), trText("changements de prix"))}` : ""}.` : "."}`;
      aboReload(false); window.scrollTo({top: 0, behavior: "smooth"});
    } catch (e) { AB.prev = {error: e.message}; aboReload(); }
  };
  const box = h("section", {class: "panel abo-form", id: "abo-form", style: `--c:${svcHex(f.service)}`},
    h("div", {class: "us-head abo-h"}, svcIcon(f.service, svc ? svc.nom : "+", 36),
      h("div", null, h("h2", null, f.id ? trText("Modifier {0}", nom) : svc ? trText("{0} : depuis quand ?", nom) : trText("Un autre abonnement")),
        h("p", {class: "blurb"}, grid ? trText("La formule et la date suffisent : Rewind retrouve les prix et leurs hausses.") : trText("Pas de tarif public ici : indique ce que tu paies, Rewind fait le reste."))),
      h("button", {class: "ghost", onclick: () => { AB.open = false; AB.form = null; AB.prev = null; aboReload(); }}, trText("Fermer"))),
    noGrid && svc ? h("div", {class: "warn"}, trText("Pas de tarif indicatif pour le pays « {0} » pour {1} : Rewind n'emprunte jamais les prix d'un autre pays.{2}", paysNom, nom, M ? trText(" Saisis ton montant.") : "")) : null,
    h("div", {class: "abo-grid main"},
      !svc ? field(trText("Nom du service"), inp("nom", "text", {maxlength: 60, placeholder: trText("ex. Canal+")})) : null,
      grid ? field(trText("Formule"), sel("formule", formules), [trText("Celle que tu as aujourd'hui, ou la dernière avant de résilier."), trText("Tu as changé de formule en route ? Ajoute une correction dans « Affiner ».")]) : field(trText("Formule"), inp("formule", "text", {maxlength: 60, placeholder: trText("facultatif")})),
      field(trText("Abonné depuis le"), inp("debut", "date", {required: true}), null, trText("Une date approximative suffit : tu pourras corriger.")),
      needAmount ? amount : null),
    h("div", {class: "abo-prev", "aria-live": "polite"}, ...prevKids(M)),
    more,
    h("div", {class: "pager"},
      h("button", {class: "primary", id: "abo-save", disabled: !f.debut, onclick: save}, f.id ? trText("Enregistrer") : trText("Ajouter {0}", nom)),
      h("span", {class: "abo-local"}, h("span", {"aria-hidden": "true"}, "⌂"), trText(" Enregistré dans abonnements.json, sur cette machine"))));
  if (f.debut && !AB.prev) schedule(0);
  return box;
}

function perAdder(f, grid, M) {
  const st = {type: M ? "montant" : "formule", du: "", au: "", v: "", motif: ""};
  const vIn = h("span", {class: "abo-prow"});
  const motif = (ph) => h("input", {type: "text", maxlength: 60, placeholder: ph, "aria-label": trText("Motif"), class: "abo-motif", oninput: (e) => { st.motif = e.target.value; }});
  const drawV = () => vIn.replaceChildren(...(st.type === "montant" ? [h("input", {type: "text", inputmode: "decimal", placeholder: trText("montant payé"), "aria-label": trText("Montant"), oninput: (e) => { st.v = e.target.value; }}), motif(trText("motif (facultatif) : promotion…"))]
    : st.type === "offert" ? [motif(trText("motif : inclus avec Amazon Prime, essai…"))]
    : st.type === "formule" ? [grid ? h("select", {"aria-label": trText("Formule"), onchange: (e) => { st.v = e.target.value; }}, h("option", {value: ""}, trText("formule…")), ...grid.formules.map((x) => h("option", {value: x.nom}, x.nom_label || x.nom))) : h("input", {type: "text", placeholder: trText("formule"), "aria-label": trText("Formule"), oninput: (e) => { st.v = e.target.value; }})] : []));
  drawV();
  return h("div", {class: "abo-prow add"},
    h("select", {"aria-label": trText("Type de correction"), onchange: (e) => { st.type = e.target.value; st.v = ""; st.motif = ""; drawV(); }}, ...[M ? ["montant", trText("prix réduit ou différent")] : null, M ? ["offert", trText("offert ou inclus ailleurs")] : null, ["formule", trText("changement de formule")], ["pause", "pause"]].filter(Boolean).map(([v, l]) => h("option", {value: v}, l))),
    h("label", null, " du ", h("input", {type: "date", oninput: (e) => { st.du = e.target.value; }})), h("label", null, " au ", h("input", {type: "date", oninput: (e) => { st.au = e.target.value; }})), vIn,
    h("button", {onclick: () => {
      if (!st.du) return notice(trText("Indique la date de début de la période."));
      const p = {du: st.du, source: "saisie"}; if (st.au) p.au = st.au;
      if (st.type === "pause") p.pause = true;
      else if (st.type === "formule") { if (!st.v) return notice(trText("Choisis une formule.")); p.formule = st.v; }
      else if (st.type === "offert") { p.montant = 0; if (st.motif.trim()) p.motif = st.motif.trim(); }
      else { if (!st.v) return notice(trText("Indique un montant.")); p.montant = st.v; if (st.motif.trim()) p.motif = st.motif.trim(); }
      notice(""); f.periodes.push(p); schedule(); aboReload();
    }}, trText("Ajouter la correction")));
}

const formBody = (f, M) => { const b = {...f}; for (const k of ["nom", "fin", "jour", "formule", "rythme"]) if (b[k] === "") delete b[k]; if (b.qui_paie === "moi") delete b.qui_paie; if (!b.partage || !b.partage.length || b.qui_paie !== "foyer") delete b.partage; if (!M) { delete b.montant; delete b.devise; delete b.periodes; } else { if (b.montant === "") b.montant = null; if (b.devise === "") delete b.devise; } return b; };
function schedule(ms = 300) {
  clearTimeout(AB.timer);
  const sb = $("abo-save"); if (sb && AB.form) sb.disabled = !AB.form.debut;
  AB.timer = setTimeout(async () => {
    const f = AB.form; if (!f || !f.debut) return;
    try { AB.prev = await postJSON("/api/abonnements/apercu", formBody(f, AB.o.argent_visible)); } catch (e) { AB.prev = {error: e.message}; }
    const box = document.querySelector(".abo-prev"); if (box) { hidePop(); box.replaceChildren(...prevKids(AB.o.argent_visible)); }
  }, ms);
}

// Aperçu en direct : ce que la saisie « rapporte » tout de suite (total, hausses, frise).
function prevKids(M) {
  const p = AB.prev, f = AB.form;
  if (!p) return [h("p", {class: "abo-tease"}, f && f.debut ? trText("Calcul…") : trText("Indique la date : tu vois aussitôt ce que tu as payé, hausse après hausse."))];
  if (p.error) return [h("p", {class: "warn"}, p.error)];
  const ps = p.periodes;
  if (!ps.length) return [h("p", {class: "abo-tease"}, trText("Aucun prélèvement avant aujourd'hui avec cette date.")), p.messages.length ? h("div", {class: "warn"}, p.messages.join(" · ")) : null].filter(Boolean);
  const nh = M ? p.hausses.length : p.n_hausses, tot = M ? devTot(p.totaux).filter(([, t]) => t.estime + t.confirme > 0) : [];
  return [h("div", {class: "abo-pay"},
      h("b", null, tot.length ? tot.map(([d, t]) => approx(t.estime + t.confirme, d)).join(" + ") : plural(p.n_echeances, trText("prélèvement"), trText("prélèvements"))),
      h("span", null, tot.length ? trText("payés depuis le {0}", fmtDate(p.debut)) : trText("depuis le {0}", fmtDate(p.debut))),
      h("span", {class: "m"}, `${tot.length ? plural(p.n_echeances, trText("prélèvement"), trText("prélèvements")) + " · " : ""}${nh ? plural(nh, trText("changement de prix"), trText("changements de prix")) : trText("prix inchangé")}`)),
    friseSvg(ps, p.service, "apercu", M, p.rythme === "annuel"),
    M && p.hausses.length ? h("div", {class: "abo-hikes"}, ...p.hausses.map((x) => h("span", {class: "pill"}, x.apres < x.avant ? h("em", {class: "ev-hausse"}, "▼") : h("em", {class: "ev-baisse"}, "▲"), ` ${ymShort(x.date)} : ${x.avant === 0 ? trText("offert") : money(x.avant, x.devise)} → ${x.apres === 0 ? trText("offert") : money(x.apres, x.devise)}`))) : null,
    p.messages.length ? h("div", {class: "warn"}, p.messages.join(" · ")) : null].filter(Boolean);
}

function fillVue() {
  const ps = S.meta.personnes || [], v = S.meta.vue || {id: "moi"}, sel = $("vue");
  if (VUE() !== v.id) localStorage.setItem("rewind.vue", v.id);          // personne supprimée entre-temps : retour à « Moi »
  $("vue-w").hidden = ps.length < 2;
  sel.replaceChildren(...ps.map((p) => h("option", {value: p.id, selected: p.id === v.id}, p.nom)), h("option", {value: "foyer", selected: v.id === "foyer"}, trText("Tout le foyer")));
  const n = Object.values(v.masques || {}).reduce((a, b) => a + b, 0);
  $("vue-w").title = n ? trText("{0} visionnages ou écoutes d'autres personnes masqués dans cette vue", nf(n)) : "";
}
async function reloadAll() {
  S.t10 = null; S.usage = null; AB.o = null;
  [S.meta, S.frise, S.home] = await Promise.all([api("/api/meta"), api("/api/frise"), api("/api/home")]);
  renderHyp(); fillVue(); markEmpty(); await route();
}

async function init() {
  applyLanguage();
  $("language").addEventListener("change", (event) => {
    if (A.busy) {
      event.target.value = LANGUAGE;
      return;
    }
    const next = event.target.value;
    if (AB.form && !confirm(LANGUAGE === "en" ? "Reload the page? Unsaved subscription edits will be lost." : "Recharger la page ? Les modifications d’abonnement non enregistrées seront perdues.")) {
      event.target.value = LANGUAGE;
      return;
    }
    location.href = localizedUrl(location.href, next);
  });
  [S.meta, S.frise, S.home] = await Promise.all([api("/api/meta"), api("/api/frise"), api("/api/home")]);
  renderHyp(); fillVue(); markEmpty(); demoBanner();
  $("vue").addEventListener("change", (x) => { localStorage.setItem("rewind.vue", x.target.value); reloadAll(); });
  $("tab-top10").hidden = !T10();
  $("date").addEventListener("change", (e) => { if (e.target.value) location.hash = dayHref(e.target.value); });
  $("btn-hyp").onclick = () => $("hyp").showModal();
  $("btn-random").onclick = async () => { const r = await api("/api/random" + (S.day ? "?date=" + S.day.date : "")); if (r.date) location.hash = dayHref(r.date); };
  initSearch();
  window.addEventListener("hashchange", route);
  route();
}
init().catch((e) => notice(trText("Erreur : ") + e.message));
