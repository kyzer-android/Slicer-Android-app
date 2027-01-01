# Slicer Android app

**Français** · [English](README.en.md)

**Mon Elegoo** : trancher et imprimer depuis un téléphone sur une **Elegoo Centauri Carbon 2**, en Wi-Fi, sans cloud.

- `android/` : l'appli (Android 10 ou plus récent).
- `server/` : le serveur (ElegooSlicer sans interface, pilotage de l'imprimante, caméra) et une page de test.

## Ce que fait la V1

| Fichier | Traitement |
|---|---|
| STL | Tranché avec un profil Carbon 2, remplissage, parois et supports modifiables |
| 3MF ElegooSlicer pour Carbon 2 | Réglages du projet conservés |
| 3MF Elegoo ou OrcaSlicer pour une autre machine | Converti pour la Carbon 2 (voir plus bas) |
| 3MF Bambu (MakerWorld) | Converti pour la Carbon 2 (voir plus bas) |
| 3MF PrusaSlicer | Refusé, avec la raison : prends le STL |

Un modèle a deux boutons :

- **Trancher et imprimer** : on choisit les bobines, et le serveur tranche avec le profil de ce qui est réellement chargé. Pour un modèle en couleurs, la bobine la plus proche de chaque couleur est proposée. À la fin, l'appli montre le plateau par la caméra et demande s'il est prêt.
- **Trancher et sauvegarder** : aucune bobine à choisir ni à charger. La matière est celle du modèle, ou demandée s'il ne la dit pas ; le profil est celui d'une bobine chargée de cette matière, sinon le profil Elegoo standard. Le G-code est rangé sur l'imprimante, ou sur le téléphone si elle est éteinte ou occupée.

Un G-code de l'onglet Fichiers s'imprime en choisissant ses bobines à ce moment-là. L'appli prévient si leur profil n'est pas celui du tranchage.

Côté imprimante : lancement avec choix des bobines, pause, reprise, arrêt, températures, ventilateurs, vitesse, lumière, déplacements, changement de filament, fichiers, historique, timelapses et caméra.

Régler le Z offset, lancer les calibrations ou mettre à jour le firmware se fait sur l'écran de la machine.

### MakerWorld et Nexprint

L'appli ouvre les vrais sites dans un navigateur intégré : on s'y connecte et on y navigue soi-même, rien n'y est automatisé. Un 3MF ou un STL téléchargé arrive directement sur l'écran d'impression. Un ZIP est ouvert, avec un choix s'il contient plusieurs modèles.

La connexion aux comptes reste dans l'espace privé de l'appli, sur le téléphone ; le serveur ne reçoit que le modèle. La planète, en haut, ouvre la page dans le navigateur du téléphone : si un site refuse le navigateur intégré, télécharge-y le fichier, puis partage-le vers l'appli.

**Partager un lien** : depuis Brave ou une autre appli, « Partager » puis « Mon Elegoo » ouvre la page dans le navigateur intégré, où l'étoile l'ajoute aux favoris. Seuls les liens des sites de l'appli (`Site`, dans `Sites.kt`) sont acceptés. Android trie par type de contenu et non par site : l'appli est donc proposée pour tous les textes et les liens.

Pendant qu'on prépare la pièce, la page du site reste ouverte en arrière-plan : la croix de la pièce y ramène, au même endroit.

**Favoris** : sur la page d'un modèle, l'étoile en haut l'ajoute à la liste, avec le titre et l'image de la page affichée. La liste s'ouvre depuis l'accueil ou depuis le navigateur. Elle est gardée sur le serveur, dans `/data/favourites`.

Garder le doigt appuyé sur un favori permet de le ranger dans un dossier, d'en créer un ou de l'en sortir. Le même geste sur un dossier le renomme ou le supprime ; ses favoris reviennent alors dans la liste principale. Un bouton, en haut, passe de la liste à une grille d'images. Aucun dossier n'est créé d'avance.

Les images et les logos des tuiles de l'accueil sont dans l'appli : rien n'est demandé aux sites. Nexprint porte le logo d'Elegoo.

### Fichiers du téléphone

« Ouvrir un fichier du téléphone » liste les STL, les 3MF et les ZIP qui en contiennent, les plus récents d'abord. Android ne sait pas trier par extension : l'appli demande donc une fois « Accès à tous les fichiers », et ne s'en sert que pour cette liste et pour le secours ci-dessous. « Chercher ailleurs » ouvre le sélecteur d'Android (Drive, autres applis). Avant Android 11, seul ce sélecteur existe.

**Ouvrir ou partager un fichier** depuis une autre appli (Solid Explorer...) : si l'adresse reçue ne s'ouvre pas, l'appli cherche le même fichier sur le téléphone, par son chemin puis par son nom. Sinon, le message donne la raison d'Android et l'appli d'origine. Une appli que Android cache à celle-ci s'ajoute dans `<queries>` du manifeste.

### Projets faits pour une autre imprimante

Vaut pour Bambu Studio, ElegooSlicer (Centauri, Neptune...) et OrcaSlicer.

Tous les choix du créateur sont repris : couches, parois, remplissage, supports, bordure, coutures, largeurs de ligne, plateaux, couleurs peintes, pauses et changements de couleur, y compris les réglages propres à une pièce.

- **Vitesses, accélérations et débits** : ceux du créateur, sans jamais dépasser le profil Elegoo de l'imprimante. Rien n'est jamais augmenté, déplacements à vide et débit du dessus compris.
- **Ventilation** : celle du créateur, si la bobine choisie est de la même matière que celle du projet.
- **Toujours Elegoo** : G-code et limites de la machine, températures, débit du filament, rétraction, avance de pression et à-coups. Si le créateur avait prévu une autre température de buse que celle de ta bobine, l'appli le signale.

L'appli montre les vitesses et la ventilation retenues avant de trancher. Les pièces sont recentrées sur le plateau et les volumes de purge recalculés pour tes bobines. Le G-code personnalisé du projet est retiré, avec un avertissement.

### Convertir dans une autre matière

« Convertir », au-dessus de « Trancher », adapte une pièce au PLA, au PETG, à l'ABS/ASA ou au TPU. Les températures, le débit et la ventilation viennent du profil Elegoo de la bobine. Le serveur change aussi les réglages de la pièce, selon la matière et la taille de ce qui est posé (`server/app/conversion.py`) :

| Matière | Réglages |
|---|---|
| PLA | Ceux du modèle |
| PETG | 3 parois au moins, gyroïde, déplacements dans la pièce, supports 1,5 fois plus écartés |
| ABS/ASA | Gyroïde, 50 % et 6 parois au plus. Au-delà de 10 cm : 25 % au plus et bordure de 8 mm |
| TPU | Gyroïde. Souple : 2 parois et 10 %. Normal : 3 et 20 %. Ferme : 4 et 30 % |

Avant cela, ce que le créateur avait réglé pour l'ancienne matière revient aux valeurs Elegoo : bordure et paroi de protection d'un projet ABS/ASA, écart des supports et déplacements d'un projet PETG, vitesses d'un projet TPU (avec 2 parois et 15 % au moins).

Le reste, dont les renforts propres à une partie de la pièce, ne change pas. Le remplissage et les parois restent modifiables avant de trancher.

### TPU

Le TPU ne passe pas par le CANVAS : il va droit à la tête, avec l'adaptateur d'Elegoo, et s'imprime d'une seule couleur. Il faut **débrancher le connecteur du CANVAS, imprimante éteinte**. L'appli refuse de lancer du TPU tant que l'imprimante voit le CANVAS, ou si aucun filament n'est dans la tête.

L'imprimante garde en mémoire les bobines de la dernière impression et chercherait à les reprendre. Le serveur ajoute donc au G-code la commande que son écran envoie avant une impression sans CANVAS (`CANVAS_SET_COLOR_TABLE T= CHANNEL=`).

### Bobines

La pièce en préparation suit les bobines de l'imprimante, toutes les 2 secondes. Seules celles de la bonne matière sont proposées, l'ABS et l'ASA ensemble ; toutes le sont pour un STL ou un projet qui ne dit pas sa matière. Pour chaque couleur, la plus ressemblante est choisie, et ce choix est refait quand les bobines changent, sauf s'il a été fait à la main ou si la pièce est déjà tranchée.


Une bobine se décrit comme sur l'écran de l'imprimante (marque, matière, couleur), et c'est dans l'imprimante que c'est enregistré. Le profil de tranchage en est déduit. Une puce RFID se lit avec le lecteur du CANVAS, puis se valide sur l'écran de la machine : l'appli reprend ce qu'elle a retenu.

Pendant un changement de filament, le serveur note dans son journal les messages de l'imprimante (lignes « filament »), pour savoir si la lecture d'une puce s'annonce sur le réseau.

### Prise connectée

Facultatif : une prise Zigbee2MQTT permet d'allumer et d'éteindre l'imprimante depuis Suivi. Dans les réglages de l'appli, saisis l'adresse de Home Assistant, un utilisateur Home Assistant réservé à l'appli et son mot de passe, puis choisis la prise. Le serveur se connecte au MQTT de Home Assistant (add-on Mosquitto, port 1883) et garde le mot de passe dans son volume.

Si la buse est chaude, le serveur coupe la chauffe et attend 50 °C, car l'arrêt de son ventilateur peut la boucher. Demandée pendant une impression, l'extinction attend la fin, puis que la buse soit à 50 °C et la chambre à 40 °C (90 minutes au plus pour la chambre). Lancer une autre impression l'annule. Un redémarrage du serveur oublie l'extinction en attente.

### Fichiers

- **Retrancher** rouvre le modèle d'un G-code. Le serveur garde donc ce modèle, avec son plateau, tant qu'un de ses G-codes est sur l'imprimante (`server/app/originals.py`). Il part avec le dernier, supprimé depuis l'appli ou, à la lecture suivante de la liste, depuis l'écran de l'imprimante. Une liste vide ou incomplète n'efface rien.
- Garder le doigt appuyé sur un fichier en sélectionne plusieurs, à télécharger ou à supprimer d'un coup. Celui en cours d'impression n'est pas supprimé ; un téléchargement interrompu laisse cochés ceux qui restent.
- En haut, la place prise sur l'imprimante (commande 1048, seulement documentée par la communauté ; sans réponse, le poids des G-codes) et sur le serveur.
- Grille ou liste, tri par date, par nom ou par taille : le choix est gardé sur le téléphone. La taille compte le G-code et le modèle gardé sur le serveur.
- Toucher le nom d'une pièce ouvre sa fiche, avec « Imprimer » et « Retrancher » : place occupée, réglages du tranchage et, si son modèle est encore là, ce que le créateur a écrit dans le 3MF (auteur, description, licence, photos...), avec les dimensions de l'ensemble posé sur le plateau (`server/app/details.py`).

### Vue 3D

Toucher l'image d'une pièce, dans « Imprimer », dans le suivi ou dans les fichiers de l'imprimante, l'ouvre en 3D. Le serveur prépare un petit fichier (`server/app/mesh.py`) que la page `android/app/src/main/assets/vue3d` dessine sur le téléphone, sans Internet.

- Jusqu'à la fin de l'impression, la pièce est complète.
- Ensuite, la copie du G-code est effacée. Il reste une version légère, d'environ 1 Mo au plus, dans `/data/shapes` (les 100 dernières). Supprimer le fichier de l'imprimante depuis l'appli l'efface aussi.
- Chaque G-code envoyé a son petit fichier texte dans `/data/slicings` (`server/app/slicings.py`) : filament, profil, couche, parois, remplissage, supports, températures. L'appli l'affiche avant de relancer un fichier. Il reste après l'impression et disparaît avec le fichier supprimé depuis l'appli.
- Le nom du G-code finit par la matière : `Support_TPU.gcode`, `Support_PLA+PETG.gcode`.
- Le modèle est gardé, parmi les 20 derniers, si l'impression est arrêtée, si le projet a plusieurs plateaux ou s'il a été tranché de nouveau depuis.

Les pièces tranchées ailleurs que dans l'appli n'ont que leur image.

### Timelapse

Pendant l'impression, la machine ne garde que des images. Quand une impression va au bout, le serveur lui demande aussitôt d'en faire une vidéo, ce qui l'occupe plusieurs minutes. Une extinction demandée attend la fin de la vidéo. Pour une impression arrêtée, « Créer la vidéo » reste dans l'historique.

### Notifications

Facultatif : le serveur prévient les téléphones, même appli fermée, quand une impression se termine, manque de filament, tombe en panne ou ne répond plus depuis 5 minutes. Un arrêt demandé depuis l'appli ou l'écran ne prévient pas. Le texte, avec le nom de la pièce, passe par Google.

1. Console Firebase, projet d'App-visio : *Ajouter une application* Android, package **`com.kyzer.slicer`**, puis télécharger `google-services.json`.
2. L'encoder en base64 et le mettre dans le secret GitHub `GOOGLE_SERVICES_JSON` (*Settings* > *Secrets and variables* > *Actions*).
   PowerShell : `[Convert]::ToBase64String([IO.File]::ReadAllBytes("$PWD\google-services.json")) | Set-Clipboard`
3. Dans la stack, mettre dans `FIREBASE_CREDENTIALS_BASE64` la même clé de service que pour App-visio.
4. Compiler à nouveau. Les réglages de l'appli disent si les notifications sont actives, ou ce qui manque.

### Pannes

Pendant une impression, le serveur note dans son journal chaque étape annoncée par l'imprimante (lignes « étape »).

Les codes d'erreur de l'imprimante sont traduits en messages clairs (`server/app/codes.py`), d'après la liste fournie avec ElegooSlicer. Une panne en cours s'affiche en haut de l'onglet Suivi.

### Nivellement

La zone de la pièce, tour de purge comprise, est mesurée à chaque impression. L'imprimante exige en plus un nivellement complet, une seule fois pour chaque face du plateau : s'il manque, l'appli propose de le faire puis d'imprimer. La face proposée est celle de la dernière impression lancée par l'appli.

Pour cela, le serveur retire `FROM_SLICER=1` de la mesure dans le G-code et recharge la carte de la pièce après la ligne de purge. Avec cette mention, le firmware d'Elegoo ignore les deux quand ce nivellement complet n'est pas demandé ([signalé à Elegoo](https://github.com/elegooofficial/CentauriCarbon2/issues/14)).

### Langues

L'appli est en français et en anglais. Elle suit la langue du téléphone, et l'anglais sert pour toutes celles qu'elle n'a pas ; « Langue », dans les réglages, permet d'en imposer une. Le journal du serveur et sa page de test restent en français.

- **Appli** : `android/app/src/main/res/values/strings.xml` (anglais) et `values-fr/strings.xml` (français).
- **Serveur** : les textes sont en français dans le code, entre `tr(…)`, et en anglais dans `server/app/english.py`. L'appli annonce sa langue à chaque demande (`Accept-Language`) ; la réponse et les notifications suivent.

Des tests vérifient que rien ne manque dans une des deux langues.

## Installation

Il faut une machine **x86-64** avec Docker (ElegooSlicer n'existe pas pour ARM) et environ 3 Go d'espace disque.

1. Sur l'écran de l'imprimante, active **LAN Only** dans les réglages réseau et note l'adresse IP et le code d'accès. Ce mode coupe l'appli Elegoo Matrix.
2. Lance le serveur avec `docker-compose.yml`, soit dans une stack Portainer avec la variable `API_TOKEN`, soit en copiant `.env.example` en `.env` :

   ```bash
   docker compose up -d
   ```

3. Sur le téléphone, ouvre `http://IP-DU-SERVEUR:8480` et touche « Installer l'appli Android ».
4. Dans l'appli, saisis l'adresse du serveur et le jeton, puis l'adresse de l'imprimante, son code d'accès et la buse montée.

Mettre la stack à jour met aussi l'appli à jour : à l'ouverture, elle reste bloquée tant que la nouvelle version n'est pas installée.

L'appli et l'image sont construites et testées par GitHub Actions, lancé à la main, puis publiées depuis `main` sur `ghcr.io/kyzer-android/slicer-android-app`. Une autre branche publie sous son nom (`:anglais`, par exemple), sans toucher à `:latest`. Pour la construire toi-même : `docker build -t slicer-centauri server`.

> **Réseau local uniquement.** L'API est en HTTP simple et commande une machine qui chauffe. Ne l'expose pas sur Internet.

## À savoir

L'imprimante accepte environ quatre connexions en même temps. ElegooSlicer, Home Assistant et ce serveur en prennent chacun une.

## API

Toutes les routes `/api` demandent l'en-tête `Authorization: Bearer API_TOKEN`. Les lectures (`GET`) acceptent aussi `?token=`, pour les images. Une erreur renvoie `{"error": "message"}`, en anglais si la demande porte `Accept-Language: en`.

| Route | Rôle |
|---|---|
| `GET` ou `PUT /api/settings`, `POST /api/settings/test` | Imprimante et buse |
| `GET /api/trays` (`follow=true` : relues à l'instant), `PUT /api/trays/{id}/preset` | Bobines et profil de chacune |
| `GET /api/filaments`, `PUT /api/trays/{id}/filament` (`brand`, `name`, `colour`) | Matières connues de l'imprimante, et description d'une bobine |
| `GET /api/favourites`, `PUT` (`url`, `title`, `image` en base64) ou `DELETE /api/favourites/{site-numéro}`, `GET …/image` | Modèles mis en favori |
| `GET /api/presets` | Profils d'impression et de filament compatibles |
| `POST /api/presets` | Ajoute un profil exporté d'ElegooSlicer (`kind`, `file`) |
| `POST /api/models` | Dépose un STL ou un 3MF (`file`) et décrit son contenu |
| `GET /api/models/{id}/preview` | Image du modèle ; dessinée dans la couleur demandée (`colour`) si le fichier n'en contient pas, comme un STL |
| `GET /api/models/{id}/trays` | Bobines proposées pour ce modèle |
| `POST /api/jobs` | Lance un tranchage (`model_id`, `plate`, et `trays`, ou `save` avec `material` pour trancher sans bobine) |
| `GET /api/jobs`, `GET` ou `DELETE /api/jobs/{id}` | Suivi des tranchages |
| `GET /api/jobs/{id}/gcode`, `/thumbnail` | Résultat |
| `GET` ou `POST /api/jobs/{id}/launch` | Conseils avant lancement, puis envoi et lancement |
| `POST /api/jobs/{id}/upload` | Envoie le G-code à l'imprimante |
| `GET /api/printer/status` | État complet |
| `POST /api/printer/print` | Lance un fichier (`filename`, `slot_map`, `plate`, `confirm`) |
| `POST /api/printer/pause`, `resume`, `stop` | Impression en cours |
| `POST /api/printer/temperature`, `fan`, `light`, `speed`, `auto-refill` | Réglages |
| `POST /api/printer/home` (`axes`), `move`, `unload` | Origine, déplacements, retrait du filament de la buse, machine au repos seulement |
| `GET /api/printer/files`, `DELETE /api/printer/files/{nom}` | Fichiers |
| `POST /api/printer/files/delete` (`filenames`) | Supprime plusieurs fichiers, renvoie ceux qui restent |
| `GET /api/printer/files/{nom}/model` | Le modèle d'origine, pour retrancher |
| `GET /api/printer/files/{nom}/details`, `photos/{n}` | La fiche d'une pièce, et les photos de son créateur |
| `GET /api/storage` | Place prise sur l'imprimante et le serveur |
| `GET /api/printer/files/{nom}/gcode` | Récupère un G-code, machine au repos seulement |
| `GET /api/printer/history`, `timelapse` | Historique et vidéos |
| `GET /api/camera/stream`, `snapshot` | Caméra (MJPEG, JPEG) |

## Tests

```bash
cd server
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

Les tests utilisent une imprimante simulée. Avec `SLICER_DIR` (ElegooSlicer extrait) et `PROJECT_3MF` (un projet multicolore), ils tranchent aussi pour de vrai. `python -m tests.demo` lance le vrai serveur devant une imprimante simulée ; l'essai complet de l'appli sur émulateur, lancé à la main, s'en sert.

## Code tiers

Voir [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
