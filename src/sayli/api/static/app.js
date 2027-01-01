// Page de Sayli : enregistrer, envoyer ou écrire, lire les cartes, répondre en un clic.
// Sayli ne répond jamais à la place de la personne : rien n'est dit sans qu'elle l'ait choisi.
// Les cartes et les rendez-vous ne sont jamais stockés : ils disparaissent avec la page.
// Seuls la liste « À faire », les phrases prêtes et l'affichage sont gardés (localStorage).
// Tout le texte est inséré avec textContent, jamais comme du HTML.
"use strict";

const DUREE_MAX_MS = 120 * 1000;

// Niveau du micro (T55). Même seuil que NIVEAU_PRESQUE_NUL dans voix.py.
const NIVEAU_PRESQUE_NUL = 0.001;
const DELAI_SANS_SON_MS = 3000;
const PAS_NIVEAU_MS = 150;

const RIEN_ENTENDU = "Je n'ai rien entendu. Vérifiez le micro, puis réessayez.";
const ENREGISTREMENT = "Enregistrement en cours. Appuyez sur Arrêter à la fin.";

// Le nom de chaque type, au singulier et au pluriel, dans l'ordre du résumé.
// La page montre type_affiche, pas l'étiquette du modèle (T67).
const TYPES = {
  question: ["Question", "questions"],
  consigne: ["Consigne", "consignes"],
  info: ["Info", "infos"],
  hors_categorie: ["Discussion", "discussions"],
  ecrit: ["Écrit par la personne", "réponses écrites"], // tapé par elle sur l'écran « Montrer »
};

const PHRASES_DE_DEPART = [
  "Je suis sourde, pouvez-vous me regarder quand vous parlez ?",
  "Parlez plus lentement, s'il vous plaît",
  "Pouvez-vous l'écrire ?",
];
const TAILLES = [100, 112.5, 125, 150, 175, 200]; // en % de la taille du navigateur
const TAILLE_DE_DEPART = 112.5;

const trouver = (id) => document.getElementById(id);
const etat = trouver("etat");
const avis = trouver("avis");
const texteNiveau = trouver("niveau");
const zoneCartes = trouver("cartes");
const alerte = trouver("alerte");
const boutonEnregistrer = trouver("enregistrer");
const texteEnregistrer = trouver("enregistrer-texte");
const ecoute = trouver("ecoute");
const texteTemps = trouver("temps");
const texteRepeter = trouver("repeter-texte");
const champFichier = trouver("fichier");
const champTexte = trouver("texte");
const ecranMontrer = trouver("ecran-montrer");
const phraseMontree = trouver("phrase-montree");
const reponsePersonne = trouver("reponse-personne");
const sectionGardees = trouver("section-gardees");
const listeGardees = trouver("gardees");

let garderActif = false;

// --- Ce qui reste dans l'appareil ---

// Le stockage peut être bloqué (navigation privée) : la page marche quand même, sans mémoire.
function lire(cle, defaut) {
  try {
    const valeur = JSON.parse(localStorage.getItem("sayli." + cle));
    return valeur !== null && Array.isArray(valeur) === Array.isArray(defaut) ? valeur : defaut;
  } catch (_) {
    return defaut;
  }
}

function memoriser(cle, valeur) {
  try {
    localStorage.setItem("sayli." + cle, JSON.stringify(valeur));
  } catch (_) {
    notifier("Ce navigateur ne permet pas de garder vos données. Elles seront perdues.");
  }
}

let phrases = lire("phrases", PHRASES_DE_DEPART);
let aFaire = lire("afaire", []); // [{ texte, fait }]
let taille = lire("taille", TAILLE_DE_DEPART);

// --- Petits outils ---

// L'état de l'analyse, dans le bloc d'entrée. genre : "attente" (petit rond qui tourne),
// "erreur" (encadré), rien, ou "discret" : lu par le lecteur d'écran mais pas affiché.
function annoncer(message, genre = "") {
  etat.dataset.genre = genre;
  etat.textContent = message;
}

function annoncerErreur(message) {
  annoncer(message, "erreur");
  etat.scrollIntoView({ block: "nearest" });
}

// Un avis court en bas de l'écran, visible depuis tous les onglets.
let finAvis = null;
function notifier(message) {
  clearTimeout(finAvis);
  avis.textContent = message;
  avis.classList.add("visible");
  finAvis = setTimeout(() => avis.classList.remove("visible"), 5000);
}

