"""Le découpage en cartes : trop long ET trop coupé (T57). Phrases inventées."""

import pytest

from sayli.produit.decoupage import MOTS_MAX, Carte, Mot, Segment, decouper, fin_de_phrase

RECIT = (
    "Ce matin j'ai raté mon bus, après il a plu, du coup je suis arrivée trempée, "
    "et là le chat du voisin était sur mon bureau, on a rigolé, et on a fini à 16 h"
)


def textes(cartes):
    return [c.texte for c in cartes]


def parle(texte):
    """Un segment avec le temps de chaque mot : 0,2 s par mot, et « [1.5] » = 1,5 s de silence."""
    mots, temps = [], 0.0
    for morceau in texte.split():
        if morceau.startswith("["):
            temps += float(morceau.strip("[]"))
            continue
        mots.append(Mot(temps, temps + 0.2, f" {morceau}"))
        temps += 0.2
    return Segment(0.0, temps, "".join(m.texte for m in mots), tuple(mots))


def ecrit(texte):
    """Comme /analyser : un texte sans aucun temps."""
    return textes(decouper([Segment(0.0, 0.0, texte)]))


def test_deux_phrases_dans_un_segment():
    cartes = decouper([Segment(0.0, 3.0, "Tu viens ce soir ? Prends ton manteau.")])
    assert textes(cartes) == ["Tu viens ce soir ?", "Prends ton manteau."]


def test_phrase_coupee_sur_deux_segments():
    cartes = decouper([Segment(0.0, 1.0, "Le bus est"), Segment(1.1, 2.0, "en retard.")])
    assert cartes == [Carte("Le bus est en retard.", 0.0, 2.0)]


def test_longue_pause_coupe_sans_ponctuation():
    cartes = decouper(
        [Segment(0.0, 1.0, "attends deux minutes"), Segment(2.5, 3.5, "je reviens vite")]
    )
    assert textes(cartes) == ["attends deux minutes", "je reviens vite"]
    assert cartes[1].debut == 2.5


def test_courte_pause_ne_coupe_pas():
    cartes = decouper([Segment(0.0, 1.0, "attends"), Segment(1.3, 2.0, "deux minutes")])
    assert textes(cartes) == ["attends deux minutes"]


def test_abreviations_et_points_de_suspension():
    cartes = decouper([Segment(0.0, 4.0, "M. Martin euh... il arrive. Merci !")])
    assert textes(cartes) == ["M. Martin euh... il arrive.", "Merci !"]


def test_nombre_decimal_et_point_interrogation_separe():
    cartes = decouper([Segment(0.0, 3.0, "Ça fait 12.50 euros. Vous payez par carte ?")])
    assert textes(cartes) == ["Ça fait 12.50 euros.", "Vous payez par carte ?"]


def test_segments_vides():
    assert decouper([]) == []
    assert decouper([Segment(0.0, 1.0, "   ")]) == []


def test_fin_de_phrase():
    assert fin_de_phrase("?")
    assert fin_de_phrase("demain.")
    assert not fin_de_phrase("Mme.")
    assert not fin_de_phrase("euh…")


# --- Règle b : les vraies pauses, entre deux mots ---


def test_pause_au_milieu_d_un_segment():
    cartes = decouper([parle("on a raté le bus [1] il pleuvait beaucoup trop")])
    assert textes(cartes) == ["on a raté le bus", "il pleuvait beaucoup trop"]
    assert cartes[0].fin == pytest.approx(1.0)
    assert cartes[1].debut == pytest.approx(2.0)


def test_le_seuil_de_pause_est_un_parametre():
    segment = parle("on a raté le bus [0.4] il pleuvait beaucoup trop")
    assert len(decouper([segment], pause=0.3)) == 2
    assert len(decouper([segment], pause=0.5)) == 1


def test_recit_avec_deux_pauses_donne_trois_cartes():
    avec_pauses = RECIT.replace("plu, du", "plu, [1] du").replace("bureau, on", "bureau, [1] on")
    assert textes(decouper([parle(avec_pauses)])) == [
        "Ce matin j'ai raté mon bus, après il a plu,",
        "du coup je suis arrivée trempée, et là le chat du voisin était sur mon bureau,",
        "on a rigolé, et on a fini à 16 h",
    ]


