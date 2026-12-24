import csv
from collections import Counter

import pytest

from sayli.donnees.tirage import annotable, compter_deja_tires, contient_indice, main, tirer

# Phrases inventées : aucun extrait de corpus.
LIGNES = [
    {
        "id": f"f_{i:03d}",
        "source": "x",
        "locuteur": f"loc{i % 6}",
        "texte": f"on se voit demain numéro {i}",
    }
    for i in range(60)
] + [{"id": "court", "source": "x", "locuteur": "loc9", "texte": "ouais"}]


def test_annotable():
    assert not annotable("ouais")
    assert annotable("tu viens demain ?")
    assert not annotable("mot " * 31)


def test_au_plus_deux_par_locuteur():
    choisies = tirer(LIGNES, n=10, par_locuteur=2, graine=1)
    assert len(choisies) == 10
    assert max(Counter(c["locuteur"] for c in choisies).values()) <= 2


def test_phrases_trop_courtes_ecartees():
    choisies = tirer(LIGNES, n=12, par_locuteur=2, graine=1)
    assert all(c["id"] != "court" for c in choisies)


def test_reproductible():
    assert tirer(LIGNES, 8, 2, graine=7) == tirer(list(reversed(LIGNES)), 8, 2, graine=7)


def test_pas_assez_de_phrases():
    with pytest.raises(ValueError):
        tirer(LIGNES, n=20, par_locuteur=2, graine=1)


# --- Deuxième tirage (T38) : exclusions, ciblage, fichiers de sortie. ---


# Mini-corpus inventé : 2 sources, des phrases avec et sans indice de consigne.
DING = [
    {"id": f"d_{i:02d}", "source": "ding", "locuteur": f"dl{i % 4}", "texte": texte}
    for i, texte in enumerate(
        [f"le train part à {i} heures pile" for i in range(12)]
        + [f"attends un peu ici numéro {i}" for i in range(4)]
    )
]
MPF = [
    {"id": f"m_{i:02d}", "source": "mpf", "locuteur": f"ml{i % 10}", "texte": texte}
    for i, texte in enumerate(
        [f"on a mangé des crêpes hier soir {i}" for i in range(30)]
        + [f"il faut ranger la cuisine {i}" for i in range(6)]
        + [f"tu peux fermer la porte {i}" for i in range(4)]
    )
]


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("Attends-moi devant la poste", True),
        ("Regarde le ciel ce soir", True),
        ("Il faut partir tôt", True),
        ("faut qu'on y aille", True),
        ("Vous pouvez signer ici", True),
        ("Attendez la fin du film", True),
        ("Regardez par la fenêtre", True),
        ("Venez manger tout de suite", True),
        ("Mettez vos manteaux maintenant", True),
        ("Prenez la deuxième rue", True),
        ("Arrêtez de courir dans le couloir", True),
        ("Écoutez bien la consigne", True),
        ("Donne-moi la carte rouge", True),
        ("lance le dé encore une fois", True),
        ("Pose ton pion sur la case", True),
        ("passe ton tour cette fois", True),
        ("Donnez vos cartes au voisin", True),
        ("Lancez les dés ensemble", True),
        ("Posez la question au meneur", True),
        ("Passez par la case départ", True),
        ("le temps passe très vite ici", True),  # candidate seulement, voir le test suivant
        ("une donnée importante manque encore", False),
        ("ils se posent des questions", False),
        ("j'attends le bus depuis une heure", False),
        ("il comprend tout très vite", False),
        ("les viennoiseries sont chaudes", False),
    ],
)
def test_contient_indice(texte, attendu):
    assert contient_indice(texte) is attendu


def test_indices_proposent_seulement_des_candidates():
    # « passe » peut être un verbe à l'indicatif : la phrase est proposée,
    # c'est l'annotation à l'aveugle qui décidera son étiquette (ici info).
    assert contient_indice("le temps passe très vite ici")


def ecrire_csv(chemin, lignes, colonnes):
    with chemin.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=colonnes, extrasaction="ignore")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)


def lancer(tmp_path, *options):
    ecrire_csv(tmp_path / "ding.csv", DING, ("id", "source", "locuteur", "texte"))
    ecrire_csv(tmp_path / "mpf.csv", MPF, ("id", "source", "locuteur", "texte"))
    sortie = tmp_path / "sortie" / "a_annoter_2.csv"
    modes = tmp_path / "sortie" / "tirage_2_modes.csv"
    main(
        [
            "--ding", str(tmp_path / "ding.csv"), "--mpf", str(tmp_path / "mpf.csv"),
            "--n-ding", "2", "--n-mpf", "6", "--cibler", "4",
            "--sortie", str(sortie), "--modes", str(modes), *options,
        ]
    )  # fmt: skip
    with sortie.open(encoding="utf-8", newline="") as f:
        lecteur = csv.DictReader(f)
        lignes = list(lecteur)
        colonnes = lecteur.fieldnames
    with modes.open(encoding="utf-8", newline="") as f:
        return lignes, colonnes, list(csv.DictReader(f)), sortie.read_bytes()


