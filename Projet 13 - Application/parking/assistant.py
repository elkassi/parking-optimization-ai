"""Commandes locales en français. Seule une demande entière et comprise peut agir."""
from dataclasses import dataclass
import re
from typing import Literal
import unicodedata


@dataclass(frozen=True)
class Request:
    kind: Literal["select", "pmr", "compare", "help", "invalid"]
    profile: Literal["A", "B", "C", "D"] | None = None
    minimum: int | None = None
    limit: int | None = None
    message: str = ""


_HELP = (
    "Essayez « Maximiser le nombre de places », « Améliorer la circulation », "
    "« Optimiser les accès PMR » ou « Meilleur compromis ». "
    "« Ajouter 3 places PMR » augmente le nombre actuel de trois. "
    "« Prévoir 3 places PMR » fixe le minimum à trois. "
    "« Comparer les trois meilleures implantations » affiche le classement."
)
_UNKNOWN = Request("invalid", message="Je n’ai pas compris la demande. Envoyez une seule consigne ou tapez « aide ».")
_NUMBERS = {word: i for i, word in enumerate(
    "zero un deux trois quatre cinq six sept huit neuf dix onze douze treize "
    "quatorze quinze seize dix-sept dix-huit dix-neuf vingt".split()
)}
_NUMBERS["une"] = 1
_COUNT = rf"(?P<count>[0-9]+|{'|'.join(_NUMBERS)})"
_PMR = r"(?:pmr|personnes? a mobilite reduite)"
_SPACE_NAME = r"(?:places?|emplacements?) (?:reservees? |reserves? )?(?:aux? |pour (?:les |une )?)?"
_SPACES = rf"(?:{_SPACE_NAME})?{_PMR}"
_LAYOUTS = r"(?:variantes|implantations|propositions|configurations|solutions|plans)"


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"['’]", " ", text)
    text = re.sub(r"\s+", " ", text).lstrip(' «"').rstrip(' .?!»"')
    text = re.sub(r"\bp\.? ?m\.? ?r\b\.?", "pmr", text)
    text = re.sub(r"\bdix (sept|huit|neuf)\b", r"dix-\1", text)
    text = re.sub(r"^(?:bonjour|salut|merci de)[, ]+", "", text)
    text = re.sub(
        r"^(?:peux[- ]tu|pouvez[- ]vous|tu peux|je veux|je souhaite|je voudrais|j aimerais) "
        r"(?:que tu |me |avoir |voir )?", "", text
    )
    text = re.sub(r"[, ]+(?:s il (?:te|vous) plait|stp|svp|merci)$", "", text)
    return text


def _number(token: str) -> int:
    return int(token) if token.isdecimal() else _NUMBERS[token]


def _pmr_request(text: str, current_pmr: int) -> Request | None:
    # Full matches avoid interpreting a negation, a range or two commands as a change.
    relative = (
        rf"r?ajoute[rsz]?(?:[- ]moi)? {_COUNT} {_SPACES}(?: en plus| de plus| supplementaires?)?",
        rf"(?:pmr \+ ?{_COUNT})",
        rf"\+ ?{_COUNT} {_SPACES}",
        rf"{_COUNT} {_SPACES} (?:en plus|de plus|supplementaires?)",
        rf"augmente[rz]? (?:le nombre de |le minimum de |les ){_SPACES} de {_COUNT}",
    )
    absolute = (
        rf"(?:(?:prevoi[rs]|reserve[rz]?|mettre|mets|fixe[rz]?|passe[rz]? a) )?"
        rf"(?:(?:au moins|un minimum de|minimum de) )?{_COUNT} {_SPACES}(?: (?:minimum|au minimum))?",
        rf"(?:(?:fixe[rz]?|regle[rz]?|mets|mettre|passe[rz]?) (?:le )?)?"
        rf"(?:minimum (?:de )?|quota (?:de )?|nombre de |les )?{_SPACES} (?:a |minimum )?{_COUNT}",
    )
    for addition, patterns in ((True, relative), (False, absolute)):
        for pattern in patterns:
            match = re.fullmatch(pattern, text)
            if not match:
                continue
            n = _number(match["count"])
            if addition and n == 0:
                return Request("invalid", message="Précisez un nombre positif de places PMR à ajouter.")
            target = current_pmr + n if addition else n
            if not 0 <= target <= 20:
                return Request("invalid", message="Le minimum de places PMR doit rester entre 0 et 20.")
            places = "place" if target < 2 else "places"
            message = f"Le minimum demandé est de {target} {places} PMR."
            if addition:
                message = f"Avec {current_pmr} + {n}, le minimum demandé passe à {target} {places} PMR."
            return Request("pmr", profile="C", minimum=target, message=message)
    return None


