"""La normalisation unique de Sayli : la même à l'entraînement, dans la gate et dans l'API.

Si chaque étape nettoyait le texte à sa façon, le modèle verrait en production des
phrases écrites autrement que celles qu'il a apprises.
"""


def normaliser(texte: str) -> str:
    """Espaces insécables -> espaces, espaces multiples -> un seul, rien aux extrémités.

    split() sans argument coupe sur tous les blancs, dont \\u00a0 et \\u202f (les espaces
    insécables du français, avant « ? »). La ponctuation et la casse sont gardées.
    """
    return " ".join(texte.split())
