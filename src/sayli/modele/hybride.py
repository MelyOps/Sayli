"""Classement hybride : la règle « ? » d'abord, le modèle pour le reste.

Le « (?) » de MPF veut dire « question supposée » par la personne qui a transcrit :
il ne compte pas comme un « ? ».

Avec regles=True (T66, désactivé par défaut), des règles de mots retirent les fausses
consignes. La règle « ? » passe toujours avant elles.

Un modèle = tout objet avec predict(liste de textes) -> liste d'étiquettes. Avec
regles=True, il lui faut aussi classes_ et predict_proba, comme dans scikit-learn.
"""

from sayli.modele.garde_consigne import (
    a_un_signe_de_demande,
    enlever_marqueurs,
    est_exclamation_sans_verbe,
    est_reaction,
)
from sayli.texte import normaliser


def finit_par_point_d_interrogation(texte: str) -> bool:
    """Vrai si le texte normalisé finit par « ? », mais pas par « (?) »."""
    texte = normaliser(texte)
    return texte.endswith("?") and not texte.endswith("(?)")


def classer(textes: list[str], modele, regles: bool = False) -> list[str]:
    """« question » si la règle « ? » s'applique, sinon la prédiction du modèle.

    regles=True ajoute les règles de la T66 après la règle « ? » (voir _classer_avec_regles).
    Désactivé par défaut : la production ne change pas avant la décision de la gate.
    """
    normalises = [normaliser(t) for t in textes]
    par_regle = [finit_par_point_d_interrogation(t) for t in normalises]
    restants = [t for t, regle in zip(normalises, par_regle, strict=True) if not regle]
    predits = _classer_avec_regles(restants, modele) if regles else _predire(restants, modele)
    suite = iter(predits)
    return ["question" if regle else next(suite) for regle in par_regle]


def _predire(textes: list[str], modele) -> list[str]:
    # Le modèle n'est pas appelé s'il ne reste rien : scikit-learn refuse une liste vide.
    predits = list(modele.predict(textes)) if textes else []
    if len(predits) != len(textes):
        raise ValueError(f"{len(predits)} prédictions pour {len(textes)} phrases")
    return predits


def _classer_avec_regles(textes: list[str], modele) -> list[str]:
    """Les règles de la T66, sur des textes qui ne finissent pas par « ? ».

    1. Les marqueurs du début (« du coup », « bon »…) sont enlevés, pour classer seulement.
    2. Une réaction ou une exclamation sans verbe conjugué donne hors_categorie.
    3. Une consigne prédite sans signe de demande devient info ou hors_categorie, la plus
       probable des deux. Aucune consigne n'est jamais ajoutée.
    """
    courts = [enlever_marqueurs(t) for t in textes]
    reactions = [
        est_reaction(t) or est_exclamation_sans_verbe(c)
        for t, c in zip(textes, courts, strict=True)
    ]
    a_predire = [c for c, reaction in zip(courts, reactions, strict=True) if not reaction]
    predits = _predire(a_predire, modele)
    fausses = [
        i
        for i, (texte, etiquette) in enumerate(zip(a_predire, predits, strict=True))
        if etiquette == "consigne" and not a_un_signe_de_demande(texte)
    ]
    if fausses:
        remplacantes = _info_ou_hors_categorie([a_predire[i] for i in fausses], modele)
        for i, etiquette in zip(fausses, remplacantes, strict=True):
            predits[i] = etiquette
    suite = iter(predits)
    return ["hors_categorie" if reaction else next(suite) for reaction in reactions]


def _info_ou_hors_categorie(textes: list[str], modele) -> list[str]:
    """La plus probable des deux classes, selon predict_proba (info si égalité)."""
    classes = [str(c) for c in modele.classes_]
    info, hors = classes.index("info"), classes.index("hors_categorie")
    return [
        "info" if ligne[info] >= ligne[hors] else "hors_categorie"
        for ligne in modele.predict_proba(textes)
    ]


class ModeleHybride:
    """classer() sous la forme d'un modèle, pour l'utiliser partout où on attend predict()."""

    def __init__(self, modele, regles: bool = False):
        self.modele = modele
        self.regles = regles

    def predict(self, textes: list[str]) -> list[str]:
        return classer(textes, self.modele, self.regles)


class RegleR0:
    """Référence R0, la règle seule : « ? » final -> question, sinon info."""

    def predict(self, textes: list[str]) -> list[str]:
        return ["question" if finit_par_point_d_interrogation(t) else "info" for t in textes]
