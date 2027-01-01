// Page de Sayli : une conversation. À gauche, les cartes de ce qui est entendu ; à droite,
// mes réponses, que le téléphone peut dire à voix haute.
// Sayli ne répond jamais à la place de la personne : rien n'est dit sans qu'elle l'ait choisi.
// La conversation n'est jamais stockée : elle disparaît quand on ferme la page.
// Seuls la liste « À faire », les phrases prêtes et les réglages sont gardés (localStorage).
// Tout le texte est inséré avec textContent, jamais comme du HTML.
"use strict";

const DUREE_MAX_MS = 120 * 1000;

// Niveau du micro (T55). Même seuil que NIVEAU_PRESQUE_NUL dans voix.py.
const NIVEAU_PRESQUE_NUL = 0.001;
const DELAI_SANS_SON_MS = 3000;
const PAS_NIVEAU_MS = 150;

const RIEN_ENTENDU = "Je n'ai rien entendu. Vérifiez le micro, puis réessayez.";
const ENREGISTREMENT = "Enregistrement en cours. Appuyez sur Arrêter à la fin.";

// Le nom de chaque type. La page montre type_affiche, pas l'étiquette du modèle (T67).
const NOMS_DES_TYPES = {
  question: "Question",
  consigne: "Consigne",
  info: "Info",
  hors_categorie: "Discussion",
  ecrit: "Écrit par la personne", // tapé par elle sur l'écran « Montrer »
};

const PHRASES_DE_DEPART = [
  "Je suis sourde, pouvez-vous me regarder quand vous parlez ?",
  "Parlez plus lentement, s'il vous plaît",
  "Pouvez-vous l'écrire sur mon téléphone ?",
];
const TAILLES = [100, 112.5, 125, 150, 175, 200]; // en % de la taille du navigateur
const TAILLE_DE_DEPART = 125;
const TAILLES_MONTRER = [40, 52, 64, 80]; // en pixels

const trouver = (id) => document.getElementById(id);
const etat = trouver("etat");
const texteNiveau = trouver("niveau");
const filCartes = trouver("cartes");
const alerte = trouver("alerte");
const boutonDescendre = trouver("descendre");
const boutonEnregistrer = trouver("enregistrer");
const texteEnregistrer = trouver("enregistrer-texte");
const ecoute = trouver("ecoute");
const texteTemps = trouver("temps");
const boutonRepeter = trouver("repeter");
const boutonEcrire = trouver("ecrire");
const formulaireEcrire = trouver("formulaire-ecrire");
const champMessage = trouver("message");
const champFichier = trouver("fichier");
const champTexte = trouver("texte");
const panneauPhrases = trouver("panneau-phrases");
const panneauAFaire = trouver("panneau-afaire");
const panneauReglages = trouver("panneau-reglages");
const ecranMontrer = trouver("ecran-montrer");
const phraseMontree = trouver("phrase-montree");
const etatMontrer = trouver("montrer-etat");
const reponsePersonne = trouver("reponse-personne");
const caseVoix = trouver("voix-active");
const sectionGardees = trouver("section-gardees");
const listeGardees = trouver("gardees");

let garderActif = false;

// --- Ce qui reste dans le téléphone ---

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
    annoncerErreur("Ce navigateur ne permet pas de garder vos données. Elles seront perdues.");
  }
}

let phrases = lire("phrases", PHRASES_DE_DEPART);
let aFaire = lire("afaire", []); // [{ texte, fait }]
let voixActive = lire("voix", true);
let taille = lire("taille", TAILLE_DE_DEPART);

// --- Petits outils ---

// genre : "attente" (petit rond qui tourne), "erreur" (encadré), ou rien. "discret" : le
// message est lu par le lecteur d'écran, mais pas affiché, car la page le montre déjà.
function annoncer(message, genre = "") {
  etat.dataset.genre = genre;
  etat.textContent = message;
}

