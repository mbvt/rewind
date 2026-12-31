"use strict";
// Local interface messages only; never translate imported user content.
const REWIND_EN = {
  "Dépenses": "Spending",
  "À découvrir": "Discover",
  "Parcourir": "Browse",
  "Usages": "Usage",
  "Abonnements": "Subscriptions",
  "Ajouter des données": "Add data",
  "Rewind, accueil": "Rewind, home",
  "Vues": "Views",
  "Ouvre une journée où au moins trois sources se recoupent": "Open a day where at least three sources overlap",
  "Surprends-moi": "Surprise me",
  "Série, film, artiste, morceau…": "Series, film, artist, track…",
  "Rechercher un titre ou un artiste": "Search for a title or artist",
  "Aller au": "Go to",
  "Aller à une date": "Go to a date",
  "Vue de": "View for",
  "Afficher les données de": "Show data for",
  "Hypothèses & couverture": "Assumptions & coverage",
  "Qui regarde ?": "Who's watching?",
  "local · privé": "local · private",
  "Fermer": "Close",
  "Langue": "Language",
  "réponse ": "response ",
  "Temps passé : ": "Time spent: ",
  "Ouvrir la journée →": "Open day →",
  "{0} journées en mémoire": "{0} days in memory",
  "Du {0} au {1}. {2} d'entre elles sont racontées par au moins trois sources à la fois : ce sont les plus intéressantes à rouvrir. Voici par où commencer.": "From {0} to {1}. {2} of these days contain data from at least three sources: they're especially interesting to revisit. Start here.",
  "Ce que tes exports couvrent — clique une année pour la parcourir": "What your exports cover — select a year to browse",
  "Couverture de chaque source, mois par mois": "Coverage for each source, month by month",
  "Parcourir {0}": "Browse {0}",
  "Ajouter un export →": "Add an export →",
  "Rien à parcourir pour l'instant": "Nothing to browse yet",
  "Le calendrier se remplit dès le premier export ajouté : chaque journée y montre ce que tu as écouté, regardé ou fait ce jour-là.": "The calendar fills up as soon as you add your first export: each day shows what you listened to, watched or did.",
  "Survole ou clique un jour pour voir ce qu'il contient.": "Hover over or select a day to see what it contains.",
  "Filtrer par source": "Filter by source",
  "Affichage": "View",
  "Rendu": "Display style",
  "Calendrier": "Calendar",
  "Frise": "Timeline",
  "non couvert": "not covered",
  "{0} journées avec des données, dont {1} racontées par au moins trois sources.": "{0} days with data, including {1} with at least three sources.",
  "{0} riches": "{0} rich days",
  "{0} j.": "{0} days",
  "Les journées les plus riches de {0}": "The richest days of {0}",
  "Classées par nombre de sources, puis par intensité.": "Ranked by number of sources, then intensity.",
  "Inhabituel": "Unusual",
  "Seuls les jours qui sortent de tes habitudes ressortent ; le petit trait dit quelle source en est la cause.": "Only unusual days stand out; the small mark shows which source makes them unusual.",
  "Relief": "Shading",
  "Gris seulement : plus c'est foncé, plus la journée est riche et inhabituelle. Les couleurs n'apparaissent qu'au survol.": "Grayscale: darker means a richer, more unusual day. Colors appear on hover.",
  "Points atténués": "Muted dots",
  "Un point par source, classés par nombre d'éléments ; les sources routinières sont grisées.": "One dot per source, ranked by number of items; routine sources are muted.",
  "Points": "Dots",
  "Un point par source, classés du plus d'éléments au moins d'éléments.": "One dot per source, from most to fewest items.",
  "rien ce jour-là": "nothing that day",
  " · inhabituel : {0}": " · unusual: {0}",
  " · inhabituel": " · unusual",
  "{0} élément{1}": "{0} item{1}",
  "Clique pour ouvrir la journée": "Select to open day",
  "Aucune journée avant": "No earlier day",
  "Aucune journée après": "No later day",
  "← Toute l'année {0}": "← All of {0}",
  "◀ Journée précédente": "◀ Previous day",
  "Journée suivante ▶": "Next day ▶",
  "{0} source{1} racontent cette journée.": "{0} source{1} tell the story of this day.",
  "Aucune donnée pour cette journée.": "No data for this day.",
  "Temps passé, du plus au moins chronophage": "Time spent, from most to least",
  "Le fil de la journée": "Daily timeline",
  "Autour de cette date": "Around this date",
  "Même jour le mois précédent": "Same day last month",
  "Ce jour n'existe pas le mois précédent": "This day does not exist in the previous month",
  "Il y a un an": "One year ago",
  "Aucune donnée un an plus tôt": "No data one year earlier",
  "D'autres journées du même genre": "Other similar days",
  "Mêmes sources présentes, dans d'autres mois.": "Same sources, in other months.",
  "Répartition des moments sur 24 heures": "Activity across 24 hours",
  "pas d'activité ce jour-là": "no activity that day",
  "pas d'activité enregistrée (couverture incertaine)": "no activity recorded (uncertain coverage)",
  "données non couvertes à cette date": "no data coverage on this date",
  "Heure par heure · {0}": "Hour by hour · {0}",
  "Dans la journée · heure non fournie · {0}": "During the day · time not provided · {0}",
  "Rien à afficher pour les sources sélectionnées.": "Nothing to display for the selected sources.",
  "Sans événement": "No events",
  "Réduire": "Collapse",
  " · de {0} à {1}": " · from {0} to {1}",
  "Afficher les {0} autres{1}": "Show the other {0}{1}",
  "dont {0} visionnage{1} du Top 10": "including {0} Top 10 view{1}",
  "{0} de la marge": "{0} of available margin",
  "Classement public hebdomadaire Netflix du pays où tu regardais (semaine du lundi au dimanche)": "Public weekly Netflix ranking for your country (Monday to Sunday)",
  "Dire qui a regardé ou écouté": "Choose who watched or listened",
  "Ce n'est pas moi": "That's not me",
  "Tout ce que tu as vu de ce titre": "Everything you watched for this title",
  "Hypothèses du calcul de marge": "Assumptions for the margin calculation",
  "Ces règles sont des valeurs par défaut, modifiables dans config.json. Rien n'est deviné en silence : tout ce qui est ambigu est listé ici.": "These are default rules, editable in config.json. Nothing is silently guessed: ambiguities are listed here.",
  "aucune catégorie": "no category",
  "Mois bancaires": "Banking months",
  "Complet": "Complete",
  "Marge": "Margin",
  "Comptes de dépenses": "Spending accounts",
  "Opérations": "Transactions",
  "Revenus détectés": "Detected income",
  "Charges fixes": "Fixed expenses",
  "Couverture des exports": "Export coverage",
  "Quand plusieurs exports d'une même source se chevauchent, le plus récent fait foi sur sa période ; les anciens complètent ce qu'il ne couvre pas.": "When exports from one source overlap, the latest is authoritative for its period; earlier exports fill gaps.",
  "Source": "Source",
  "Fichier": "File",
  "Exporté le": "Exported on",
  "Du": "From",
  "Au": "To",
  "Croisement avec les autres exports": "Overlap with other exports",
  "Note": "Note",
  "Notes": "Notes",
  "Tes usages, semaine après semaine": "Your usage, week by week",
  "Ajoute un export Spotify, Netflix, YouTube, TikTok, Prime Video ou Uber : une courbe par service montrera quand chaque usage démarre, grimpe, retombe ou s'arrête.": "Add a Spotify, Netflix, YouTube, TikTok, Prime Video or Uber export to see how each service's usage begins, grows, falls or stops.",
  "réponse illisible": "unreadable response",
  "serveur local injoignable": "local server unreachable",
  "Essayer avec des données fictives": "Try with fictional data",
  "Préparation de la démo : quelques secondes…": "Preparing the demo: a few seconds…",
  "Impossible de lancer la démo : ": "Could not start the demo: ",
  "Tes exports ne sont pas encore arrivés ?": "Still waiting for your exports?",
  "Découvre Rewind avec une personne inventée : deux ans d'écoutes, de séries, de vidéos et de trajets, tous fictifs. La démo s'ouvre à part : tes données n'y sont jamais mélangées.": "Explore Rewind with an invented person: two years of music, shows, videos and journeys, all fictional. The demo runs separately, never mixing with your data.",
  "Démo": "Demo",
  "Tout ce que tu vois ici est inventé. Tes vraies données ne sont pas touchées.": "Everything you see here is fictional. Your real data is untouched.",
  "← Revenir à mon Rewind": "← Back to my Rewind",
  "Cet export se demande dans l'application mobile, pas sur le site": "Request this export in the mobile app, not on the website",
  "Appli mobile": "Mobile app",
  "jusqu'au {0}": "through {0}",
  "ajouté": "added",
  "Pas encore ajouté": "Not added yet",
  "Choisir des fichiers": "Choose files",
  "Dépose ici {0}": "Drop {0} here",
  "Dépose ici n'importe quel export, zip compris": "Drop any export here, including ZIP files",
  "Tel que tu l'as reçu : inutile de le renommer ou de l'extraire.": "As you received it: no need to rename or extract it.",
  "Rewind reconnaît le service d'après le contenu. Choisis un service ci-dessus pour savoir quel fichier demander.": "Rewind identifies the service from its contents. Choose a service above to see which file to request.",
  "Import en cours…": "Importing…",
  "Choisir un fichier": "Choose a file",
  "Fichiers attendus : ": "Expected files: ",
  "Formats acceptés : ": "Accepted formats: ",
  "Ici, c'est la démo : rien ne peut y être ajouté.": "This is the demo: you cannot add files here.",
  "Pour ajouter tes exports, reviens à ton Rewind. Les explications ci-dessus restent valables.": "To add your exports, return to your Rewind. The instructions above still apply.",
  "Comment obtenir l'export {0}": "How to get your {0} export",
  "Délai : ": "Wait time: ",
  "À faire sur ton téléphone. ": "Do this on your phone. ",
  "La demande se fait dans l'application {0}, pas sur le site.": "Request it in the {0} app, not on its website.",
  "Ouvrir la page {0} ↗": "Open the {0} page ↗",
  "Déjà dans Rewind : du {0} au {1}": "Already in Rewind: from {0} to {1}",
  " (dernier export du {0}).": " (last export on {0}).",
  " Un export plus récent complète l'ancien, sans doublon.": " A newer export extends the previous one without duplicating it.",
  "En bonus : ": "Bonus: ",
  "compare tes visionnages au Top 10 Netflix public →": "compare your viewing history with the public Netflix Top 10 →",
  "Fichiers déposés": "Uploaded files",
  "Voir ce que ça change →": "See what's changed →",
  "Bienvenue dans Rewind": "Welcome to Rewind",
  "Ajouter un export": "Add an export",
  "Rewind croise les exports de tes services pour te raconter tes journées. Commence par en déposer un : choisis un service pour voir comment demander tes données, puis dépose le fichier reçu.": "Rewind combines exports from your services to tell the story of your days. Start with one: choose a service to find out how to request your data, then drop in the file you receive.",
  "Choisis un service pour voir quel fichier demander, puis dépose-le tel que tu l'as reçu. Un export plus récent complète les précédents.": "Choose a service to see which file to request, then drop it in just as you received it. A more recent export extends previous ones.",
  " Les fichiers vont de ton navigateur à ce programme, sur cette machine. Rien n'est envoyé ailleurs.": " Files go from your browser to this program, on this machine. Nothing is sent elsewhere.",
  "Presque tous les exports se demandent sur le site du service. ": "Most exports can be requested on the service’s website. ",
  "Fichier trop volumineux (4 Gio au plus).": "File too large (maximum 4 GiB).",
  "Envoi impossible : ": "Upload failed: ",
  "Rangement et import…": "Organizing and importing…",
  " · du {0} au {1}": " · from {0} to {1}",
  "{0} lignes lues{1}{2}": "{0} rows read{1}{2}",
  ", dont {0} nouvelles": ", including {0} new",
  "Rangé, mais son contenu était déjà dans Rewind.": "Stored, but its contents were already in Rewind.",
  "Import impossible : ": "Import failed: ",
  "Impossible d'afficher cette page : ": "Could not display this page: ",
  "Tout le foyer": "Entire household",
  "Erreur : ": "Error: ",
  "en attente": "waiting",
  "envoi": "uploading",
  "refusé": "rejected",
  "prêt": "ready",
  "déjà importé": "already imported",
  "reconnu": "recognized",
  "erreur": "error",
  "importé": "imported",
  "rangé": "stored",
  "non reconnu": "not recognized",
  "Formats acceptés : .zip, .csv ou .json.": "Accepted formats: .zip, .csv or .json.",
  "Fichier vide ou trop volumineux (4 Gio au plus).": "Empty or too large file (maximum 4 GiB).",
  "Envoi interrompu : réessaie.": "Upload interrupted: try again.",
  "Ce zip est illisible (téléchargement incomplet ?).": "This ZIP is unreadable (incomplete download?).",
  "Rewind ne reconnaît pas ce fichier. Vérifie qu'il s'agit bien de l'export d'origine, non modifié.": "Rewind does not recognize this file. Check that it is the original, unmodified export.",
  "Cet export est déjà dans Rewind (même empreinte) : rien à faire.": "This export is already in Rewind (same fingerprint): no action needed.",
  "C'est l'export Spotify standard (un an, sans heure précise). Redemande tes données en cochant « Historique de streaming étendu ».": "This is Spotify’s standard export (one year, without exact times). Request your data again and select Extended streaming history.",
  "L'historique YouTube est au format HTML. Refais l'export Takeout en choisissant JSON pour l'historique.": "The YouTube history is in HTML format. Request the Takeout export again, choosing JSON for history.",
  "L'export TikTok est au format TXT. Redemande-le au format JSON.": "The TikTok export is in TXT format. Request it again in JSON format.",
  "Rewind lit le fichier .csv de l'export Bankin', pas le .xls : dépose le zip complet ou le .csv.": "Rewind reads the .csv file from the Bankin’ export, not the .xls: drop the full ZIP or .csv file.",
  "Ce Takeout ne contient pas d'historique YouTube au format JSON (watch-history.json).": "This Takeout does not contain YouTube history in JSON format (watch-history.json).",
  "Ce zip Amazon ne contient ni l'historique Prime Video ni les commandes : ce sont les seules catégories que Rewind lit.": "This Amazon ZIP contains neither Prime Video history nor orders: these are the only categories Rewind reads.",
  "Laissé de côté.": "Left aside."
};
const REWIND_PROVIDER_EN = {
  "spotify": {
    "what": "Music & podcasts",
    "drop": "the ZIP received by email, or the Streaming_History_Audio_*.json files",
    "expects": [
      "my_spotify_data.zip (extended history)",
      "Streaming_History_Audio_*.json"
    ],
    "delay": "up to 30 days",
    "how": [
      "Account › Privacy › Download your data",
      "Select Extended streaming history (not just Account data)",
      "Confirm by email, then download the ZIP when it arrives"
    ],
    "note": "The standard export (one year, without exact times) is not supported: request extended streaming history."
  },
  "netflix": {
    "what": "TV series & films",
    "drop": "the full export ZIP, or the Viewing Activity CSV",
    "expects": [
      "netflix-report.zip (full export, with durations)",
      "ViewingActivity.csv",
      "NetflixViewingHistory.csv (title + date)"
    ],
    "delay": "up to 30 days (full) · immediate (simple CSV)",
    "how": [
      "Full export: Account › Security › Download your personal information",
      "Quick version: Profile › Viewing activity › Download all (title and date only)"
    ],
    "note": "The two exports complement each other: the full export is authoritative for its period, and the simple one extends it. Shared account: all profiles are imported and kept on this machine; use Who’s watching? to identify yours."
  },
  "youtube": {
    "what": "Videos",
    "drop": "the Google Takeout ZIP, or watch-history.json",
    "expects": [
      "takeout-*.zip",
      "watch-history.json"
    ],
    "delay": "often the same day",
    "how": [
      "Deselect all, then select YouTube and YouTube Music",
      "Multiple formats › History: select JSON, not HTML",
      "Create the export, then download the ZIP"
    ],
    "note": "YouTube history is often sparse: Rewind displays it without inferring a trend."
  },
  "tiktok": {
    "what": "Short videos",
    "drop": "the ZIP received in the app, or user_data_tiktok.json",
    "expects": [
      "TikTok_Data_*.zip",
      "user_data_tiktok.json"
    ],
    "delay": "a few days; file available for four days",
    "how": [
      "In the app: Profile › ☰ › Settings and privacy › Account",
      "Download your data › JSON format › Request data",
      "Return to the same screen to download the ZIP"
    ],
    "note": "Only the timestamps of watched videos are kept, not links or identifiers."
  },
  "uber": {
    "what": "Rides & Uber Eats",
    "drop": "the Uber Data ZIP, unchanged",
    "expects": [
      "Uber Data*.zip"
    ],
    "delay": "not specified (email when ready)",
    "how": [
      "Privacy Centre › Download your data",
      "Download the ZIP received by email"
    ],
    "note": "The ZIP is read without extracting it. Addresses, coordinates, and devices are not read."
  },
  "amazon": {
    "what": "Prime Video & orders",
    "drop": "the ZIPs received from Amazon, unchanged (or the CSV files inside)",
    "expects": [
      "Prime Video: PrimeVideo.ViewingHistory.csv or Viewing History.csv",
      "Orders: Retail.OrderHistory.*.csv or Order History.csv"
    ],
    "delay": "a few days, up to 30 days",
    "how": [
      "Account › Request your data (the link below takes you there after signing in)",
      "Choose Prime Video and Your Orders, or Request all your data",
      "Confirm using the link received by email",
      "When Amazon notifies you that it is ready, download the ZIPs and drop them here"
    ],
    "note": "Rewind reads Prime Video viewing (title, time, duration) and orders (item, date). Addresses, devices, payment methods, and searches are not read. Prices are used for local calculations and never displayed."
  },
  "bankin": {
    "what": "Spending",
    "drop": "the ZIP received by email, or export_banks_*.csv",
    "expects": [
      "export_banks_DEBUT_FIN.zip",
      "export_banks_DEBUT_FIN.csv"
    ],
    "delay": "a few minutes (email)",
    "how": [
      "In the Bankin’ app: Profile › Exporter mes données (export my data)",
      "Choose the longest possible period",
      "Download the ZIP received by email"
    ],
    "note": "Amounts are used for local calculations and never displayed. The .xls file is ignored."
  }
};

