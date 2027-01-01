// Mode clair ou sombre. Chargé avant l'affichage de la page : pas d'éclair blanc en mode sombre.
// Sans choix, la page suit le système. Le choix de la personne est gardé dans le navigateur.
"use strict";

(() => {
  const CLE = "sayli.theme";
  const systeme = window.matchMedia("(prefers-color-scheme: dark)");
  let choix = null;
  try {
    choix = localStorage.getItem(CLE);
  } catch (_) {
    // stockage bloqué : on suit le système
  }
  if (choix !== "clair" && choix !== "sombre") choix = null;

  function appliquer() {
    const theme = choix || (systeme.matches ? "sombre" : "clair");
    document.documentElement.dataset.theme = theme;
    const bouton = document.getElementById("theme");
    if (!bouton) return;
    bouton.setAttribute(
      "aria-label",
      theme === "sombre" ? "Passer en mode clair" : "Passer en mode sombre",
    );
  }

  appliquer();
  systeme.addEventListener("change", appliquer);
  document.addEventListener("DOMContentLoaded", () => {
    appliquer();
    document.getElementById("theme").addEventListener("click", () => {
      choix = document.documentElement.dataset.theme === "sombre" ? "clair" : "sombre";
      try {
        localStorage.setItem(CLE, choix);
      } catch (_) {
        // le choix vaut alors pour cette visite seulement
      }
      appliquer();
    });
  });
})();