async function erreurLisible(reponse) {
  try {
    const corps = await reponse.json();
    if (typeof corps.detail === "string") return corps.detail;
  } catch (_) {
    // corps non JSON : message générique ci-dessous
  }
  return "Désolé, une erreur est survenue (" + reponse.status + "). Réessayez dans un instant.";
}

function element(balise, texte, classe) {
  const noeud = document.createElement(balise);
  if (texte !== undefined) noeud.textContent = texte;
  if (classe) noeud.className = classe;
  return noeud;
}

function bouton(texte, action, classe) {
  const noeud = element("button", texte, classe);
  noeud.type = "button";
  noeud.addEventListener("click", () => action(noeud));
  return noeud;
}

function icone(nom) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "icone");
  svg.setAttribute("aria-hidden", "true");
  const dessin = document.createElementNS("http://www.w3.org/2000/svg", "use");
  dessin.setAttribute("href", "#i-" + nom);
  svg.append(dessin);
  return svg;
}

function boutonIcone(nom, libelle, agir) {
  const noeud = bouton("", agir, "rond");
  noeud.setAttribute("aria-label", libelle);
  noeud.append(icone(nom));
  return noeud;
}

// --- Les onglets : flèches, Début et Fin au clavier ---

const onglets = [...document.querySelectorAll("[role=tab]")];

function choisirOnglet(choisi) {
  for (const onglet of onglets) {
    const actif = onglet === choisi;
    onglet.setAttribute("aria-selected", String(actif));
    onglet.tabIndex = actif ? 0 : -1;
    trouver(onglet.getAttribute("aria-controls")).hidden = !actif;
  }
}

onglets.forEach((onglet, rang) => {
  onglet.addEventListener("click", () => choisirOnglet(onglet));
  onglet.addEventListener("keydown", (evenement) => {
    const cibles = {
      ArrowRight: (rang + 1) % onglets.length,
      ArrowLeft: (rang + onglets.length - 1) % onglets.length,
      Home: 0,
      End: onglets.length - 1,
    };
    const cible = onglets[cibles[evenement.key]];
    if (!cible) return;
    evenement.preventDefault();
    choisirOnglet(cible);
    cible.focus();
  });
});

// --- La voix du téléphone ---

// Certaines voix de navigateur envoient le texte à un serveur (localService = false).
// On ne prend que les voix installées dans l'appareil : rien ne sort du téléphone.
function voixFrancaise() {
  if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) return null;
  const langue = (voix) => voix.lang.replace("_", "-").toLowerCase();
  const locales = speechSynthesis
    .getVoices()
    .filter((voix) => voix.localService && langue(voix).startsWith("fr"));
  return locales.find((voix) => langue(voix) === "fr-fr") || locales[0] || null;
}
if (window.speechSynthesis) speechSynthesis.getVoices(); // le navigateur prépare sa liste

const enoncesEnCours = new Set(); // sans cette référence, Chrome peut oublier la fin d'un énoncé

// Renvoie false si rien ne sera dit. Sinon, suivi(true) quand la voix commence vraiment,
// suivi(false) si elle échoue : une personne sourde ne peut pas l'entendre, on le lui écrit.
function dire(texte, suivi) {
  const voix = voixFrancaise();
  if (!voix) return false;
  const enonce = new SpeechSynthesisUtterance(texte);
  enonce.lang = "fr-FR";
  enonce.voice = voix;
  let secours = null;
  const finir = () => {
    clearTimeout(secours);
    enoncesEnCours.delete(enonce);
    if (enoncesEnCours.size === 0) reprendreEcoute();
  };
  enonce.onstart = () => {
    // Le micro se met en pause : sinon ma propre réponse reviendrait comme une carte.
    suspendreEcoute();
    secours = setTimeout(finir, 3000 + texte.length * 150); // si la fin n'arrive jamais
    suivi(true);
  };
  enonce.onend = finir;
  enonce.onerror = () => {
    finir();
    suivi(false);
  };
  enoncesEnCours.add(enonce);
  speechSynthesis.speak(enonce);
  return true;
}

// Dire une phrase qui n'est pas sur une carte : le résultat s'affiche dans un avis.
function direEtNotifier(texte) {
  const lance = dire(texte, (reussi) =>
    notifier(reussi ? "Dit à voix haute : " + texte : "La voix n'a pas marché. Montrez l'écran."),
  );
  if (!lance) notifier("Cet appareil n'a pas de voix française. Montrez l'écran.");
}