@pytest.mark.parametrize(
    "hesitation",
    [
        "je [1] voudrais un café",  # 1 mot avant
        "je voudrais un café [1] bien chaud",  # 2 mots après
        "tu viens avec nous demain [1] ?",  # le « ? » isolé n'est pas un mot
    ],
)
def test_hesitation_ne_fait_pas_de_carte_minuscule(hesitation):
    assert len(decouper([parle(hesitation)])) == 1


@pytest.mark.parametrize(
    "texte",
    [
        "le train part à 9 [1] heures ce matin",
        "le train part ce matin à [1] 9 heures",
        "le train part à 9 h [1] 30 ce matin",
        "il reste encore trente [1] minutes à attendre",
        "il reste encore vingt-deux [1] minutes à attendre",
        "ça coûte presque 1 [1] 000 euros en tout",
    ],
)
def test_jamais_entre_un_nombre_et_son_mot(texte):
    assert len(decouper([parle(texte)])) == 1


def test_on_peut_couper_apres_une_heure():
    cartes = decouper([parle("on a fini à 16 h [1] le chat dormait encore")])
    assert textes(cartes) == ["on a fini à 16 h", "le chat dormait encore"]


def test_une_phrase_entiere_peut_etre_courte():
    cartes = decouper([parle("Merci. [1] Tu viens ? [1] On part dans une minute.")])
    assert textes(cartes) == ["Merci.", "Tu viens ?", "On part dans une minute."]


def test_question_courte_jamais_coupee_a_une_pause():
    cartes = decouper([parle("Est-ce que vous avez… [1.5] votre carte vitale ?")])
    assert textes(cartes) == ["Est-ce que vous avez… votre carte vitale ?"]


def test_long_recit_qui_finit_par_une_question_coupe_a_la_pause():
    debut = "hier on a marché longtemps sous la pluie avec les enfants et le chien"
    fin = "alors ce soir on reste au chaud, tu veux venir ?"
    assert len(f"{debut} {fin}".split()) > MOTS_MAX
    assert textes(decouper([parle(f"{debut} [1.5] {fin}")])) == [debut, fin]


# --- Règle c : la virgule, quand la carte est trop longue ---


def test_recit_sans_temps_coupe_a_la_virgule_du_milieu():
    cartes = ecrit(RECIT)
    assert cartes == [
        "Ce matin j'ai raté mon bus, après il a plu, du coup je suis arrivée trempée,",
        "et là le chat du voisin était sur mon bureau, on a rigolé, et on a fini à 16 h",
    ]
    assert " ".join(cartes) == RECIT


def test_carte_de_20_mots_pas_coupee():
    vingt = "mot " * 9 + "mot, " + "mot " * 9 + "fin"
    assert len(vingt.split()) == MOTS_MAX
    assert ecrit(vingt) == [vingt]
    assert len(ecrit(vingt + " ici")) == 2


def test_on_recommence_tant_que_c_est_trop_long():
    long = ", ".join(["on a encore marché sous la pluie"] * 8)  # 56 mots
    cartes = ecrit(long)
    assert all(len(c.split()) <= MOTS_MAX for c in cartes)
    assert " ".join(cartes) == long


def test_sans_virgule_la_carte_reste_longue():
    assert len(ecrit("mot " * 40)) == 1


def test_pas_de_carte_minuscule_a_la_virgule():
    assert len(ecrit("Bon, " + "mot " * 25 + "fin, voilà")) == 1


def test_question_longue_jamais_coupee_a_la_virgule():
    question = (
        "Si on part tôt demain matin, avant que la route soit pleine, avec les vélos et les "
        "sacs dans la voiture, tu crois qu'on arrivera avant midi ?"
    )
    assert ecrit(question) == [question]


# --- Le texte reste celui de Whisper ---


def test_signes_separes_par_whisper_recolles():
    mots = (
        Mot(0, 0.2, " Tu"),
        Mot(0.2, 0.4, " viens\u00a0?"),
        Mot(1, 1.2, " Oui"),
        Mot(1.2, 1.2, "."),
    )
    cartes = decouper([Segment(0, 1.2, " Tu viens\u00a0? Oui.", mots)])
    assert cartes == [Carte("Tu viens ?", 0, 0.4), Carte("Oui.", 1, 1.2)]


def test_mots_differents_du_texte_le_texte_gagne():
    mots = (Mot(0, 0.2, " on"), Mot(3, 3.2, " arrive"))
    cartes = decouper([Segment(0, 4, "on arrive dans dix minutes", mots)])
    assert cartes == [Carte("on arrive dans dix minutes", 0, 4)]
