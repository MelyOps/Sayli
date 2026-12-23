import importlib

import pytest


@pytest.mark.parametrize(
    "module", ["sayli", "sayli.donnees", "sayli.evaluation", "sayli.modele", "sayli.voix"]
)
def test_paquets_importables(module):
    assert importlib.import_module(module).__doc__