trouver("repeter").addEventListener("click", () => direEtNotifier(texteRepeter.textContent));

// --- Les cartes ---

// Le texte exact de la carte, avec ses dates, heures et lieux surlignés.
function texteSurligne(texte) {
  const paragraphe = element("p", undefined, "carte-texte");
  let position = 0;
  for (const info of trouverInfos(texte)) {
    // Une info courte (« 14 h 30 ») n'est pas coupée en fin de ligne.
    const marque = element("mark", info.texte, info.texte.length <= 10 ? "court" : "");
    paragraphe.append(texte.slice(position, info.debut), marque);
    position = info.fin;
  }
  paragraphe.append(texte.slice(position));
  return paragraphe;
}

// « Tu peux répéter ? » ou « Vous pouvez répéter ? » : un seul bouton flottant, pas sur la carte.
const estRepeter = (libelle) => /^(Vous pouvez|Tu peux) répéter \?$/.test(libelle);

// Les 3 réponses à montrer d'abord. L'API donne déjà le bon ordre, sauf pour les infos.
const REPONSES_MONTREES = 3;
const PREFEREES_POUR_UNE_INFO = [
  "Oui", "Non", // présentes seulement si le modèle pensait à une question (T67)
  "D'accord", "Ok", "Merci de me prévenir",
  "Je m'en occupe", // présente seulement si le modèle pensait à une consigne (T67)
  "Je vois", "Ah bon ?", "Sérieux ?",
];

function trierReponses(carte) {
  const reponses = carte.boutons.filter((libelle) => !estRepeter(libelle));
  if (carte.type_affiche !== "info" && carte.type_affiche !== "hors_categorie") return reponses;
  const rang = (libelle) => {
    const place = PREFEREES_POUR_UNE_INFO.indexOf(libelle);
    return place === -1 ? PREFEREES_POUR_UNE_INFO.length : place;
  };
  return reponses.sort((a, b) => rang(a) - rang(b));
}

// Je réponds à une carte : la voix la dit, et la carte garde la trace de ma réponse.
function repondre(article, texte) {
  article.classList.add("repondue");
  article.querySelector(".bandeau")?.remove();
  const trace = article.querySelector(".trace");
  const ecrire = (suite) => (trace.textContent = "Répondu : " + texte + suite);
  ecrire("");
  trace.hidden = false;
  for (const puce of article.querySelectorAll(".puce")) {
    puce.classList.toggle("choisie", puce.textContent === texte);
  }
  const lance = dire(texte, (reussi) =>
    ecrire(reussi ? " · dit à voix haute" : " · pas dit, montrez l'écran"),
  );
  if (!lance) ecrire(" · pas dit : pas de voix française ici");
}

// « Autre… » : un champ dans la carte, pour répondre avec mes mots.
function creerReponseLibre(article) {
  const formulaire = element("form", undefined, "libre");
  formulaire.hidden = true;
  const etiquette = element("label", "Votre réponse");
  const champ = element("input");
  champ.type = "text";
  champ.maxLength = 200;
  champ.autocomplete = "off";
  etiquette.append(champ);
  const envoyer = element("button", "Dire");
  formulaire.append(etiquette, envoyer);
  formulaire.addEventListener("submit", (evenement) => {
    evenement.preventDefault();
    const texte = champ.value.trim();
    if (!texte) return;
    champ.value = "";
    repondre(article, texte);
  });
  return formulaire;
}

function creerReponses(carte, article) {
  const libre = creerReponseLibre(article);
  const puce = (libelle) =>
    bouton(
      libelle,
      () => {
        if (libelle !== "Autre…") return repondre(article, libelle);
        libre.hidden = false;
        libre.querySelector("input").focus();
      },
      "puce",
    );
  const groupe = element("div", undefined, "reponses");
  groupe.setAttribute("role", "group");
  groupe.setAttribute("aria-label", "Réponses possibles");
  const reponses = trierReponses(carte);
  // « Autre… » est toujours derrière « Plus… ».
  const montrees = reponses.filter((r) => r !== "Autre…").slice(0, REPONSES_MONTREES);
  const autres = reponses.filter((r) => !montrees.includes(r)).map(puce);
  for (const b of autres) b.hidden = true;
  const plus = bouton(
    "Plus…",
    () => {
      const ouvrir = autres[0].hidden;
      for (const b of autres) b.hidden = !ouvrir;
      if (!ouvrir) libre.hidden = true;
      plus.textContent = ouvrir ? "Moins" : "Plus…";
      plus.setAttribute("aria-expanded", String(ouvrir));
    },
    "puce-plus",
  );
  plus.setAttribute("aria-expanded", "false");
  groupe.append(...montrees.map(puce), ...(autres.length > 0 ? [plus, ...autres] : []));
  return [groupe, libre];
}