_PRIORITIES = {
    "A": ("capacité", (
        r"(?:(?:maximise[rz]?|optimise[rz]?|augmente[rz]?|privilegie[rz]?) )?(?:la )?capacite(?: maximale)?",
        r"(?:(?:maximise[rz]?|optimise[rz]?|augmente[rz]?) (?:le nombre de |les )?|(?:le )?(?:plus|maximum) de )"
        r"places(?: de (?:parking|stationnement))?(?: possibles?)?",
    )),
    "B": ("circulation", (
        r"(?:(?:ameliore[rz]?|facilite[rz]?|fluidifie[rz]?|optimise[rz]?|privilegie[rz]?) )?"
        r"(?:(?:la |une )?(?:meilleure )?circulation(?: des vehicules| automobile)?|(?:le )?trafic|(?:les )?voies de circulation)",
    )),
    "C": ("accès PMR", (
        rf"(?:(?:ameliore[rz]?|optimise[rz]?|facilite[rz]?|privilegie[rz]?) )?"
        rf"(?:(?:les |l )?(?:acces (?:aux? )?{_PMR}|accessibilite(?: (?:aux? )?{_PMR})?)|(?:les )?{_SPACES})",
        rf"(?:reduire|raccourcir|minimise[rz]?) (?:la distance|le trajet|les trajets)(?: a pied)? (?:pour les )?{_PMR}",
    )),
    "D": ("compromis global", (
        r"(?:(?:trouve[rz]?|cherche[rz]?|recherche[rz]?|propose[rz]?) )?"
        r"(?:le |un )?(?:meilleur )?(?:compromis|equilibre)(?: global)?",
        r"(?:(?:une |la )?(?:variante|solution|implantation) )?equilibree?",
        r"(?:(?:affiche[rz]?|montre[rz]?) )?(?:la )?meilleure (?:variante|solution|implantation) globale",
    )),
}


def parse_request(text: str, current_pmr: int) -> Request:
    """Parse one command. A caller must still check feasibility against the plan."""
    if len(text) > 300:
        return _UNKNOWN
    text = _normalize(text)
    if text in {"aide", "help", "bonjour", "salut", "exemples", "que peux-tu faire", "que peux tu faire"}:
        return Request("help", message=_HELP)
    if re.search(r"\b(?:pas|jamais|sans|ni|aucun|aucune|non|ne|n)\b", text):
        return _UNKNOWN
    comparison = re.fullmatch(
        rf"(?:(?:compare[rz]?|classe[rz]?|affiche[rz]?|montre[rz]?)(?:[- ]moi)? (?:toutes? )?(?:les )?|top )"
        rf"(?:{_COUNT} )?(?:meilleur(?:es|s)(?: {_LAYOUTS})?|{_LAYOUTS})", text
    ) or re.fullmatch(rf"top {_COUNT}", text)
    if comparison:
        limit = _number(comparison["count"]) if comparison["count"] else None
        if comparison["count"] and limit not in (2, 3, 4):
            return Request("invalid", message="Choisissez entre deux et quatre variantes à comparer.")
        return Request("compare", limit=limit, message="Comparaison des variantes selon le score global.")
    pmr = _pmr_request(text, current_pmr)
    if pmr:
        return pmr
    selection = re.fullmatch(r"(?:(?:montre[rz]?|affiche[rz]?|choisir|choisis) )?(?:(?:la )?variante )?([abcd])", text)
    for code, (title, patterns) in _PRIORITIES.items():
        if (selection and selection[1].upper() == code) or any(re.fullmatch(p, text) for p in patterns):
            return Request("select", profile=code, message=f"Variante {code} · {title}.")
    return _UNKNOWN
