from sayli.donnees.ding import ecrire_csv, lire_amr

# Mini-fichier AMR inventé, au même format que ding-01 (aucune vraie phrase du corpus).
EXEMPLE = """# ::id 0001R
# ::snt   on commence par qui
# ::save-date Tue May 06, 2025 09:50
(c / commencer)

# ::id 0002Y
# ::snt tu veux du bois ?
(v / vouloir)

# ::id 0003B
# ::snt
(v / vide)
"""


def test_lire_amr(tmp_path):
    fichier = tmp_path / "ding9-1.amr"
    fichier.write_text(EXEMPLE, encoding="utf-8")

    phrases = lire_amr(fichier)

    assert [p["texte"] for p in phrases] == ["on commence par qui", "tu veux du bois ?"]
    assert phrases[0]["id"] == "ding9-1_0001"
    assert phrases[0]["locuteur"] == "ding9_R"
    assert phrases[1]["locuteur"] == "ding9_Y"
    assert all(p["source"] == "ding-01" for p in phrases)


def test_phrase_vide_ignoree(tmp_path):
    fichier = tmp_path / "ding9-1.amr"
    fichier.write_text(EXEMPLE, encoding="utf-8")
    assert len(lire_amr(fichier)) == 2


def test_ecrire_csv(tmp_path):
    sortie = tmp_path / "sous_dossier" / "ding.csv"
    ligne = {"source": "ding-01", "fichier": "f", "id": "f_1", "locuteur": "d_R", "texte": "a, b"}
    ecrire_csv([ligne], sortie)
    contenu = sortie.read_text(encoding="utf-8").splitlines()
    assert contenu[0] == "source,fichier,id,locuteur,texte"
    assert contenu[1] == 'ding-01,f,f_1,d_R,"a, b"'
