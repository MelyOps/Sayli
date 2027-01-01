// Infos clés d'une carte : repérer les dates, les heures et les lieux, et fabriquer un .ics.
// Tout se passe dans le navigateur : rien n'est envoyé. Le texte n'est jamais réécrit.
// Des règles simples : elles peuvent se tromper, donc la date comprise est toujours affichée.
"use strict";

const JOURS = ["dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"];
const MOIS = [
  "janvier", "février", "mars", "avril", "mai", "juin",
  "juillet", "août", "septembre", "octobre", "novembre", "décembre",
];

const _JOUR = "(?:" + JOURS.join("|") + ")";
// « mardi 14 janvier », « mardi, le 14 janvier » : le jour de la semaine, puis la date.
const _JOUR_PUIS = `${_JOUR},?\\s+(?:le\\s+)?`;
const _MOIS = "(?:" + MOIS.join("|") + "|fevrier|aout|decembre)";
// Un nombre suivi de « h », « : » ou « / » est une heure ou une autre date, pas un jour du mois.
const _PAS_UNE_HEURE = "(?!\\s?(?:h|:|/|\\d))";

// L'ordre compte : la forme la plus précise d'abord.
const _FORMES = [
  ["date", `(?:${_JOUR_PUIS})?(?:1er|\\d{1,2})\\s+${_MOIS}(?:\\s+\\d{4})?`],
  // Mois sur deux chiffres : « 1/2 comprimé » n'est pas une date.
  ["date", `(?:${_JOUR_PUIS})?\\d{1,2}/(?:0[1-9]|1[0-2])(?:/\\d{4})?`],
  ["date", `${_JOUR_PUIS}(?:1er|\\d{1,2})${_PAS_UNE_HEURE}`],
  ["date", `${_JOUR}(?:\\s+derni(?:er|ère))?`],
  ["date", "après-demain|demain|aujourd['’]hui"],
  [
    "heure",
    "\\d{1,2}(?:\\s?h\\s?[0-5]\\d|\\s?h|\\s?heures?(?:\\s[0-5]\\d)?|:[0-5]\\d)" +
      "(?:\\s(?:et demie|et quart|moins le quart))?" +
      "(?:\\s(?:du matin|du soir|de l['’]après-midi))?",
  ],
  ["heure", "midi|minuit"],
  ["lieu", "(?:salle|chambre|bureau|porte|guichet|box|quai|voie)\\s+(?:n[°o]\\s?)?\\d{1,4}[a-z]?"],
];
const _INFOS = new RegExp(
  "(?:" + _FORMES.map(([, motif]) => `(${motif})`).join("|") + ")(?![\\p{L}\\d])",
  "giu",
);
// « dans 2 heures », « toutes les 4 heures » : une durée, pas l'heure d'un rendez-vous.
const _DUREE = /(?:dans|pendant|durant|depuis|toutes les|d['’]ici)\s+$/i;

// Renvoie [{ genre, texte, debut, fin }], dans l'ordre du texte.
function trouverInfos(texte) {
  const infos = [];
  for (const trouve of texte.matchAll(_INFOS)) {
    // Mot entier seulement : « surlendemain » ne contient pas « demain ».
    if (trouve.index > 0 && /[\p{L}\d]/u.test(texte[trouve.index - 1])) continue;
    const rang = trouve.slice(1).findIndex((groupe) => groupe !== undefined);
    infos.push({
      genre: _FORMES[rang][0],
      texte: trouve[0],
      debut: trouve.index,
      fin: trouve.index + trouve[0].length,
    });
  }
  return infos;
}

function _dateValide(annee, mois, jour) {
  const date = new Date(annee, mois, jour);
  return date.getMonth() === mois && date.getDate() === jour ? date : null;
}

// Sans année, on prend la prochaine fois que ce jour arrive.
function _prochaine(aujourdhui, mois, jour) {
  for (let annee = aujourdhui.getFullYear(); annee <= aujourdhui.getFullYear() + 8; annee++) {
    const date = _dateValide(annee, mois, jour);
    if (date && date >= aujourdhui) return date;
  }
  return null;
}

function comprendreDate(texte, maintenant = new Date()) {
  const aujourdhui = new Date(maintenant.getFullYear(), maintenant.getMonth(), maintenant.getDate());
  const dansNJours = (n) =>
    new Date(aujourdhui.getFullYear(), aujourdhui.getMonth(), aujourdhui.getDate() + n);
  const mots = texte.toLowerCase();
  if (mots.startsWith("aujourd")) return aujourdhui;
  if (mots === "demain") return dansNJours(1);
  if (mots === "après-demain") return dansNJours(2);
  if (/derni(er|ère)$/.test(mots)) return null; // déjà passé

  const chiffres = mots.match(/(?:^|\s)(\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?$/);
  if (chiffres) {
    const [jour, mois] = [Number(chiffres[1]), Number(chiffres[2]) - 1];
    if (chiffres[3]) return _dateValide(Number(chiffres[3]), mois, jour);
    return _prochaine(aujourdhui, mois, jour);
  }

  const sansAccent = (mot) => mot.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const nombre = mots.match(/(?:^|\s)(\d{1,2})(?:er)?(?=\s|$)/);
  const mois = MOIS.findIndex((nom) => sansAccent(mots).includes(sansAccent(nom)));
  const semaine = JOURS.findIndex((nom) => mots.startsWith(nom));
  if (nombre && mois >= 0) {
    const annee = mots.match(/\d{4}$/);
    if (annee) return _dateValide(Number(annee[0]), mois, Number(nombre[1]));
    return _prochaine(aujourdhui, mois, Number(nombre[1]));
  }
  // « mardi » : le prochain mardi. « mardi 14 » : le prochain mardi qui est un 14.
  for (let n = nombre ? 0 : 1; n <= 800; n++) {
    const date = dansNJours(n);
    if (date.getDay() === semaine && (!nombre || date.getDate() === Number(nombre[1]))) return date;
  }
  return null;
}

function comprendreHeure(texte) {
  const mots = texte.toLowerCase();
  if (mots === "midi") return { heures: 12, minutes: 0 };
  if (mots === "minuit") return { heures: 0, minutes: 0 };
  const nombres = mots.match(/^(\d{1,2})\D*(\d{2})?/);
  let heures = Number(nombres[1]);
  let minutes = Number(nombres[2] || 0);
  if (mots.includes("et demie")) minutes = 30;
  if (mots.includes("et quart")) minutes = 15;
  if (mots.includes("moins le quart")) {
    heures -= 1;
    minutes = 45;
  }
  if (/du soir|après-midi/.test(mots) && heures < 12) heures += 12;
  return heures >= 0 && heures < 24 ? { heures, minutes } : null;
}

// Le rendez-vous d'une carte : sa première date et sa première heure. Sans date : null.
function trouverRendezVous(texte, maintenant = new Date()) {
  const infos = trouverInfos(texte);
  let date = null;
  let jourEcrit = -1;
  for (const info of infos) {
    if (info.genre !== "date" || date) continue;
    date = comprendreDate(info.texte, maintenant);
    jourEcrit = JOURS.findIndex((nom) => info.texte.toLowerCase().startsWith(nom));
  }
  if (!date) return null;
  // « mardi 14 janvier » alors que le 14 est un jeudi : on garde la date, mais on prévient.
  const mauvaisJour = jourEcrit >= 0 && jourEcrit !== date.getDay();
  const heure = infos.find((i) => i.genre === "heure" && !_DUREE.test(texte.slice(0, i.debut)));
  const comprise = heure ? comprendreHeure(heure.texte) : null;
  if (comprise) date.setHours(comprise.heures, comprise.minutes);
  const lieu = infos.find((i) => i.genre === "lieu");
  return { date, avecHeure: Boolean(comprise), mauvaisJour, lieu: lieu ? lieu.texte : null };
}

function _ecrireDate(date, options) {
  const texte = date.toLocaleDateString("fr-FR", { ...options, month: "long", year: "numeric" });
  return date.getDate() === 1 ? texte.replace(/(^|\s)1\s/, "$11er ") : texte;
}

function direRendezVous({ date, avecHeure }) {
  const jour = _ecrireDate(date, { weekday: "long", day: "numeric" });
  if (!avecHeure) return jour;
  return jour + " à " + date.getHours() + " h " + String(date.getMinutes()).padStart(2, "0");
}

// Une scène inventée chez le médecin, avec les 4 types de cartes. Son rendez-vous est un jour
// de semaine, dans une dizaine de jours : l'exemple reste juste toute l'année.
function phraseExemple(maintenant = new Date()) {
  const jour = new Date(maintenant.getFullYear(), maintenant.getMonth(), maintenant.getDate() + 10);
  while (jour.getDay() === 0 || jour.getDay() === 6) jour.setDate(jour.getDate() + 1);
  const numero = jour.getDate() === 1 ? "1er" : jour.getDate();
  const date = `${JOURS[jour.getDay()]} ${numero} ${MOIS[jour.getMonth()]}`;
  return (
    `Bonjour ! Votre rendez-vous est ${date} à 14 h 30, salle 3. ` +
    "Apportez votre ordonnance. Vous avez mal depuis longtemps ?"
  );
}

// Le jour écrit ne correspond pas à la date : la personne doit vérifier. Sinon : null.
function avertirMauvaisJour({ date, mauvaisJour }) {
  if (!mauvaisJour) return null;
  return `Attention : le ${_ecrireDate(date, { day: "numeric" })} est un ${JOURS[date.getDay()]}.`;
}

// --- Fichier calendrier (.ics, norme RFC 5545) ---

function _echapper(texte) {
  return texte.replace(/[\\;,]/g, "\\$&").replace(/\r?\n/g, "\\n");
}

// Une ligne fait 75 octets au plus : la suite va à la ligne, après un espace.
function _plier(ligne) {
  const encodeur = new TextEncoder();
  let resultat = "";
  let taille = 0;
  for (const caractere of ligne) {
    const octets = encodeur.encode(caractere).length;
    if (taille + octets > 74) {
      resultat += "\r\n ";
      taille = 1;
    }
    resultat += caractere;
    taille += octets;
  }
  return resultat;
}

function titreDeCarte(texte) {
  const propre = texte.trim().replace(/\s+/g, " ");
  return propre.length <= 60 ? propre : propre.slice(0, 59).replace(/\s+\S*$/, "") + "…";
}

function fabriquerIcs(texte, { date, avecHeure, lieu }, maintenant = new Date()) {
  const deux = (n) => String(n).padStart(2, "0");
  const jour = (d) => `${d.getFullYear()}${deux(d.getMonth() + 1)}${deux(d.getDate())}`;
  const tampon = maintenant.toISOString().replace(/[-:]|\.\d+/g, "");
  const lignes = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Sayli//FR",
    "BEGIN:VEVENT",
    `UID:${tampon}-${Math.random().toString(36).slice(2)}@sayli`,
    `DTSTAMP:${tampon}`,
    // Heure du téléphone, sans fuseau : 14 h 30 reste 14 h 30.
    ...(avecHeure
      ? [`DTSTART:${jour(date)}T${deux(date.getHours())}${deux(date.getMinutes())}00`, "DURATION:PT1H"]
      : [`DTSTART;VALUE=DATE:${jour(date)}`]),
    `SUMMARY:${_echapper(titreDeCarte(texte))}`,
    ...(lieu ? [`LOCATION:${_echapper(lieu)}`] : []),
    `DESCRIPTION:${_echapper(texte)}`,
    "END:VEVENT",
    "END:VCALENDAR",
  ];
  return lignes.map(_plier).join("\r\n") + "\r\n";
}