function annoncerErreur(message) {
  annoncer(message, "erreur");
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

// --- Le fil : il descend tout seul, sauf si on est remontée lire ---

let suivreLeBas = true;
let dernierY = 0;

function enBas() {
  const page = document.documentElement;
  return page.scrollHeight - window.innerHeight - window.scrollY < 40;
}

function descendre() {
  const calme = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  suivreLeBas = true;
  boutonDescendre.hidden = true;
  window.scrollTo({
    top: document.documentElement.scrollHeight,
    behavior: calme ? "auto" : "smooth",
  });
}

window.addEventListener("scroll", () => {
  if (enBas()) {
    suivreLeBas = true;
    boutonDescendre.hidden = true;
  } else if (window.scrollY < dernierY) {
    suivreLeBas = false; // seule la personne remonte : la page, elle, ne fait que descendre
  }
  dernierY = window.scrollY;
});
boutonDescendre.addEventListener("click", descendre);

function ajouterAuFil(...noeuds) {
  trouver("accueil").hidden = true;
  filCartes.append(...noeuds);
  if (suivreLeBas) descendre();
  else boutonDescendre.hidden = false;
}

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
  const voix = voixActive ? voixFrancaise() : null;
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

// --- Mes réponses : une bulle à droite, et la voix ---

let derniereReponse = "";

// carte : celle à laquelle je réponds. Elle devient courte et ma bulle se place juste dessous.
// Sans carte, ou si elle a déjà sa réponse, la bulle va à la fin du fil.
function repondre(texte, carte = null) {
  derniereReponse = texte;
  const bulle = element("div", undefined, "bulle");
  bulle.append(element("p", texte, "bulle-texte"));
  if (carte && !carte.classList.contains("repondue")) {
    const avaitLeFocus = carte.contains(document.activeElement);
    compacter(carte);
    carte.after(bulle);
    if (avaitLeFocus) {
      // Le bouton touché n'existe plus : au clavier, on continue depuis la bulle.
      bulle.tabIndex = -1;
      bulle.focus({ preventScroll: true });
    }
    if (suivreLeBas) descendre();
    else bulle.scrollIntoView({ block: "nearest" });
  } else {
    ajouterAuFil(bulle);
  }
  dire(texte, (reussi) => {
    let mention = bulle.querySelector(".bulle-mention");
    if (!mention) {
      mention = element("p", undefined, "bulle-mention");
      bulle.append(mention);
    }
    mention.textContent = reussi ? "dit à voix haute" : "pas dit à voix haute : montrez l'écran";
  });
}

let carteAutre = null; // la carte dont on a touché « Autre… » : mon message y répondra

function ouvrirEcrire(ouvert, carte = null) {
  carteAutre = carte;
  formulaireEcrire.hidden = !ouvert;
  boutonEcrire.setAttribute("aria-expanded", String(ouvert));
  if (ouvert) champMessage.focus();
}

boutonEcrire.addEventListener("click", () => ouvrirEcrire(formulaireEcrire.hidden));
formulaireEcrire.addEventListener("submit", (evenement) => {
  evenement.preventDefault();
  const texte = champMessage.value.trim();
  if (!texte) return;
  champMessage.value = "";
  repondre(texte, carteAutre);
  carteAutre = null;
});

// Un seul « Vous pouvez répéter ? » : il répond à la dernière carte, au « tu » ou au « vous ».
boutonRepeter.addEventListener("click", () =>
  repondre(boutonRepeter.textContent, [...filCartes.querySelectorAll(".carte")].at(-1)),
);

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

function telechargerCalendrier(texte, rendezVous) {
  const fichier = new Blob([fabriquerIcs(texte, rendezVous)], { type: "text/calendar" });
  const lien = element("a");
  lien.href = URL.createObjectURL(fichier);
  lien.download = "rendez-vous.ics";
  lien.click();
  setTimeout(() => URL.revokeObjectURL(lien.href), 60 * 1000);
  annoncer("Fichier téléchargé : ouvrez-le pour l'ajouter.");
}

// « Tu peux répéter ? » ou « Vous pouvez répéter ? » : dans la barre du bas, pas sur la carte.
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

function creerReponses(carte, article) {
  const puce = (libelle) =>
    bouton(
      libelle,
      () => (libelle === "Autre…" ? ouvrirEcrire(true, article) : repondre(libelle, article)),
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
      plus.textContent = ouvrir ? "Moins" : "Plus…";
      plus.setAttribute("aria-expanded", String(ouvrir));
    },
    "puce puce-plus",
  );
  plus.setAttribute("aria-expanded", "false");
  groupe.append(...montrees.map(puce), ...(autres.length > 0 ? [plus, ...autres] : []));
  return groupe;
}

