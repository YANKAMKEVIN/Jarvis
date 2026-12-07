import re
import unicodedata
from dataclasses import dataclass
from enum import Enum


class RequestType(Enum):
    ACTION = "action"
    CONVERSATION = "conversation"
    KNOWLEDGE = "knowledge"


@dataclass
class RouteDecision:
    request_type: RequestType
    reason: str


def normalize_text(text: str) -> str:
    text = text.lower()
    text = "".join(
        char for char in unicodedata.normalize("NFD", text) if unicodedata.category(char) != "Mn"
    )
    text = re.sub(r"[^a-z0-9\s%]", " ", text)
    return " ".join(text.split())


# A question about the local time, as a whole sentence. "ouvre Notes dans une
# heure" or "24 heures chrono" are not: they keep their own route.
TIME_QUESTION_PATTERNS = [
    r"^(?:(?:dis|donne) moi |(?:tu peux|peux tu|pourrais tu|pouvez vous) me (?:dire|donner) )?"
    r"(?:quelle heure(?: est il| il est| c est)?|l heure(?: qu il est| actuelle)?)(?: s il te plait| stp)?$",
    r"^(?:et )?il est quelle heure(?: maintenant)?$",
    r"^(?:tu as|t as|as tu|vous avez|avez vous) l heure$",
]


def is_time_question(message: str) -> bool:
    normalized = normalize_text(message)
    return any(re.search(pattern, normalized) for pattern in TIME_QUESTION_PATTERNS)


class RequestRouter:
    ACTION_PATTERNS = [
        r"^(?:ouvre|lance|demarre)\b",
        r"^(?:ferme|quitte)\b",
        r"^(?:mets|regle|baisse|monte)\b.*\bvolume\b",
        r"^(?:coupe|remets)\b.*\bson\b",
        r"^(?:recherche|cherche)\b",
        # normalize_text() turns "youtube.com" into "youtube com": match the
        # bare top-level domain, never a literal dot (which can not survive).
        r"^(?:va|ouvre)\b.*\b(?:sur|com|fr|org|net)\b",
        r"^(?:quelle date sommes nous|nous sommes quel jour|donne moi la date)\b",
        # Actions the executor runs through the system, media and window capabilities.
        r"^(?:verrouille|bloque)\b.*\b(?:ecran|mac|session|ordinateur)\b",
        r"^(?:mets|regle|baisse|monte|augmente|diminue|reduis)\b.*\bluminosite\b",
        r"^(?:mets|met) (?:la |le |ma |mon )?(?:musique |lecture |video |podcast |morceau |chanson )?en pause\b",
        r"^(?:pause|lecture)$",
        r"^(?:reprends|relance) (?:la |le )?(?:musique|lecture|morceau|chanson|podcast)\b",
        r"^(?:passe|saute|mets|remets|reviens|joue)\b.*\b(?:suivant|suivante|precedent|precedente)\b",
        r"^(?:morceau|chanson|titre|piste) (?:suivant|suivante|precedent|precedente)$",
        r"^(?:minimise|reduis|reduit|cache)\b.*\bfenetre\b",
    ]

    CONVERSATION_PATTERNS = [
        r"^(?:aide moi|aide-moi)\b",
        r"^resume\b",
        r"^reformule\b",
        r"^donne moi\b.*\bidees?\b",
        r"^explique moi simplement\b",
    ]

    KNOWLEDGE_PATTERNS = [
        r"\b(?:actuel|actuelle|actuellement|aujourd hui|demain|hier|recent|recents|dernier|derniere|maintenant)\b",
        r"\b(?:actualites|meteo|prix|cours|bitcoin|match|resultat|president|dirigeant|horaire|horaires)\b",
        r"^qui (?:est|a gagne)\b",
        r"^quel(?:le|s)?\b.*\b(?:prix|temps|meteo|president|date|heure)\b",
        r"^comment dit on\b",
        r"^que signifie\b.*\bexpression\b",
    ]

    def classify(self, message: str) -> RouteDecision:
        normalized = normalize_text(message)

        if not normalized:
            return RouteDecision(
                RequestType.CONVERSATION,
                "message vide ou non exploitable",
            )

        if is_time_question(normalized):
            return RouteDecision(
                RequestType.ACTION,
                "heure locale (get_time)",
            )

        if self._matches_any(normalized, self.ACTION_PATTERNS):
            return RouteDecision(
                RequestType.ACTION,
                "formulation compatible avec une action locale",
            )

        if self._matches_any(normalized, self.KNOWLEDGE_PATTERNS):
            return RouteDecision(
                RequestType.KNOWLEDGE,
                "information factuelle a verifier",
            )

        if self._matches_any(normalized, self.CONVERSATION_PATTERNS):
            return RouteDecision(
                RequestType.CONVERSATION,
                "tache de redaction ou raisonnement local",
            )

        return RouteDecision(
            RequestType.CONVERSATION,
            "route par defaut vers le modele local",
        )

    @staticmethod
    def _matches_any(text: str, patterns: list[str]) -> bool:
        return any(re.search(pattern, text) for pattern in patterns)
