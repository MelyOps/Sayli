from sayli.evaluation.annoter import annoter, deja_annotees

PHRASES = [
    {"id": "1", "texte": "tu viens demain ?"},
    {"id": "2", "texte": "fermez la fenêtre"},
    {"id": "3", "texte": "le bus est en retard"},
]


def fausses_touches(*touches):
    suite = iter(touches)
    return lambda _invite: next(suite)


def test_annote_tout(tmp_path):
    sortie = tmp_path / "a.csv"
    n = annoter(PHRASES, sortie, fausses_touches("q", "c", "i"), lambda _t: None)
    assert n == 3
    assert deja_annotees(sortie) == {"1": "question", "2": "consigne", "3": "info"}


def test_touche_inconnue_redemandee(tmp_path):
    sortie = tmp_path / "a.csv"
    annoter(PHRASES[:1], sortie, fausses_touches("z", "Q"), lambda _t: None)
    assert deja_annotees(sortie) == {"1": "question"}


def test_quitter_puis_reprendre(tmp_path):
    sortie = tmp_path / "a.csv"
    annoter(PHRASES, sortie, fausses_touches("q", "x"), lambda _t: None)
    assert deja_annotees(sortie) == {"1": "question"}
    annoter(PHRASES, sortie, fausses_touches("h", "i"), lambda _t: None)
    assert deja_annotees(sortie) == {"1": "question", "2": "hors_categorie", "3": "info"}
    assert sortie.read_text(encoding="utf-8").count("id,etiquette") == 1