// Une action sur la carte (calendrier, liste) : discrète, avec une icône. Pas une réponse.
function action(texte, icone, agir) {
  const noeud = bouton(
    texte,
    () => {
      if (noeud.getAttribute("aria-disabled") !== "true") agir(noeud);
    },
    "action",
  );
  noeud.prepend(trouver("icone-" + icone).content.cloneNode(true));
  return noeud;
}

// aria-disabled et pas disabled : au clavier, le focus reste sur le bouton.
function terminerAction(noeud, texte) {
  noeud.textContent = texte;
  noeud.setAttribute("aria-disabled", "true");
}

function creerActions(carte) {
  const actions = element("div", undefined, "actions-carte");
  const rendezVous = trouverRendezVous(carte.texte);
  if (rendezVous) {
    actions.append(
      action("Ajouter au calendrier", "calendrier", (b) => {
        telechargerCalendrier(carte.texte, rendezVous);
        terminerAction(b, "Ajouté ✓");
      }),
      // La date comprise est écrite : la personne peut voir une erreur avant d'ajouter.
      element("p", direRendezVous(rendezVous), "date-comprise"),
    );
    const avertissement = avertirMauvaisJour(rendezVous);
    if (avertissement) actions.append(element("p", avertissement, "avertissement"));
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
  article.append(element("h3", NOMS_DES_TYPES[carte.type_affiche], "carte-etiquette"));
  if (carte.type_affiche === "question") {
    article.append(element("p", "On vous pose une question", "bandeau"));
  }
  article.append(texteSurligne(carte.texte));
  if (carte.boutons.length > 0) article.append(creerReponses(carte, article));
  const actions = creerActions(carte);
  if (actions.childElementCount > 0) article.append(actions);
  return article;
}

// Une carte qui a sa réponse devient courte : son étiquette et son texte seulement.
function compacter(article) {
  article.classList.add("repondue");
  for (const reste of article.querySelectorAll(".bandeau, .reponses, .actions-carte")) {
    reste.remove();
  }
}

function signalerQuestion() {
  if (navigator.vibrate) navigator.vibrate([120, 60, 120]);
  // Vider puis remplir : la même phrase est annoncée à chaque nouvelle question.
  alerte.textContent = "";
  setTimeout(() => (alerte.textContent = "On vous pose une question."), 50);
}

function afficherCartes(cartes) {
  if (cartes.length === 0) {
    annoncer(RIEN_ENTENDU);
    return;
  }
  ajouterAuFil(...cartes.map(creerCarte));
  boutonRepeter.textContent =
    cartes.at(-1).boutons.find(estRepeter) || "Vous pouvez répéter ?";
  annoncer(cartes.length === 1 ? "1 carte." : cartes.length + " cartes.", "discret");
  if (cartes.some((carte) => carte.type_affiche === "question")) signalerQuestion();
}

async function envoyer(url, options) {
  panneauReglages.close();
  annoncer("Analyse en cours…", "attente");
  try {
    const reponse = await fetch(url, options);
    if (!reponse.ok) {
      annoncerErreur(await erreurLisible(reponse));
      return;
    }
    afficherCartes(await reponse.json());
  } catch (_) {
    annoncerErreur("Le serveur ne répond pas. Vérifiez votre connexion, puis réessayez.");
  }
}

function envoyerAudio(blob, nom) {
  const donnees = new FormData();
  donnees.append("fichier", blob, nom);
  return envoyer("/transcrire", { method: "POST", body: donnees });
}

trouver("formulaire-texte").addEventListener("submit", (evenement) => {
  evenement.preventDefault();
  const texte = champTexte.value.trim();
  if (!texte) return;
  champTexte.value = "";
  envoyer("/analyser", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ texte }),
  });
});