// URL language is used only when moving between Rewind and its demo on another local port.
const LANGUAGE = (() => {
  const valid = (s) => s === "fr" || s === "en";
  const url = new URL(location.href);
  const fromUrl = url.searchParams.get("lang");
  let stored;
  try { stored = localStorage.getItem("rewind.lang"); } catch (_) {}
  const lang = valid(fromUrl) ? fromUrl : valid(stored) ? stored : "fr";
  try { localStorage.setItem("rewind.lang", lang); } catch (_) {}
  document.documentElement.lang = lang;
  return lang;
})();
const LOCALE = LANGUAGE === "en" ? "en-GB" : "fr-FR";
function trText(fr, ...args) {
  const pattern = LANGUAGE === "en" && Object.hasOwn(REWIND_EN, fr) ? REWIND_EN[fr] : fr;
  return args.length ? pattern.replace(/\{(\d+)\}/g, (whole, i) => Number(i) < args.length ? String(args[Number(i)]) : whole) : pattern;
}
function englishProvider(p) {
  return LANGUAGE === "en" && Object.hasOwn(REWIND_PROVIDER_EN, p.key) ? {...p, ...REWIND_PROVIDER_EN[p.key]} : p;
}
function applyLanguage() {
  for (const e of document.querySelectorAll("[data-i18n]")) e.textContent = trText(e.dataset.i18n);
  for (const attr of ["aria-label", "title", "placeholder"]) {
    for (const e of document.querySelectorAll("[data-i18n-" + attr + "]")) {
      e.setAttribute(attr, trText(e.getAttribute("data-i18n-" + attr)));
    }
  }
  document.getElementById("language").value = LANGUAGE;
  document.getElementById("language-preview").hidden = LANGUAGE !== "en";
}
function localizedUrl(url, lang = LANGUAGE) {
  const next = new URL(url, location.href);
  next.searchParams.set("lang", lang);
  return next.href;
}