// Une action sur la carte (calendrier, liste) : discrète, avec une icône. Pas une réponse.
function action(texte, nom, agir) {
  const noeud = bouton(
    texte,
    () => {
      if (noeud.getAttribute("aria-disabled") !== "true") agir(noeud);
    },
    "action",
  );
  noeud.prepend(icone(nom));
  return noeud;
}

// aria-disabled et pas disabled : au clavier, le focus reste sur le bouton.
function terminerAction(noeud, texte) {
  noeud.textContent = texte;
  noeud.setAttribute("aria-disabled", "true");
}

// Le même rendez-vous a un bouton sur sa carte et un dans l'onglet : ils changent ensemble.
function actionCalendrier(rdv) {
  const noeud = action("Ajouter au calendrier", "calendrier", () => {
    telechargerCalendrier(rdv);
    for (const b of rdv.boutons) terminerAction(b, "Ajouté ✓");
  });
  rdv.boutons.push(noeud);
  return noeud;
}

function avertissement(rdv) {
  const texte = avertirMauvaisJour(rdv);
  return texte ? [element("p", texte, "avertissement")] : [];
}

function telechargerCalendrier(rdv) {
  const fichier = new Blob([fabriquerIcs(rdv.texte, rdv)], { type: "text/calendar" });
  const lien = element("a");
  lien.href = URL.createObjectURL(fichier);
  lien.download = "rendez-vous.ics";
  lien.click();
  setTimeout(() => URL.revokeObjectURL(lien.href), 60 * 1000);
  notifier("Fichier téléchargé : ouvrez-le pour l'ajouter à votre calendrier.");
}

function creerActions(carte) {
  const actions = element("div", undefined, "actions-carte");
  const compris = trouverRendezVous(carte.texte);
  if (compris) {
    const rdv = { ...compris, texte: carte.texte, boutons: [] };
    rendezVous.push(rdv);
    actions.append(
      actionCalendrier(rdv),
      // La date comprise est écrite : la personne peut voir une erreur avant d'ajouter.
      element("p", direRendezVous(rdv), "date-comprise"),
      ...avertissement(rdv),
    );
  }
  if (carte.type_affiche === "consigne") {
    actions.append(
      action("Ajouter à ma liste", "liste", (b) => {
        ajouterAFaire(carte.texte);
        terminerAction(b, "Ajouté ✓");
      }),
    );
  }
  if (garderActif && carte.type_affiche !== "ecrit") {
    actions.append(action("Garder cette carte", "garder", (b) => garderCarte(carte, b)));
  }
  return actions;
}

function creerCarte(carte) {
  const article = element("article", undefined, "carte");
  article.dataset.type = carte.type_affiche;
  const tete = element("div", undefined, "carte-tete");
  const etiquette = element("h3", TYPES[carte.type_affiche][0], "etiquette");
  etiquette.prepend(icone(carte.type_affiche));
  tete.append(etiquette);
  if (carte.type_affiche === "question") {
    tete.append(element("p", "On vous pose une question", "bandeau"));
  }
  article.append(tete, texteSurligne(carte.texte));
  if (carte.boutons.length > 0) article.append(...creerReponses(carte, article));
  const trace = element("p", undefined, "trace");
  trace.hidden = true;
  article.append(trace);
  const actions = creerActions(carte);
  if (actions.childElementCount > 0) article.append(actions);
  return article;
}

// « 2 questions · 1 consigne · 3 infos »
function afficherResume() {
  const morceaux = [];
  for (const [type, [un, plusieurs]] of Object.entries(TYPES)) {
    const nombre = zoneCartes.querySelectorAll(`[data-type="${type}"]`).length;
    const nom = nombre > 1 ? plusieurs : type === "ecrit" ? "réponse écrite" : un.toLowerCase();
    if (nombre > 0) morceaux.push(nombre + " " + nom);
  }
  trouver("resume").textContent = morceaux.join(" · ");
  trouver("effacer").hidden = morceaux.length === 0;
  trouver("aucune-carte").hidden = morceaux.length > 0;
}