champFichier.addEventListener("change", () => {
  const fichier = champFichier.files[0];
  if (fichier) envoyerAudio(fichier, fichier.name);
  champFichier.value = "";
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
    texteNiveau.hidden = false;
    const maintenantMuet = Date.now() - dernierSon >= DELAI_SANS_SON_MS;
    if (maintenantMuet !== muet) {
      muet = maintenantMuet;
      annoncer(muet ? "Le micro ne capte rien." : ENREGISTREMENT);
    }
  }, PAS_NIVEAU_MS);

  return () => {
    clearInterval(horloge);
    texteNiveau.hidden = true;
    texteNiveau.textContent = "";
    contexte.close().catch(() => {});
  };
}

function afficherTemps(debut) {
  const secondes = Math.floor((Date.now() - debut) / 1000);
  texteTemps.textContent = Math.floor(secondes / 60) + ":" + String(secondes % 60).padStart(2, "0");
}

// Le bouton micro : « Écouter » au repos, « Arrêter » avec un carré pendant l'écoute.
function afficherMicro(enCours) {
  clearInterval(chronometre);
  boutonEnregistrer.classList.toggle("en-cours", enCours);
  texteEnregistrer.textContent = enCours ? "Arrêter" : "Écouter";
  ecoute.hidden = !enCours;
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

// --- Fenêtres : Échap ou ✕ les ferme (comportement natif de <dialog>) ---

for (const croix of document.querySelectorAll("dialog .fermer")) {
  croix.addEventListener("click", () => croix.closest("dialog").close());
}

// Après une suppression, le bouton touché n'existe plus : le focus va sur la croix.
function garderLeFocus(fenetre) {
  fenetre.querySelector(".fermer").focus();
}

// --- À faire ---

function afficherAFaire() {
  const reste = aFaire.filter((tache) => !tache.fait).length;
  const nombre = trouver("nombre-afaire");
  nombre.hidden = reste === 0;
  nombre.textContent = reste;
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
        const encore = aFaire.filter((t) => !t.fait).length;
        nombre.hidden = encore === 0;
        nombre.textContent = encore;
      });
      etiquette.append(coche, element("span", tache.texte));
      const supprimer = bouton("Supprimer", () => {
        aFaire = aFaire.filter((t) => t !== tache);
        memoriser("afaire", aFaire);
        afficherAFaire();
        garderLeFocus(panneauAFaire);
      });
      supprimer.setAttribute("aria-label", "Supprimer : " + tache.texte);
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
  annoncer("Ajouté à votre liste « À faire ».", "discret");
}

// La barre de défilement est cachée : à la souris, la molette fait défiler les phrases.
trouver("puces").addEventListener(
  "wheel",
  (evenement) => {
    if (evenement.deltaX !== 0) return; // déjà un défilement de côté
    evenement.currentTarget.scrollLeft += evenement.deltaY;
    evenement.preventDefault();
  },
  { passive: false },
);

trouver("ouvrir-afaire").addEventListener("click", () => panneauAFaire.showModal());

// --- Mes phrases ---

