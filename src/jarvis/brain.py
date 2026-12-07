import json
import os
import urllib.request

from jarvis.brain_sources import SourceAnswersMixin
from jarvis.config import DEFAULT_OLLAMA_URL, get_llm_model, get_ollama_url
from jarvis.routing import RequestRouter

OLLAMA_URL = DEFAULT_OLLAMA_URL  # default only; read with get_ollama_url()

SYSTEM_PROMPT = """
Tu es Jarvis, l'assistant personnel de l'utilisateur sur son Mac.

Règles importantes :
- Tu t'appelles toujours Jarvis.
- Tu fonctionnes sur macOS, jamais sur un téléphone.
- Réponds en français par défaut.
- Sois naturel, concis et direct.
- N'affiche jamais ton raisonnement interne.
- Ne prétends jamais avoir exécuté une action que tu n'as pas exécutée.
- Les actions macOS sont exécutées uniquement par les outils sécurisés de Jarvis.
"""


# Conversation memory of the text brain: the system prompt plus the last
# exchanges only. With Ollama's 8 192-token context, an unbounded history
# would overflow the context and slow every turn.
MAX_HISTORY_EXCHANGES = 12


class LocalBrain(SourceAnswersMixin):
    def __init__(self, max_history_exchanges: int = MAX_HISTORY_EXCHANGES):
        self.max_history_exchanges = max(1, int(max_history_exchanges))
        self.last_ollama_metrics = {}
        self.router = RequestRouter()
        self.messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            }
        ]

    def route_request(self, message: str):
        return self.router.classify(message)

    def _chat(self, messages: list[dict], response_format: str | None = None):
        payload = {
            "model": get_llm_model(),
            "messages": messages,
            "stream": False,
            "think": False,
        }

        if response_format is not None:
            payload["format"] = response_format

        self._debug_llm_payload(payload)

        request = urllib.request.Request(
            get_ollama_url(),
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(request, timeout=120) as response:
            data = json.loads(response.read().decode("utf-8"))

        self.last_ollama_metrics = self._extract_ollama_metrics(data)

        return data["message"]["content"].strip()

    @staticmethod
    def _extract_ollama_metrics(data: dict) -> dict:
        metric_names = {
            "total_duration",
            "load_duration",
            "prompt_eval_duration",
            "eval_duration",
            "prompt_eval_count",
            "eval_count",
        }

        return {name: data[name] for name in metric_names if name in data}

    @staticmethod
    def _debug_llm_payload(payload: dict) -> None:
        if os.environ.get("JARVIS_DEBUG_LLM") != "1":
            return

        print("================ JARVIS LLM DEBUG ================")
        print("MODEL:")
        print(payload.get("model"))
        print()
        print("MESSAGES / PROMPT EXACT:")

        for index, message in enumerate(payload.get("messages", []), start=1):
            print(f"--- MESSAGE {index} ({message.get('role')}) ---")
            print(message.get("content", ""))

        print()
        print("OLLAMA OPTIONS:")
        options = {key: value for key, value in payload.items() if key != "messages"}
        print(json.dumps(options, ensure_ascii=False, indent=2))
        print("============== END JARVIS LLM DEBUG ==============")

    def detect_intent(self, message: str) -> dict:
        intent_prompt = f"""
Tu es le routeur d'intentions d'un assistant macOS.

Tu dois déterminer si le message demande une action sur le Mac
ou s'il s'agit simplement d'une conversation.

Actions disponibles :

open_app
→ ouvrir une application macOS

close_app
→ fermer ou quitter une application macOS

open_url
→ ouvrir directement un site internet

web_search
→ effectuer une recherche sur le Web

get_date
→ donner la date actuelle

set_volume
→ régler le volume du Mac entre 0 et 100

mute
→ couper le son du Mac

unmute
→ réactiver le son du Mac

lock_screen
→ verrouiller l'écran du Mac

set_brightness
→ régler la luminosité de l'écran entre 0 et 100 (target = le nombre)

play_pause
→ mettre en pause ou reprendre la musique ou la vidéo

next_track
→ passer au morceau suivant

previous_track
→ revenir au morceau précédent

minimize_window
→ réduire la fenêtre (target = l'application si elle est nommée, sinon null)

conversation
→ aucune action à exécuter

Réponds UNIQUEMENT avec un objet JSON valide.
Aucun commentaire.
Aucune explication.

Exemples :

Message : Ouvre Safari
Réponse :
{{"action":"open_app","target":"Safari"}}

Message : Lance Spotify
Réponse :
{{"action":"open_app","target":"Spotify"}}

Message : Ferme Safari
Réponse :
{{"action":"close_app","target":"Safari"}}

Message : Quitte Spotify
Réponse :
{{"action":"close_app","target":"Spotify"}}

Message : Peux-tu ouvrir Notes ?
Réponse :
{{"action":"open_app","target":"Notes"}}

Message : Explique-moi ce qu'est Spotify
Réponse :
{{"action":"conversation","target":null}}

Message : Ouvre youtube.com
Réponse :
{{"action":"open_url","target":"youtube.com"}}

Message : Va sur wikipedia.org
Réponse :
{{"action":"open_url","target":"wikipedia.org"}}

Message : Recherche les actualites sur l'intelligence artificielle
Réponse :
{{"action":"web_search","target":"actualites intelligence artificielle"}}

Message : Quelle date sommes-nous ?
Réponse :
{{"action":"get_date","target":null}}

Message : Mets le volume a 30 %
Réponse :
{{"action":"set_volume","target":"30"}}

Message : Coupe le son
Réponse :
{{"action":"mute","target":null}}

Message : Remets le son
Réponse :
{{"action":"unmute","target":null}}

Message : Verrouille l'écran
Réponse :
{{"action":"lock_screen","target":null}}

Message : Baisse la luminosité à 40 %
Réponse :
{{"action":"set_brightness","target":"40"}}

Message : Mets la musique en pause
Réponse :
{{"action":"play_pause","target":null}}

Message : Passe au morceau suivant
Réponse :
{{"action":"next_track","target":null}}

Message : Minimise la fenêtre de Safari
Réponse :
{{"action":"minimize_window","target":"Safari"}}

Message : Comment vas-tu ?
Réponse :
{{"action":"conversation","target":null}}

Message utilisateur :
{message}
"""

        answer = self._chat(
            [
                {
                    "role": "user",
                    "content": intent_prompt,
                }
            ],
            response_format="json",
        )

        return json.loads(answer)

    def think(self, message: str) -> str:
        self.messages.append(
            {
                "role": "user",
                "content": message,
            }
        )

        answer = self._chat(self.messages)

        self.messages.append(
            {
                "role": "assistant",
                "content": answer,
            }
        )
        self._trim_history()

        return answer

    def _trim_history(self) -> None:
        """Keep the system prompt and the last N user/assistant exchanges."""
        system = [m for m in self.messages[:1] if m.get("role") == "system"]
        rest = self.messages[len(system) :]
        keep = 2 * self.max_history_exchanges
        if len(rest) > keep:
            self.messages = system + rest[-keep:]


Brain = LocalBrain
