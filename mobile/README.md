# Jarvis mobile

L'app mobile (Kotlin Multiplatform, Android et iPhone) qui pilote le Jarvis du Mac par la
[passerelle](../docs/gateway.md) : appairage par QR code, demandes écrites, suivi en direct,
confirmation des actions sortantes.

## Modules

| Module | Rôle |
| --- | --- |
| `core/gateway` | Domaine et données, sans Android ni Compose : modèles, cas d'usage, client Ktor en TLS épinglé, dépôts. Cibles JVM (utilisée telle quelle par Android) et iOS. |
| `core/presentation` | États d'écran, événements et ViewModels, sans Compose. L'état de la conversation est une fonction pure de ses sources. |
| `shared` | L'app : système de design (thème nuit, orbe, composants), écrans Compose, injection (Koin) et pièces de plateforme (stockage chiffré, scanner de QR code, nom du téléphone). |
| `androidApp` | L'hôte Android : activité, lien `jarvis://pair`, icône. |

Architecture : `domain` (modèles, interfaces de dépôts, cas d'usage) ne dépend de rien ;
`data` (DTO, API, stockage, dépôts) l'implémente ; `presentation` ne connaît que les cas d'usage ;
les écrans ne connaissent que leur état. Aucun DTO ne sort de `data`, aucun modèle du domaine
n'entre dans un état d'écran.

Chaque écran suit le trio `XxxScreen` (relié au ViewModel), `XxxScreenContent` (fonction pure de
l'état, testée et prévisualisée) et ses `Preview`.

## La voix

Sans rien écrire, le bouton d'envoi devient un micro. L'écoute se passe dans l'app : l'orbe réagit
à la voix et la phrase s'écrit à mesure qu'elle est comprise, puis elle part telle quelle à Jarvis,
dont la réponse est lue à voix haute par la synthèse du téléphone. Une demande écrite n'est jamais
lue. Quand Jarvis attend un accord, il le dit et la confirmation se fait toujours à l'écran.
La reconnaissance est celle du téléphone (service vocal d'Android), sans son écran. Sur iPhone, pas
encore de voix dans l'app : la touche micro du clavier dicte dans le champ.

## Sécurité sur le téléphone

- Le jeton d'appairage est chiffré : AES-256-GCM sous une clé du Keystore Android, Trousseau sur iOS.
  Les sauvegardes Android sont coupées, le jeton ne quitte pas le téléphone.
- Deux permissions : Internet, et le micro, demandé à la première écoute et ouvert seulement pendant
  l'écran d'écoute. L'app n'enregistre rien : le son va au service vocal du téléphone, elle n'en
  reçoit que le volume et le texte reconnu.
- Le QR code est lu par le scanner du système (Play services) : l'app ne voit jamais d'image,
  seulement le texte du code.
- Le QR code lu par l'appareil photo du téléphone ouvre aussi l'app, par son lien `jarvis://pair`.
- Sur iPhone, pas encore de scanner dans l'app : appareil photo du système ou lien collé.
  Le projet Xcode qui héberge le framework `Shared` reste à ajouter.

## Commandes

```bash
./gradlew detekt                                                   # analyse statique, aucune dette tolérée
./gradlew :core:gateway:jvmTest :core:presentation:jvmTest koverVerify  # tests et couverture (90 % minimum)
./gradlew :androidApp:assembleDebug :androidApp:lintDebug          # l'app Android et son lint
./gradlew :androidApp:installDebug                                 # sur le téléphone branché
./gradlew :shared:iosSimulatorArm64Test                            # tests d'interface et parcours complet (macOS)
```

La CI publie l'APK de débogage (artefact `jarvis-android-debug`) à chaque exécution.

## Test de contrat avec la vraie passerelle

`GatewayContractTest` fait dialoguer le vrai client de l'app avec une vraie passerelle en TLS
épinglé : appairage, demande, confirmation, question, annulation, révocation.

```bash
jarvis-gateway serve --demo --port 8799 &
export JARVIS_GATEWAY_LINK="$(jarvis-gateway pair --link --port 8799 | sed -n "s/^Lien d'appairage : //p")"
./gradlew :core:gateway:jvmTest --rerun
```

La CI (`.github/workflows/mobile.yml`) le lance à chaque changement de l'app ou de la passerelle.