function afficherPhrases() {
  trouver("puces").replaceChildren(
    ...phrases.slice(0, 3).map((phrase) => bouton(phrase, () => repondre(phrase), "puce")),
    bouton("Mes phrases…", () => panneauPhrases.showModal(), "puce puce-forte"),
  );
  trouver("liste-phrases").replaceChildren(
    ...phrases.map((phrase) => {
      const ligne = element("li");
      const actions = element("div", undefined, "actions");
      actions.append(
        bouton("Dire à voix haute", () => {
          panneauPhrases.close();
          repondre(phrase);
        }),
        bouton("Montrer", () => {
          panneauPhrases.close();
          ouvrirMontrer(phrase);
        }),
        bouton("Supprimer", () => {
          phrases = phrases.filter((p) => p !== phrase);
          memoriser("phrases", phrases);
          afficherPhrases();
          garderLeFocus(panneauPhrases);
        }),
      );
      for (const b of actions.children) b.setAttribute("aria-label", b.textContent + " : " + phrase);
      ligne.append(element("p", phrase), actions);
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

// --- Montrer à la personne ---

let tailleMontree = 0;

function agrandirPhrase(rang) {
  tailleMontree = rang;
  phraseMontree.style.fontSize = TAILLES_MONTRER[rang] + "px";
}

function ouvrirMontrer(phrase) {
  phraseMontree.textContent = phrase;
  etatMontrer.textContent = "";
  reponsePersonne.value = "";
  agrandirPhrase(0);
  ecranMontrer.showModal();
  ecranMontrer.scrollTop = 0;
}

// Ma dernière réponse ; au début de la conversation, ma première phrase prête.
trouver("montrer").addEventListener("click", () =>
  ouvrirMontrer(derniereReponse || phrases[0] || "Écrivez-moi votre réponse, s'il vous plaît"),
);

// Après la plus grande taille, on revient à la première.
trouver("montrer-plus").addEventListener("click", () =>
  agrandirPhrase((tailleMontree + 1) % TAILLES_MONTRER.length),
);

trouver("montrer-dire").addEventListener("click", () => {
  const lance = dire(phraseMontree.textContent, (reussi) => {
    etatMontrer.textContent = reussi ? "Dit à voix haute" : "Pas dit à voix haute";
  });
  if (!lance) {
    etatMontrer.textContent = voixActive
      ? "Pas de voix française sur cet appareil"
      : "La voix est coupée dans les réglages";
  }
});

trouver("formulaire-montrer").addEventListener("submit", (evenement) => {
  evenement.preventDefault();
  const texte = reponsePersonne.value.trim();
  if (!texte) return;
  ecranMontrer.close();
  ajouterAuFil(creerCarte({ texte, type_affiche: "ecrit", boutons: [] }));
});

// --- Réglages ---

function appliquerTaille() {
  if (!TAILLES.includes(taille)) taille = TAILLE_DE_DEPART;
  document.documentElement.style.fontSize = taille + "%";
  trouver("taille-actuelle").textContent =
    "Taille " + (TAILLES.indexOf(taille) + 1) + " sur " + TAILLES.length;
}

function changerTaille(pas) {
  const rang = Math.min(Math.max(TAILLES.indexOf(taille) + pas, 0), TAILLES.length - 1);
  taille = TAILLES[rang];
  appliquerTaille();
  memoriser("taille", taille);
}

trouver("taille-moins").addEventListener("click", () => changerTaille(-1));
trouver("taille-plus").addEventListener("click", () => changerTaille(1));

caseVoix.addEventListener("change", () => {
  voixActive = caseVoix.checked;
  memoriser("voix", voixActive);
  if (!voixActive && window.speechSynthesis) speechSynthesis.cancel();
});

trouver("ouvrir-reglages").addEventListener("click", () => {
  trouver("aide-voix").textContent = voixFrancaise()
    ? "C'est la voix du téléphone : vos réponses ne sont pas envoyées."
    : "Cet appareil n'a pas de voix française installée : vos réponses sont seulement affichées.";
  panneauReglages.showModal();
});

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
    const supprimer = bouton("Supprimer", async () => {
      await fetch("/garder/" + encodeURIComponent(carte.id), { method: "DELETE" });
      await chargerGardees();
      annoncer("Carte supprimée.");
      garderLeFocus(panneauAFaire);
    });
    supprimer.setAttribute("aria-label", "Supprimer : " + carte.texte);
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
    annoncerErreur(await erreurLisible(reponse));
    return;
  }
  terminerAction(boutonGarder, "Gardée ✓");
  annoncer("Carte gardée.", "discret");
  await chargerGardees();
}

trouver("tout-effacer").addEventListener("click", async () => {
  if (!window.confirm("Effacer toutes les cartes gardées ?")) return;
  await fetch("/garder", { method: "DELETE" });
  await chargerGardees();
  annoncer("Toutes les cartes gardées sont effacées.");
});

chargerGardees().catch(() => {
  sectionGardees.hidden = true;
});

// --- Au démarrage ---

// La hauteur de la barre du bas, pour style.css : un bouton du fil n'est jamais caché dessous.
// Si la barre ou le fil grandit (mention ajoutée, texte agrandi), on reste en bas du fil.
const barre = document.querySelector(".barre");
const observateur = new ResizeObserver(() => {
  document.documentElement.style.setProperty("--hauteur-barre", barre.offsetHeight + "px");
  if (suivreLeBas && filCartes.childElementCount > 0) descendre();
});
observateur.observe(barre);
observateur.observe(filCartes);

caseVoix.checked = voixActive;
appliquerTaille();
afficherPhrases();
afficherAFaire();
