import pytest

from parking.assistant import parse_request


@pytest.mark.parametrize("text,kind,profile,minimum,limit", [
    ("Maximiser le nombre de places.", "select", "A", None, None),
    ("Ajouter 3 places réservées aux PMR.", "pmr", "C", 5, None),
    ("Améliorer la circulation des véhicules.", "select", "B", None, None),
    ("Comparer les trois meilleures implantations.", "compare", None, None, 3),
    ("Je veux le plus de places possible", "select", "A", None, None),
    ("Peux-tu fluidifier le trafic ?", "select", "B", None, None),
    ("FACILITER LA CIRCULATION", "select", "B", None, None),
    ("Optimiser les places PMR", "select", "C", None, None),
    ("Améliorer l’accès PMR", "select", "C", None, None),
    ("Rechercher le meilleur compromis global", "select", "D", None, None),
    ("Affiche la variante D", "select", "D", None, None),
    ("Afficher la meilleure solution globale", "select", "D", None, None),
    ("Bonjour, ajoute-moi une place P.M.R. s’il te plaît !", "pmr", "C", 3, None),
    ("Rajoute trois places pour les personnes à mobilité réduite", "pmr", "C", 5, None),
    ("trois places PMR de plus", "pmr", "C", 5, None),
    ("Je veux que tu ajoutes 3 places PMR", "pmr", "C", 5, None),
    ("+3 places PMR", "pmr", "C", 5, None),
    ("PMR +3", "pmr", "C", 5, None),
    ("Augmenter le nombre de places PMR de 3", "pmr", "C", 5, None),
    ("Je voudrais 3 places PMR", "pmr", "C", 3, None),
    ("Prévoir au moins une place PMR", "pmr", "C", 1, None),
    ("Fixe le minimum de places PMR à dix-huit", "pmr", "C", 18, None),
    ("Passe à 20 places PMR", "pmr", "C", 20, None),
    ("PMR 0", "pmr", "C", 0, None),
    ("Peux-tu comparer les meilleures variantes ?", "compare", None, None, None),
    ("Comparer les 2 meilleurs plans", "compare", None, None, 2),
    ("Afficher les 3 meilleures", "compare", None, None, 3),
    ("top 4", "compare", None, None, 4),
    ("Aide", "help", None, None, None),
])
def test_french_commands(text, kind, profile, minimum, limit):
    request = parse_request(text, current_pmr=2)
    assert (request.kind, request.profile, request.minimum, request.limit) == (kind, profile, minimum, limit)
    assert request.message


@pytest.mark.parametrize("text", [
    "", "ajoute", "prévoir trois places", "ajoute des places PMR", "ajoute 3 ou 4 places PMR",
    "ajoute 19 places PMR", "minimum de 21 places PMR", "ajoute 0 place PMR",
    "prévoir 2,5 places PMR", ".5 places PMR", "ajoute -1 place PMR", "ajouter 3 PMR et comparer les variantes",
    "maximiser la capacité ou améliorer la circulation", "ne pas ajouter 3 places PMR",
    "N’ajoute surtout pas deux places PMR", "comparer 5 variantes", "compare une variante",
    "compare A et C", "import os", "ajoute " + "1" * 500 + " places PMR",
])
def test_ambiguous_or_invalid_requests_do_not_change_the_plan(text):
    request = parse_request(text, current_pmr=2)
    assert request.kind == "invalid"
    assert request.minimum is request.limit is request.profile is None
    assert request.message


def test_chained_relative_and_absolute_changes():
    add = parse_request("Ajouter 3 places PMR", current_pmr=4)
    assert add.minimum == 7
    set_minimum = parse_request("Prévoir 3 places PMR", current_pmr=add.minimum)
    assert set_minimum.minimum == 3
