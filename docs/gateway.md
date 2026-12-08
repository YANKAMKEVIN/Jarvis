# Passerelle mobile

La passerelle permet à un téléphone appairé de piloter le Jarvis de ce Mac :
envoyer une demande écrite, suivre son avancement, confirmer ou refuser une
action sortante (un message à envoyer, par exemple). Elle sert l'app mobile
Jarvis (Kotlin Multiplatform, Android et iPhone).

Le téléphone ne parle jamais directement à un outil. Une demande devient une
mission du planificateur, avec la même liste d'outils autorisés, les mêmes
verrous, le même journal et le même mode sécurité que la voix.

## Installation et commandes

```bash
python -m pip install -e '.[live,gateway]'

jarvis-gateway serve        # démarre la passerelle (port 8765 par défaut)
jarvis-gateway serve --demo # Jarvis scripté pour développer l'app : ne touche à rien
jarvis-gateway pair         # affiche un QR code d'appairage, valable 5 minutes
jarvis-gateway pair --link  # affiche aussi le lien, à coller au lieu de scanner
jarvis-gateway devices      # liste les téléphones appairés
jarvis-gateway revoke ID    # révoque un téléphone
```

Au premier démarrage, `serve` affiche lui-même un QR code tant qu'aucun
téléphone n'est appairé. Le port se règle avec `--port` ou
`JARVIS_GATEWAY_PORT`. Le cerveau des missions est celui du planificateur
(`JARVIS_PLANNER_BACKEND`, lu comme pour l'app de bureau dans `desktop.env`
puis `.env`).

### Démarrage automatique avec le Mac

```bash
jarvis-gateway autostart install    # écrit l'agent launchd et démarre la passerelle
jarvis-gateway autostart status     # installé ? chargé ?
jarvis-gateway autostart uninstall  # arrête la passerelle et retire l'agent
```

L'agent `com.jarvis.gateway` vit dans la session de l'utilisateur, démarre à
l'ouverture de session et relance la passerelle dix secondes après un plantage.
Il utilise l'interpréteur Python qui a lancé l'installation, ne contient aucun
secret, et écrit dans `~/Library/Logs/Jarvis/gateway.log`. Arrêtez la
passerelle lancée à la main avant d'installer : le port ne se partage pas.
macOS redemande une fois les autorisations (Automatisation, Accessibilité)
pour Python, puisque ce n'est plus le Terminal qui pilote les apps.

Les fichiers de la passerelle sont dans
`~/Library/Application Support/Jarvis/gateway/` (ou `JARVIS_GATEWAY_DIR`),
lisibles par leur propriétaire uniquement :

| Fichier | Contenu |
| --- | --- |
| `cert.pem`, `key.pem` | Identité TLS de ce Mac, créée une fois |
| `devices.json` | Téléphones appairés (schéma versionné, jetons hachés) |
| `pairing.json` | Code d'appairage en cours (haché, à usage unique) |

## Sécurité

- **Chiffrement.** Tout passe en TLS (1.2 minimum). Le certificat est
  auto-signé : le QR code porte son empreinte SHA-256 et le téléphone n'accepte
  que ce certificat-là, à la maison comme à l'extérieur.
- **Appairage.** Le QR code contient les adresses du Mac (Tailscale d'abord,
  puis le réseau local), le port, l'empreinte et un code à usage unique qui
  expire après 5 minutes ou 5 essais ratés.
- **Un jeton par téléphone.** 256 bits aléatoires, montré une seule fois au
  téléphone ; le Mac n'en garde que le hachage. Un téléphone se révoque sans
  toucher aux autres (8 au plus).
- **Tentatives limitées.** Dix échecs d'authentification par minute et par
  adresse, puis réponse 429.
- **Confirmations.** Une action sortante n'est jamais exécutée par la mission.
  Elle est préparée, affichée sur le téléphone (application, destinataire,
  texte), puis exécutée seulement si le propriétaire touche « Confirmer ».
  Ce geste compte comme un tour de l'utilisateur, exactement comme un oui à
  voix haute ; sans lui, `confirm_action` refuse.
- **Rien n'est journalisé** du contenu des demandes. L'historique des échanges
  et le fil d'événements restent en mémoire (50 échanges, 200 événements).
- **Hors de la maison.** Tailscale relie le téléphone au Mac sans ouvrir de
  port sur Internet. Ne redirigez pas le port de la passerelle sur votre box.

## API (version 1)

Corps JSON, erreurs au format `{"error": {"code", "message"}}`. Toutes les
routes sauf `hello` et `pair` exigent `Authorization: Bearer <jeton>`.

| Méthode et chemin | Rôle |
| --- | --- |
| `GET /v1/hello` | Nom du Mac et version du protocole (test de joignabilité). Pour un téléphone appairé, aussi ses adresses actuelles (`hosts`) : si la box change l’adresse du Mac, l’app l’apprend via Tailscale sans réappairage |
| `POST /v1/pair` | `{code, device_name}` → `{token, device, protocol, name}` |
| `DELETE /v1/device` | Le téléphone se désappaire |
| `GET /v1/status` | Mode sécurité, demandes en cours, dernier numéro d'événement |
| `GET /v1/exchanges` | Historique des échanges de la session |
| `POST /v1/exchanges` | `{text}` (500 caractères max) → nouvel échange |
| `GET /v1/exchanges/{id}` | Un échange |
| `POST /v1/exchanges/{id}/cancel` | Annule une demande en cours |
| `POST /v1/exchanges/{id}/confirm` | Exécute l'action préparée |
| `POST /v1/exchanges/{id}/reject` | Abandonne l'action préparée |
| `POST /v1/exchanges/{id}/answer` | `{text}` : répond à une question de Jarvis |
| `GET /v1/events?since=N` | WebSocket : événements après le numéro `N` |

Un échange :

```json
{
  "id": "…", "seq": 14, "text": "Préviens Paul que j'arrive", "created_at": 1765100000.0,
  "state": "needs_confirmation", "reply": "…", "step_count": 2, "current_step": null,
  "confirmation": {"token": "…", "tool": "prepare_send_message",
                   "app": "WhatsApp", "recipient": "Paul", "text": "J'arrive"},
  "question": null
}
```

États : `running`, `completed`, `needs_confirmation`, `needs_clarification`,
`failed`, `cancelled`.

`seq` est le numéro du dernier événement publié pour cet échange. Une réponse
HTTP et un événement peuvent arriver dans n'importe quel ordre : le téléphone
garde la version dont le `seq` est le plus grand.

Chaque événement du WebSocket est numéroté :
`{"seq": 12, "type": "exchange", "payload": {…échange…}}`. À la reconnexion le
téléphone redemande `since=<dernier seq reçu>`. S'il a trop de retard (ou si la
passerelle a redémarré), il reçoit `{"type": "resync", "last_seq": N}` et
recharge `GET /v1/exchanges`.

## Code et tests

`src/jarvis/gateway/` : `protocol` (types du fil), `devices`, `pairing`, `tls`,
`events`, `ratelimit`, `network`, `backend` (adaptateur vers le registre
d'outils), `service` (logique), `server` (aiohttp), `cli`, `runner`.

Les tests `tests/test_gateway_*.py` couvrent chaque module, puis le parcours
complet en TLS réel : appairage par le lien du QR code avec empreinte épinglée,
demande, suivi par WebSocket, confirmation, refus d'un autre certificat.
