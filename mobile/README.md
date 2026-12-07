# Jarvis mobile

L'app mobile (Kotlin Multiplatform, Android et iPhone) qui pilote le Jarvis du Mac par la
[passerelle](../docs/gateway.md) : appairage par QR code, demandes écrites, suivi en direct,
confirmation des actions sortantes.

## Modules

| Module | Rôle |
| --- | --- |
| `core/gateway` | Domaine et données, sans Android ni Compose : modèles, cas d'usage, client Ktor en TLS épinglé, dépôts. Cibles JVM (utilisée telle quelle par Android) et iOS. |

Architecture : `domain` (modèles, interfaces de dépôts, cas d'usage) ne dépend de rien ;
`data` (DTO, API, stockage, dépôts) l'implémente. Aucun DTO ne sort de `data`.

## Commandes

```bash
./gradlew detekt                              # analyse statique, aucune dette tolérée
./gradlew :core:gateway:jvmTest koverVerify   # tests et couverture (90 % minimum)
./gradlew :core:gateway:iosSimulatorArm64Test # mêmes tests sur simulateur iOS (macOS)
```

## Test de contrat avec la vraie passerelle

`GatewayContractTest` fait dialoguer le vrai client de l'app avec une vraie passerelle en TLS
épinglé : appairage, demande, confirmation, question, annulation, révocation.

```bash
jarvis-gateway serve --demo --port 8799 &
export JARVIS_GATEWAY_LINK="$(jarvis-gateway pair --link --port 8799 | sed -n "s/^Lien d'appairage : //p")"
./gradlew :core:gateway:jvmTest --rerun
```

La CI (`.github/workflows/mobile.yml`) le lance à chaque changement de l'app ou de la passerelle.