function signalerQuestion() {
  if (navigator.vibrate) navigator.vibrate([120, 60, 120]);
  // Vider puis remplir : la même phrase est annoncée à chaque nouvelle question.
  alerte.textContent = "";
  setTimeout(() => (alerte.textContent = "On vous pose une question."), 50);
}

// Les nouvelles cartes se placent au début, juste sous le bloc d'entrée.
function ajouterCartes(cartes) {
  zoneCartes.prepend(...cartes.map(creerCarte));
  afficherResume();
  afficherRendezVous();
  if (trouver("panneau-ecouter").hidden) {
    notifier("Nouvelles cartes dans l'onglet Écouter.");
    return;
  }
  // Sur un petit écran, les cartes sont sous le bloc d'entrée : on y va.
  const premiere = zoneCartes.firstElementChild.getBoundingClientRect();
  if (premiere.top >= 0 && premiere.bottom <= window.innerHeight) return;
  const calme = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  trouver("tete-cartes").scrollIntoView({ behavior: calme ? "auto" : "smooth", block: "start" });
}

function afficherCartes(cartes) {
  if (cartes.length === 0) {
    annoncer(RIEN_ENTENDU);
    return;
  }
  ajouterCartes(cartes);
  texteRepeter.textContent =
    cartes[cartes.length - 1].boutons.find(estRepeter) || "Vous pouvez répéter ?";
  annoncer(cartes.length === 1 ? "1 carte." : cartes.length + " cartes.", "discret");
  if (cartes.some((carte) => carte.type_affiche === "question")) signalerQuestion();
}

// Renvoie true si les cartes sont arrivées.
async function envoyer(url, options) {
  annoncer("Analyse en cours…", "attente");
  try {
    const reponse = await fetch(url, options);
    if (!reponse.ok) {
      annoncerErreur(await erreurLisible(reponse));
      return false;
    }
    afficherCartes(await reponse.json());
    return true;
  } catch (_) {
    annoncerErreur("Le serveur ne répond pas. Vérifiez votre connexion, puis réessayez.");
    return false;
  }
}

function envoyerAudio(blob, nom) {
  const donnees = new FormData();
  donnees.append("fichier", blob, nom);
  return envoyer("/transcrire", { method: "POST", body: donnees });
}

function envoyerTexte(texte) {
  return envoyer("/analyser", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ texte }),
  });
}

trouver("formulaire-texte").addEventListener("submit", async (evenement) => {
  evenement.preventDefault();
  const texte = champTexte.value.trim();
  // En cas d'erreur, la phrase reste dans le champ.
  if (texte && (await envoyerTexte(texte)) && champTexte.value.trim() === texte) {
    champTexte.value = "";
  }
});

// Entrée envoie ; Majuscule + Entrée va à la ligne.
for (const champ of [champTexte, trouver("message")]) {
  champ.addEventListener("keydown", (evenement) => {
    if (evenement.key !== "Enter" || evenement.shiftKey || evenement.isComposing) return;
    evenement.preventDefault();
    champ.form.requestSubmit();
  });
}

trouver("exemple").addEventListener("click", () => envoyerTexte(phraseExemple()));

champFichier.addEventListener("change", () => {
  const fichier = champFichier.files[0];
  if (fichier) envoyerAudio(fichier, fichier.name);
  champFichier.value = "";
});

trouver("effacer").addEventListener("click", () => {
  if (!window.confirm("Effacer toutes les cartes et leurs rendez-vous ?")) return;
  zoneCartes.replaceChildren();
  rendezVous.length = 0;
  afficherResume();
  afficherRendezVous();
  annoncer("Cartes effacées.", "discret");
  champTexte.focus({ preventScroll: true }); // le bouton touché n'existe plus
});

// --- Le micro : arrêt par un second appui, ou tout seul au bout de 2 minutes ---

let enregistreur = null;
let demandeMicro = false; // vrai pendant que le navigateur demande l'accès au micro
let minuteur = null;
let chronometre = null;
let arreterNiveau = () => {};

function suspendreEcoute() {
  if (enregistreur && enregistreur.state === "recording") enregistreur.pause();
}