def test_deuxieme_tirage_colonnes_et_modes(tmp_path, capsys):
    lignes, colonnes, modes, _ = lancer(tmp_path)
    assert colonnes == ["id", "source", "texte"]  # aucune colonne de mode
    assert len(lignes) == 12
    assert sorted(m["id"] for m in modes) == sorted(ligne["id"] for ligne in lignes)
    assert sum(m["mode"] == "cible" for m in modes) == 4
    assert sum(m["mode"] == "aleatoire" for m in modes) == 8
    cibles = {m["id"] for m in modes if m["mode"] == "cible"}
    assert all(contient_indice(ligne["texte"]) for ligne in lignes if ligne["id"] in cibles)
    affiche = capsys.readouterr().out
    assert not any(ligne["texte"] in affiche for ligne in DING + MPF)


def test_deuxieme_tirage_respecte_les_exclusions(tmp_path):
    deja = tmp_path / "a_annoter.csv"
    exclus_par_id = DING[12:14] + MPF[30:33] + MPF[:5]
    ecrire_csv(deja, exclus_par_id, ("id", "source", "texte"))
    pieges = tmp_path / "pieges.csv"
    exclu_par_texte = MPF[36]  # même texte qu'un piège, autre id
    ecrire_csv(
        pieges,
        [{"id": "p99", "texte": exclu_par_texte["texte"].upper(), "attendu": "consigne"}],
        ("id", "texte", "attendu", "piege"),
    )
    lignes, _, _, _ = lancer(tmp_path, "--exclure", str(deja), "--exclure", str(pieges))
    tires = {ligne["id"] for ligne in lignes}
    assert not tires & {ligne["id"] for ligne in exclus_par_id}
    assert exclu_par_texte["id"] not in tires


def test_deuxieme_tirage_plafond_par_locuteur(tmp_path):
    lignes, _, _, _ = lancer(tmp_path)
    locuteurs = {ligne["id"]: ligne["locuteur"] for ligne in DING + MPF}
    assert max(Counter(locuteurs[ligne["id"]] for ligne in lignes).values()) <= 2


def test_deuxieme_tirage_meme_graine_meme_resultat(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    _, _, modes_a, octets_a = lancer(tmp_path / "a")
    _, _, modes_b, octets_b = lancer(tmp_path / "b")
    assert octets_a == octets_b
    assert modes_a == modes_b


def test_deuxieme_tirage_graine_differente(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    _, _, _, octets_a = lancer(tmp_path / "a")
    _, _, _, octets_b = lancer(tmp_path / "b", "--graine", "7")
    assert octets_a != octets_b


def test_deuxieme_tirage_ne_reecrit_pas(tmp_path):
    lancer(tmp_path)
    with pytest.raises(SystemExit):
        lancer(tmp_path)


def test_sortie_ne_peut_pas_etre_un_fichier_exclu(tmp_path):
    deja = tmp_path / "sortie" / "a_annoter_2.csv"
    deja.parent.mkdir()
    ecrire_csv(deja, MPF[:2], ("id", "source", "texte"))
    with pytest.raises(SystemExit):
        lancer(tmp_path, "--exclure", str(deja))


def test_plafond_compte_le_premier_tirage(tmp_path):
    # Premier a_annoter.csv : 2 phrases de ml0 et 1 de ml1, sans colonne locuteur.
    deja = tmp_path / "a_annoter.csv"
    ecrire_csv(deja, [MPF[0], MPF[10], MPF[1]], ("id", "source", "texte"))
    lignes, _, _, _ = lancer(tmp_path, "--exclure", str(deja))
    locuteurs = {ligne["id"]: ligne["locuteur"] for ligne in DING + MPF}
    compte = Counter(locuteurs[ligne["id"]] for ligne in lignes)
    assert compte["ml0"] == 0  # déjà 2 dans le premier tirage : plafond atteint
    assert compte["ml1"] <= 1  # déjà 1 : une seule place
    assert max(compte.values()) <= 2


def test_compter_deja_tires(tmp_path):
    avec_id = tmp_path / "a_annoter.csv"
    ecrire_csv(avec_id, [MPF[0], MPF[10], DING[3]], ("id", "source", "texte"))
    avec_locuteur = tmp_path / "autre.csv"
    ecrire_csv(
        avec_locuteur,
        [{"id": "x1", "locuteur": "ml5", "texte": "phrase inventée de plus"}],
        ("id", "locuteur", "texte"),
    )
    pieges = tmp_path / "pieges.csv"
    ecrire_csv(pieges, [{"id": "p01", "texte": "range ta chambre"}], ("id", "texte"))
    deja = compter_deja_tires([avec_id, avec_locuteur, pieges], DING + MPF)
    assert deja == Counter({"ml0": 2, "dl3": 1, "ml5": 1})
