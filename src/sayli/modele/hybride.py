"""Classement hybride : la règle « ? » d'abord, le modèle pour le reste.

Le « (?) » de MPF veut dire « question supposée » par la personne qui a transcrit :
il ne compte pas comme un « ? ».

Un modèle = tout objet avec predict(liste de textes) -> liste d'étiquettes.
"""

from sayli.texte import normaliser


def finit_par_point_d_interrogation(texte: str) -> bool:
    """Vrai si le texte normalisé finit par « ? », mais pas par « (?) »."""
    texte = normaliser(texte)
    return texte.endswith("?") and not texte.endswith("(?)")


def classer(textes: list[str], modele) -> list[str]:
    """« question » si la règle « ? » s'applique, sinon la prédiction du modèle."""
    normalises = [normaliser(t) for t in textes]
    par_regle = [finit_par_point_d_interrogation(t) for t in normalises]
    restants = [t for t, regle in zip(normalises, par_regle, strict=True) if not regle]
    # Le modèle n'est pas appelé s'il ne reste rien : scikit-learn refuse une liste vide.
    predits = list(modele.predict(restants)) if restants else []
    if len(predits) != len(restants):
        raise ValueError(f"{len(predits)} prédictions pour {len(restants)} phrases")
    suite = iter(predits)
    return ["question" if regle else next(suite) for regle in par_regle]


class ModeleHybride:
    """classer() sous la forme d'un modèle, pour l'utiliser partout où on attend predict()."""

    def __init__(self, modele):
        self.modele = modele

    def predict(self, textes: list[str]) -> list[str]:
        return classer(textes, self.modele)


class RegleR0:
    """Référence R0, la règle seule : « ? » final -> question, sinon info."""

    def predict(self, textes: list[str]) -> list[str]:
        return ["question" if finit_par_point_d_interrogation(t) else "info" for t in textes]