function reprendreEcoute() {
  if (enregistreur && enregistreur.state === "paused") enregistreur.resume();
}

// Une personne sourde ne peut pas entendre que son micro est coupé : on le lui montre.
// Le texte #niveau suit le son en direct, sans être annoncé. Seul le passage à « ne capte
// rien » (et le retour du son) va dans #etat, que le lecteur d'écran annonce.
// Rien n'est enregistré ici : on lit seulement le volume.
function suivreNiveau(flux) {
  if (!window.AudioContext) return () => {};
  const contexte = new AudioContext();
  const analyseur = contexte.createAnalyser();
  analyseur.fftSize = 8192; // environ 170 ms de son : plus que PAS_NIVEAU_MS, donc aucun trou
  contexte.createMediaStreamSource(flux).connect(analyseur);
  contexte.resume().catch(() => {});
  const mesures = new Float32Array(analyseur.fftSize);
  let dernierSon = Date.now();
  let muet = false;

  const horloge = setInterval(() => {
    if (contexte.state !== "running") {
      dernierSon = Date.now(); // pas de mesure possible : on ne dit pas « rien » à tort
      return;
    }
    analyseur.getFloatTimeDomainData(mesures);
    const moyenne = mesures.reduce((somme, x) => somme + x, 0) / mesures.length;
    const variance = mesures.reduce((somme, x) => somme + (x - moyenne) ** 2, 0) / mesures.length;
    const son = Math.sqrt(variance) >= NIVEAU_PRESQUE_NUL;
    if (son) dernierSon = Date.now();
    const message = son ? "Micro : du son arrive." : "Micro : pas de son.";
    if (texteNiveau.textContent !== message) texteNiveau.textContent = message;
    const maintenantMuet = Date.now() - dernierSon >= DELAI_SANS_SON_MS;
    if (maintenantMuet !== muet) {
      muet = maintenantMuet;
      annoncer(muet ? "Le micro ne capte rien." : ENREGISTREMENT);
    }
  }, PAS_NIVEAU_MS);

  return () => {
    clearInterval(horloge);
    texteNiveau.textContent = "";
    contexte.close().catch(() => {});
  };
}

function afficherTemps(debut) {
  const secondes = Math.floor((Date.now() - debut) / 1000);
  texteTemps.textContent = Math.floor(secondes / 60) + ":" + String(secondes % 60).padStart(2, "0");
}

// Le bouton micro : « Enregistrer » au repos, « Arrêter » avec un carré pendant l'écoute.
function afficherMicro(enCours) {
  clearInterval(chronometre);
  boutonEnregistrer.classList.toggle("en-cours", enCours);
  texteEnregistrer.textContent = enCours ? "Arrêter" : "Enregistrer";
  ecoute.hidden = !enCours;
  trouver("onglet-ecouter").classList.toggle("en-cours", enCours);
  if (!enCours) return;
  const debut = Date.now();
  afficherTemps(debut);
  chronometre = setInterval(() => afficherTemps(debut), 250);
}

