from sayli.produit.decoupage import Carte, Segment, decouper, fin_de_phrase


def textes(cartes):
    return [c.texte for c in cartes]


def test_deux_phrases_dans_un_segment():
    cartes = decouper([Segment(0.0, 3.0, "Tu viens ce soir ? Prends ton manteau.")])
    assert textes(cartes) == ["Tu viens ce soir ?", "Prends ton manteau."]


def test_phrase_coupee_sur_deux_segments():
    cartes = decouper([Segment(0.0, 1.0, "Le bus est"), Segment(1.1, 2.0, "en retard.")])
    assert cartes == [Carte("Le bus est en retard.", 0.0, 2.0)]


def test_longue_pause_coupe_sans_ponctuation():
    cartes = decouper([Segment(0.0, 1.0, "attends"), Segment(2.5, 3.5, "je reviens")])
    assert textes(cartes) == ["attends", "je reviens"]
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
