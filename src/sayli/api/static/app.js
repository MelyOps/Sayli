// Page de Sayli : enregistrer ou envoyer un audio, afficher les cartes et leurs boutons.
// Sayli ne répond jamais à la place de la personne : un bouton ne fait qu'afficher
// en très grand la réponse qu'elle a choisie, pour la montrer à l'interlocuteur.
// Tout le texte est inséré avec textContent, jamais comme du HTML.
"use strict";

const DUREE_MAX_MS = 120 * 1000;

// Niveau du micro (T55). Même seuil que NIVEAU_PRESQUE_NUL dans voix.py.
const NIVEAU_PRESQUE_NUL = 0.001;
const DELAI_SANS_SON_MS = 3000;
const PAS_NIVEAU_MS = 150;

const RIEN_ENTENDU = "Je n'ai rien entendu. Vérifiez le micro, puis réessayez.";
const ENREGISTREMENT = "Enregistrement en cours. Appuyez sur Arrêter à la fin.";

const etat = document.getElementById("etat");
const texteNiveau = document.getElementById("niveau");
const zoneCartes = document.getElementById("cartes");
const boutonEnregistrer = document.getElementById("enregistrer");
const champFichier = document.getElementById("fichier");
const formulaireTexte = document.getElementById("formulaire-texte");
const champTexte = document.getElementById("texte");
const dialogue = document.getElementById("reponse");
const texteReponse = document.getElementById("reponse-texte");
const formulaireAutre = document.getElementById("formulaire-autre");
const champAutre = document.getElementById("autre");
const sectionGardees = document.getElementById("section-gardees");
const listeGardees = document.getElementById("gardees");

const TYPES = {
  question: "Question",
  consigne: "Consigne",
  info: "Info",
  hors_categorie: "Discussion",
};

let garderActif = false;

function annoncer(message) {
  etat.textContent = message;
}

async function erreurLisible(reponse) {
  try {
    const corps = await reponse.json();
    if (typeof corps.detail === "string") return corps.detail;
  } catch (_) {
    // corps non JSON : message générique ci-dessous
  }
  return "Une erreur est survenue (" + reponse.status + ").";
}

function element(balise, texte, classe) {
  const noeud = document.createElement(balise);
  if (texte !== undefined) noeud.textContent = texte;
  if (classe) noeud.className = classe;
  return noeud;
}

function montrerReponse(texte) {
  formulaireAutre.hidden = true;
  texteReponse.textContent = texte;
  dialogue.showModal();
  document.getElementById("fermer").focus();
}

function demanderAutre() {
  texteReponse.textContent = "";
  champAutre.value = "";
  formulaireAutre.hidden = false;
  dialogue.showModal();
  champAutre.focus();
}

function afficherCartes(cartes) {
  zoneCartes.replaceChildren();
  if (cartes.length === 0) {
    annoncer(RIEN_ENTENDU);
    return;
  }
  for (const carte of cartes) {
    const article = element("article", undefined, "carte");
    article.append(element("p", carte.texte, "carte-texte"));
    article.append(element("p", "Type : " + TYPES[carte.type_affiche], "carte-etiquette"));
    const reponses = element("div", undefined, "reponses");
    reponses.setAttribute("role", "group");
    reponses.setAttribute("aria-label", "Réponses possibles");
    for (const libelle of carte.boutons) {
      const bouton = element("button", libelle);
      bouton.type = "button";
      bouton.addEventListener("click", () =>
        libelle === "Autre…" ? demanderAutre() : montrerReponse(libelle),
      );
      reponses.append(bouton);
    }
    article.append(reponses);
    if (garderActif) {
      const garder = element("button", "Garder cette carte", "garder");
      garder.type = "button";
      garder.addEventListener("click", () => garderCarte(carte, garder));
      article.append(garder);
    }
    zoneCartes.append(article);
  }
  annoncer(cartes.length === 1 ? "1 carte." : cartes.length + " cartes.");
}

async function envoyer(url, options) {
  annoncer("Analyse en cours…");
  try {
    const reponse = await fetch(url, options);
    if (!reponse.ok) {
      annoncer(await erreurLisible(reponse));
      return;
    }
    afficherCartes(await reponse.json());
  } catch (_) {
    annoncer("Le serveur ne répond pas.");
  }
}