async function demarrer() {
  if (demandeMicro) return; // double clic : un seul enregistrement
  if (!navigator.mediaDevices || !window.MediaRecorder) {
    annoncerErreur("Ce navigateur ne permet pas d'enregistrer. Envoyez plutôt un fichier.");
    return;
  }
  let flux;
  demandeMicro = true;
  try {
    flux = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (_) {
    annoncerErreur(
      "Sayli n'a pas accès au micro. Autorisez-le dans le navigateur, ou envoyez un fichier.",
    );
    return;
  } finally {
    demandeMicro = false;
  }
  const morceaux = [];
  enregistreur = new MediaRecorder(flux);
  enregistreur.addEventListener("dataavailable", (e) => morceaux.push(e.data));
  enregistreur.addEventListener("stop", () => {
    clearTimeout(minuteur);
    afficherMicro(false);
    arreterNiveau();
    flux.getTracks().forEach((piste) => piste.stop());
    const type = enregistreur.mimeType || "audio/webm";
    enregistreur = null;
    envoyerAudio(new Blob(morceaux, { type }), "enregistrement");
  });
  enregistreur.start();
  minuteur = setTimeout(arreter, DUREE_MAX_MS);
  afficherMicro(true);
  annoncer(ENREGISTREMENT);
  try {
    arreterNiveau = suivreNiveau(flux);
  } catch (_) {
    arreterNiveau = () => {}; // sans mesure du niveau, l'enregistrement marche quand même
  }
}

function arreter() {
  if (enregistreur && enregistreur.state !== "inactive") enregistreur.stop();
}

boutonEnregistrer.addEventListener("click", () => (enregistreur ? arreter() : demarrer()));

// --- Rendez-vous : les dates trouvées dans les cartes, de la plus proche à la plus loin ---

const rendezVous = []; // [{ date, avecHeure, mauvaisJour, lieu, texte, boutons }]

function detail(nom, texte) {
  const ligne = element("p", texte, "detail");
  ligne.prepend(icone(nom));
  return ligne;
}

function afficherRendezVous() {
  trouver("nombre-rdv").textContent = rendezVous.length > 0 ? " · " + rendezVous.length : "";
  trouver("rdv-vide").hidden = rendezVous.length > 0;
  const tries = [...rendezVous].sort((a, b) => a.date - b.date);
  trouver("liste-rdv").replaceChildren(
    ...tries.map((rdv) => {
      const ligne = element("li", undefined, "rdv");
      const infos = element("div", undefined, "rdv-infos");
      const jour = direRendezVous({ ...rdv, avecHeure: false });
      infos.append(element("h3", jour[0].toUpperCase() + jour.slice(1)));
      const heure = rdv.date.getHours() + " h " + String(rdv.date.getMinutes()).padStart(2, "0");
      const details = element("div", undefined, "ligne");
      details.append(detail("horloge", rdv.avecHeure ? heure : "Heure non précisée"));
      if (rdv.lieu) details.append(detail("lieu", rdv.lieu[0].toUpperCase() + rdv.lieu.slice(1)));
      infos.append(details, element("p", "« " + rdv.texte + " »", "doux"), ...avertissement(rdv));
      rdv.boutons.splice(1); // on garde le bouton de la carte, celui de l'onglet est refait
      const deja = rdv.boutons[0].getAttribute("aria-disabled") === "true";
      const ajouter = actionCalendrier(rdv);
      if (deja) terminerAction(ajouter, "Ajouté ✓");
      ligne.append(infos, ajouter);
      return ligne;
    }),
  );
}

// --- À faire ---

const titreAFaire = document.querySelector("#panneau-afaire h2");
titreAFaire.tabIndex = -1; // reçoit le focus quand l'élément touché est supprimé

function compterAFaire() {
  const reste = aFaire.filter((tache) => !tache.fait).length;
  trouver("nombre-afaire").textContent = reste > 0 ? " · " + reste : "";
}

function afficherAFaire() {
  compterAFaire();
  trouver("afaire-vide").hidden = aFaire.length > 0;
  trouver("liste-afaire").replaceChildren(
    ...aFaire.map((tache) => {
      const ligne = element("li");
      const etiquette = element("label", undefined, "case");
      const coche = element("input");
      coche.type = "checkbox";
      coche.checked = tache.fait;
      coche.addEventListener("change", () => {
        tache.fait = coche.checked;
        memoriser("afaire", aFaire);
        compterAFaire();
      });
      etiquette.append(coche, element("span", tache.texte));
      const supprimer = boutonIcone("supprimer", "Supprimer : " + tache.texte, () => {
        aFaire = aFaire.filter((t) => t !== tache);
        memoriser("afaire", aFaire);
        afficherAFaire();
        titreAFaire.focus();
      });
      ligne.append(etiquette, supprimer);
      return ligne;
    }),
  );
}

function ajouterAFaire(texte) {
  if (!aFaire.some((tache) => tache.texte === texte && !tache.fait)) {
    aFaire.push({ texte, fait: false });
    memoriser("afaire", aFaire);
    afficherAFaire();
  }
  notifier("Ajouté dans l'onglet À faire.");
}

// --- Mes phrases ---

const titrePhrases = trouver("titre-phrases");
titrePhrases.tabIndex = -1;

function afficherPhrases() {
  trouver("phrases-vide").hidden = phrases.length > 0;
  trouver("liste-phrases").replaceChildren(
    ...phrases.map((phrase) => {
      const ligne = element("li", undefined, "phrase");
      const avecIcone = (nom, texte, agir) => {
        const noeud = bouton(texte, agir);
        noeud.prepend(icone(nom));
        noeud.setAttribute("aria-label", texte + " : " + phrase);
        return noeud;
      };
      const boutons = element("div", undefined, "ligne");
      boutons.append(
        avecIcone("voix", "Dire", () => direEtNotifier(phrase)),
        avecIcone("montrer", "Montrer", () => ouvrirMontrer(phrase)),
        boutonIcone("supprimer", "Supprimer : " + phrase, () => {
          phrases = phrases.filter((p) => p !== phrase);
          memoriser("phrases", phrases);
          afficherPhrases();
          titrePhrases.focus();
        }),
      );
      ligne.append(element("p", phrase), boutons);
      return ligne;
    }),
  );
}

trouver("formulaire-phrase").addEventListener("submit", (evenement) => {
  evenement.preventDefault();
  const champ = trouver("nouvelle-phrase");
  const phrase = champ.value.trim();
  if (!phrase) return;
  champ.value = "";
  if (phrases.includes(phrase)) return;
  phrases = [...phrases, phrase];
  memoriser("phrases", phrases);
  afficherPhrases();
});

trouver("formulaire-dire").addEventListener("submit", (evenement) => {
  evenement.preventDefault();
  const texte = trouver("message").value.trim();
  if (texte) direEtNotifier(texte);
});

// --- Montrer à la personne (Échap ou la croix ferme : comportement natif de <dialog>) ---

function ouvrirMontrer(phrase) {
  phraseMontree.textContent = phrase;
  reponsePersonne.value = "";
  ecranMontrer.showModal();
  ecranMontrer.scrollTop = 0;
}

trouver("montrer-fermer").addEventListener("click", () => ecranMontrer.close());

trouver("formulaire-montrer").addEventListener("submit", (evenement) => {
  evenement.preventDefault();
  const texte = reponsePersonne.value.trim();
  if (!texte) return;
  ecranMontrer.close();
  choisirOnglet(onglets[0]);
  onglets[0].focus({ preventScroll: true });
  ajouterCartes([{ texte, type_affiche: "ecrit", boutons: [] }]);
});

// --- Taille du texte ---

function appliquerTaille() {
  if (!TAILLES.includes(taille)) taille = TAILLE_DE_DEPART;
  document.documentElement.style.fontSize = taille + "%";
}

function changerTaille(pas) {
  const rang = Math.min(Math.max(TAILLES.indexOf(taille) + pas, 0), TAILLES.length - 1);
  taille = TAILLES[rang];
  appliquerTaille();
  memoriser("taille", taille);
  notifier("Taille du texte : " + (rang + 1) + " sur " + TAILLES.length);
}

trouver("taille-moins").addEventListener("click", () => changerTaille(-1));
trouver("taille-plus").addEventListener("click", () => changerTaille(1));

// --- Garder : seulement si le serveur l'a activé (variable SAYLI_GARDER) ---

async function chargerGardees() {
  const reponse = await fetch("/garder");
  garderActif = reponse.ok;
  sectionGardees.hidden = !garderActif;
  if (!garderActif) return;
  listeGardees.replaceChildren();
  for (const carte of await reponse.json()) {
    const ligne = element("li");
    ligne.append(element("span", carte.texte));
    const supprimer = boutonIcone("supprimer", "Supprimer : " + carte.texte, async () => {
      await fetch("/garder/" + encodeURIComponent(carte.id), { method: "DELETE" });
      await chargerGardees();
      notifier("Carte supprimée.");
      titreAFaire.focus();
    });
    ligne.append(supprimer);
    listeGardees.append(ligne);
  }
}

async function garderCarte(carte, boutonGarder) {
  const reponse = await fetch("/garder", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ texte: carte.texte, etiquette: carte.type_affiche }),
  });
  if (!reponse.ok) {
    notifier(await erreurLisible(reponse));
    return;
  }
  terminerAction(boutonGarder, "Gardée ✓");
  notifier("Carte gardée.");
  await chargerGardees();
}

trouver("tout-effacer").addEventListener("click", async () => {
  if (!window.confirm("Effacer toutes les cartes gardées ?")) return;
  await fetch("/garder", { method: "DELETE" });
  await chargerGardees();
  notifier("Toutes les cartes gardées sont effacées.");
});

chargerGardees().catch(() => {
  sectionGardees.hidden = true;
});

// --- Au démarrage ---

appliquerTaille();
afficherResume();
afficherRendezVous();
afficherPhrases();
afficherAFaire();