function envoyerAudio(blob, nom) {
  const donnees = new FormData();
  donnees.append("fichier", blob, nom);
  return envoyer("/transcrire", { method: "POST", body: donnees });
}

formulaireTexte.addEventListener("submit", (evenement) => {
  evenement.preventDefault();
  const texte = champTexte.value.trim();
  if (!texte) return;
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

// Enregistrement au micro : arrêt par un second appui, ou tout seul au bout de 2 minutes.
let enregistreur = null;
let minuteur = null;
let arreterNiveau = () => {};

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

async function demarrer() {
  if (!navigator.mediaDevices || !window.MediaRecorder) {
    annoncer("Ce navigateur ne permet pas d'enregistrer. Envoyez un fichier audio.");
    return;
  }
  let flux;
  try {
    flux = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (_) {
    annoncer("Micro refusé ou absent.");
    return;
  }
  const morceaux = [];
  enregistreur = new MediaRecorder(flux);
  enregistreur.addEventListener("dataavailable", (e) => morceaux.push(e.data));
  enregistreur.addEventListener("stop", () => {
    arreterNiveau();
    flux.getTracks().forEach((piste) => piste.stop());
    const type = enregistreur.mimeType || "audio/webm";
    enregistreur = null;
    envoyerAudio(new Blob(morceaux, { type }), "enregistrement");
  });
  enregistreur.start();
  minuteur = setTimeout(arreter, DUREE_MAX_MS);
  boutonEnregistrer.textContent = "Arrêter";
  boutonEnregistrer.setAttribute("aria-pressed", "true");
  annoncer(ENREGISTREMENT);
  try {
    arreterNiveau = suivreNiveau(flux);
  } catch (_) {
    arreterNiveau = () => {}; // sans mesure du niveau, l'enregistrement marche quand même
  }
}

function arreter() {
  clearTimeout(minuteur);
  boutonEnregistrer.textContent = "Enregistrer";
  boutonEnregistrer.setAttribute("aria-pressed", "false");
  if (enregistreur && enregistreur.state !== "inactive") enregistreur.stop();
}

boutonEnregistrer.addEventListener("click", () => (enregistreur ? arreter() : demarrer()));

// La fenêtre de réponse : Échap ou Fermer la ferme (comportement natif de <dialog>).
document.getElementById("fermer").addEventListener("click", () => dialogue.close());
formulaireAutre.addEventListener("submit", (evenement) => {
  evenement.preventDefault();
  const texte = champAutre.value.trim();
  if (texte) montrerReponse(texte);
});

// Garder : seulement si le serveur l'a activé (variable SAYLI_GARDER).
async function chargerGardees() {
  const reponse = await fetch("/garder");
  garderActif = reponse.ok;
  sectionGardees.hidden = !garderActif;
  if (!garderActif) return;
  listeGardees.replaceChildren();
  for (const carte of await reponse.json()) {
    const ligne = element("li");
    ligne.append(element("span", carte.texte));
    const supprimer = element("button", "Supprimer");
    supprimer.type = "button";
    supprimer.setAttribute("aria-label", "Supprimer : " + carte.texte);
    supprimer.addEventListener("click", async () => {
      await fetch("/garder/" + encodeURIComponent(carte.id), { method: "DELETE" });
      await chargerGardees();
      annoncer("Carte supprimée.");
    });
    ligne.append(supprimer);
    listeGardees.append(ligne);
  }
}

async function garderCarte(carte, bouton) {
  const reponse = await fetch("/garder", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ texte: carte.texte, etiquette: carte.type_affiche }),
  });
  if (!reponse.ok) {
    annoncer(await erreurLisible(reponse));
    return;
  }
  bouton.disabled = true;
  bouton.textContent = "Gardée";
  annoncer("Carte gardée.");
  await chargerGardees();
}

document.getElementById("tout-effacer").addEventListener("click", async () => {
  if (!window.confirm("Effacer toutes les cartes gardées ?")) return;
  await fetch("/garder", { method: "DELETE" });
  await chargerGardees();
  annoncer("Toutes les cartes gardées sont effacées.");
});

chargerGardees().catch(() => {
  sectionGardees.hidden = true;
});
